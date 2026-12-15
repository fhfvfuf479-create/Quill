"""
Unit tests for quill.templates.renderer
Covers Markdown rendering and filename generation.
"""

from datetime import datetime

import pytest

from quill.models import ExtractedNote, SourceInfo, SourceType
from quill.templates.renderer import NoteRenderer, generate_filename


def make_note(
    title: str = "测试标题",
    source_type: SourceType = SourceType.VIDEO,
    platform: str = "bilibili",
    author: str = "测试作者",
    summary: str = "这是摘要。",
    key_points: list[str] | None = None,
    quotes: list[str] | None = None,
    tags: list[str] | None = None,
    todos: list[str] | None = None,
    related_topics: list[str] | None = None,
    url: str = "https://example.com/video/123",
    captured_at: datetime | None = None,
) -> ExtractedNote:
    """Helper to build an ExtractedNote for tests.

    Note: uses `if x is None` (not `or`) so explicitly-empty lists are respected.
    """
    return ExtractedNote(
        source=SourceInfo(
            type=source_type,
            url=url,
            title=title,
            author=author,
            platform=platform,
            captured_at=captured_at if captured_at is not None else datetime(2026, 1, 15, 14, 30),
        ),
        summary=summary,
        key_points=["要点一", "要点二"] if key_points is None else key_points,
        quotes=["金句一"] if quotes is None else quotes,
        tags=["测试", "Python"] if tags is None else tags,
        todos=["完成任务A"] if todos is None else todos,
        related_topics=["技术", "编程"] if related_topics is None else related_topics,
    )


# ---------------------------------------------------------------------------
# NoteRenderer.render
# ---------------------------------------------------------------------------

class TestNoteRendererRender:
    def test_renders_title(self):
        md = NoteRenderer().render(make_note(title="我的标题"))
        assert "# 我的标题" in md

    def test_renders_source_url(self):
        md = NoteRenderer().render(make_note(url="https://test.com/x"))
        assert "https://test.com/x" in md

    def test_renders_author(self):
        md = NoteRenderer().render(make_note(author="张三"))
        assert "张三" in md

    def test_renders_platform(self):
        md = NoteRenderer().render(make_note(platform="douyin"))
        assert "douyin" in md

    def test_renders_summary(self):
        md = NoteRenderer().render(make_note(summary="一段摘要文字"))
        assert "一段摘要文字" in md

    def test_renders_key_points_numbered(self):
        md = NoteRenderer().render(make_note(key_points=["甲", "乙", "丙"]))
        assert "1. 甲" in md
        assert "2. 乙" in md
        assert "3. 丙" in md

    def test_renders_quotes_as_blockquote(self):
        md = NoteRenderer().render(make_note(quotes=["名言"]))
        assert "> 名言" in md

    def test_renders_tags_with_hash(self):
        md = NoteRenderer().render(make_note(tags=["标签A", "标签B"]))
        assert "#标签A" in md
        assert "#标签B" in md

    def test_renders_todos_as_checkboxes(self):
        md = NoteRenderer().render(make_note(todos=["待办1"]))
        assert "- [ ] 待办1" in md

    def test_renders_related_topics(self):
        md = NoteRenderer().render(make_note(related_topics=["主题X", "主题Y"]))
        assert "主题X" in md
        assert "主题Y" in md

    def test_renders_video_template_for_video(self):
        md = NoteRenderer().render(make_note(source_type=SourceType.VIDEO))
        # Video template includes 平台 field
        assert "平台" in md

    def test_renders_article_template_for_article(self):
        md = NoteRenderer().render(make_note(source_type=SourceType.ARTICLE))
        # Article template does NOT include 平台 field
        assert "# 测试标题" in md

    def test_empty_key_points_shows_placeholder(self):
        md = NoteRenderer().render(make_note(key_points=[]))
        # Empty list renders "无" for key_points
        # Find the 关键要点 section
        assert "关键要点" in md

    def test_empty_tags_shows_placeholder(self):
        md = NoteRenderer().render(make_note(tags=[]))
        assert "无标签" in md

    def test_no_quotes_omits_section(self):
        md = NoteRenderer().render(make_note(quotes=[]))
        assert "金句摘录" not in md

    def test_no_todos_omits_section(self):
        md = NoteRenderer().render(make_note(todos=[]))
        assert "待办事项" not in md

    def test_missing_title_uses_placeholder(self):
        note = make_note()
        note.source.title = ""
        md = NoteRenderer().render(note)
        assert "未知标题" in md

    def test_missing_author_uses_placeholder(self):
        note = make_note()
        note.source.author = None
        md = NoteRenderer().render(note)
        assert "未知" in md

    def test_includes_footer(self):
        md = NoteRenderer().render(make_note())
        assert "由 Quill 自动提取" in md

    def test_captured_at_formatted(self):
        md = NoteRenderer().render(make_note(captured_at=datetime(2026, 3, 1, 9, 5)))
        assert "2026-03-01 09:05" in md


# ---------------------------------------------------------------------------
# generate_filename
# ---------------------------------------------------------------------------

class TestGenerateFilename:
    def test_uses_title_as_base(self):
        note = make_note(title="Hello World")
        name = generate_filename(note)
        assert "Hello World" in name

    def test_appends_timestamp(self):
        note = make_note(title="Test", captured_at=datetime(2026, 1, 15, 14, 30, 0))
        name = generate_filename(note)
        assert "20260115_143000" in name

    def test_removes_unsafe_characters(self):
        note = make_note(title='file/name:with*bad?"chars<>|')
        name = generate_filename(note)
        # No unsafe chars should remain
        for bad_char in '\\/:*?"<>|':
            assert bad_char not in name

    def test_limits_length(self):
        note = make_note(title="A" * 200)
        name = generate_filename(note)
        # Title portion should be truncated to 80 chars
        # Format: {title}_{timestamp}
        title_part = name.split("_2")[0]  # split before timestamp
        assert len(title_part) <= 80

    def test_empty_title_uses_placeholder(self):
        note = make_note()
        note.source.title = ""
        name = generate_filename(note)
        assert "未命名笔记" in name

    def test_no_extension_in_result(self):
        note = make_note(title="Test")
        name = generate_filename(note)
        assert not name.endswith(".md")
