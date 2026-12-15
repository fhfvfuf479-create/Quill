"""
Unit tests for quill.knowledge.notes
Covers note parsing, loading, and metadata extraction.
"""

import os
import time
from pathlib import Path

import pytest

from quill.knowledge.notes import (
    NoteMeta,
    parse_note,
    load_note,
    load_all_notes,
)


# Sample note content matching the renderer output format
SAMPLE_NOTE = """# 测试笔记标题

> 来源：https://www.bilibili.com/video/BV1xx411c7mD
> 作者：测试作者
> 采集时间：2026-01-15 14:30
> 平台：bilibili

## 摘要

这是一段摘要内容，用于测试笔记解析功能。

## 关键要点

1. 第一个要点
2. 第二个要点
3. 第三个要点

## 金句摘录

> 这是一句金句

## 标签

#测试 #Python #知识管理

## 相关主题

技术, 编程

---

*由 Quill 自动提取*
"""


# ---------------------------------------------------------------------------
# parse_note
# ---------------------------------------------------------------------------

class TestParseNote:
    def test_extracts_title(self):
        note = parse_note(SAMPLE_NOTE)
        assert note.title == "测试笔记标题"

    def test_extracts_source_url(self):
        note = parse_note(SAMPLE_NOTE)
        assert note.source_url == "https://www.bilibili.com/video/BV1xx411c7mD"

    def test_extracts_author(self):
        note = parse_note(SAMPLE_NOTE)
        assert note.author == "测试作者"

    def test_extracts_captured_at(self):
        note = parse_note(SAMPLE_NOTE)
        assert note.captured_at == "2026-01-15 14:30"

    def test_extracts_platform(self):
        note = parse_note(SAMPLE_NOTE)
        assert note.platform == "bilibili"

    def test_extracts_summary(self):
        note = parse_note(SAMPLE_NOTE)
        assert "摘要内容" in note.summary

    def test_extracts_tags(self):
        note = parse_note(SAMPLE_NOTE)
        assert note.tags == ["测试", "Python", "知识管理"]

    def test_include_content(self):
        note = parse_note(SAMPLE_NOTE, include_content=True)
        assert note.content == SAMPLE_NOTE

    def test_exclude_content_by_default(self):
        note = parse_note(SAMPLE_NOTE)
        assert note.content == ""

    def test_empty_content(self):
        note = parse_note("")
        assert note.title == ""
        assert note.tags == []
        assert note.summary == ""

    def test_falls_back_to_filename_for_title(self):
        note = parse_note("no title here", file_path="/path/to/note.md")
        assert note.title == "note"

    def test_no_tags_section_returns_empty(self):
        content = "# Title\n\n## 摘要\n\n内容\n"
        note = parse_note(content)
        assert note.tags == []

    def test_no_tags_marker_returns_empty(self):
        content = "# Title\n\n## 标签\n\n无标签\n"
        note = parse_note(content)
        assert note.tags == []

    def test_file_path_stored(self):
        note = parse_note(SAMPLE_NOTE, file_path="/some/path.md")
        assert note.file_path == "/some/path.md"

    def test_modified_time_stored(self):
        note = parse_note(SAMPLE_NOTE, modified_time=1234567890.0)
        assert note.modified_time == 1234567890.0


# ---------------------------------------------------------------------------
# NoteMeta.to_dict
# ---------------------------------------------------------------------------

class TestNoteMetaToDict:
    def test_contains_all_fields(self):
        note = NoteMeta(
            file_path="/path/note.md",
            title="Title",
            platform="bilibili",
            tags=["a", "b"],
            summary="Summary",
            source_url="https://example.com",
            author="Author",
            captured_at="2026-01-15",
            modified_time=1234567890.0,
        )
        d = note.to_dict()
        assert d["file_path"] == "/path/note.md"
        assert d["title"] == "Title"
        assert d["platform"] == "bilibili"
        assert d["tags"] == ["a", "b"]
        assert d["summary"] == "Summary"
        assert d["source_url"] == "https://example.com"
        assert d["author"] == "Author"
        assert d["captured_at"] == "2026-01-15"
        assert d["modified_time"] == 1234567890.0

    def test_does_not_include_content(self):
        note = NoteMeta(file_path="/p.md", content="full content")
        d = note.to_dict()
        assert "content" not in d


# ---------------------------------------------------------------------------
# load_note (file I/O)
# ---------------------------------------------------------------------------

class TestLoadNote:
    def test_load_existing_file(self, tmp_path):
        path = tmp_path / "note.md"
        path.write_text(SAMPLE_NOTE, encoding="utf-8")

        note = load_note(path)
        assert note.title == "测试笔记标题"
        assert note.platform == "bilibili"
        assert note.file_path == str(path)
        assert note.modified_time > 0

    def test_load_with_content(self, tmp_path):
        path = tmp_path / "note.md"
        path.write_text(SAMPLE_NOTE, encoding="utf-8")

        note = load_note(path, include_content=True)
        assert note.content == SAMPLE_NOTE

    def test_load_nonexistent_file(self):
        note = load_note("/nonexistent/path/note.md")
        assert note.title == ""
        assert note.tags == []

    def test_load_directory_returns_empty_meta(self, tmp_path):
        # Path is a directory, not a file
        note = load_note(tmp_path)
        assert note.title == ""


# ---------------------------------------------------------------------------
# load_all_notes
# ---------------------------------------------------------------------------

class TestLoadAllNotes:
    def test_loads_all_md_files(self, tmp_path):
        (tmp_path / "note1.md").write_text("# Note 1\n", encoding="utf-8")
        (tmp_path / "note2.md").write_text("# Note 2\n", encoding="utf-8")
        (tmp_path / "note3.md").write_text("# Note 3\n", encoding="utf-8")

        notes = load_all_notes(tmp_path)
        assert len(notes) == 3

    def test_ignores_non_md_files(self, tmp_path):
        (tmp_path / "note.md").write_text("# Note\n", encoding="utf-8")
        (tmp_path / "readme.txt").write_text("text", encoding="utf-8")
        (tmp_path / "data.json").write_text("{}", encoding="utf-8")

        notes = load_all_notes(tmp_path)
        assert len(notes) == 1

    def test_sorted_by_modified_time_desc(self, tmp_path):
        # Create files with different mtimes
        old = tmp_path / "old.md"
        new = tmp_path / "new.md"
        old.write_text("# Old\n", encoding="utf-8")
        new.write_text("# New\n", encoding="utf-8")

        # Set mtimes: old is older
        old_time = time.time() - 100
        new_time = time.time()
        os.utime(old, (old_time, old_time))
        os.utime(new, (new_time, new_time))

        notes = load_all_notes(tmp_path)
        assert notes[0].file_path == str(new)
        assert notes[1].file_path == str(old)

    def test_empty_directory(self, tmp_path):
        notes = load_all_notes(tmp_path)
        assert notes == []

    def test_nonexistent_directory(self):
        notes = load_all_notes("/nonexistent/directory")
        assert notes == []

    def test_skips_unreadable_files(self, tmp_path):
        # Create a valid file and a file that will cause parse to fail gracefully
        (tmp_path / "good.md").write_text("# Good Note\n", encoding="utf-8")
        # Create a file with invalid encoding that raises on read
        bad = tmp_path / "bad.md"
        bad.write_bytes(b"\xff\xfe\x00\x00invalid")

        notes = load_all_notes(tmp_path)
        # Should at least load the good note; bad file is skipped
        titles = [n.title for n in notes]
        assert "Good Note" in titles
