"""
Note parsing module - extracts metadata from Quill-generated Markdown notes.

Quill notes use a Markdown-based format (not YAML frontmatter):
    # Title
    > 来源：url
    > 作者：author
    > 采集时间：time
    > 平台：platform
    ## 摘要
    ...
    ## 标签
    #tag1 #tag2
"""

import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional


@dataclass
class NoteMeta:
    """Note metadata extracted from a Markdown file."""
    file_path: str
    title: str = ""
    platform: str = ""
    tags: list[str] = field(default_factory=list)
    summary: str = ""
    source_url: str = ""
    author: str = ""
    captured_at: str = ""
    modified_time: float = 0.0
    content: str = ""  # Full content (only when include_content=True)

    def to_dict(self) -> dict:
        return {
            "file_path": self.file_path,
            "title": self.title,
            "platform": self.platform,
            "tags": self.tags,
            "summary": self.summary,
            "source_url": self.source_url,
            "author": self.author,
            "captured_at": self.captured_at,
            "modified_time": self.modified_time,
        }


def _extract_section(content: str, section_name: str) -> str:
    """Extract the text content under a ## section heading."""
    # Match ## section_name followed by content until next ## or end
    pattern = rf"##\s*{re.escape(section_name)}\s*\n(.*?)(?=\n##\s|$)"
    match = re.search(pattern, content, re.DOTALL)
    if match:
        return match.group(1).strip()
    return ""


def parse_note(content: str, file_path: str = "", modified_time: float = 0.0,
               include_content: bool = False) -> NoteMeta:
    """
    Parse a Quill Markdown note and extract metadata.

    Args:
        content: Full Markdown text of the note
        file_path: Path to the note file
        modified_time: File modification timestamp
        include_content: Whether to include full content in the result

    Returns:
        NoteMeta with extracted metadata
    """
    meta = NoteMeta(file_path=file_path, modified_time=modified_time)
    if include_content:
        meta.content = content

    if not content:
        return meta

    # Title: first "# " heading
    title_match = re.match(r"^#\s+(.+)$", content, re.MULTILINE)
    if title_match:
        meta.title = title_match.group(1).strip()
    elif file_path:
        meta.title = Path(file_path).stem

    # Blockquote metadata: "> 来源：xxx", "> 作者：xxx", etc.
    for line in content.split("\n"):
        line = line.strip()
        if not line.startswith(">"):
            continue
        text = line.lstrip(">").strip()
        if text.startswith("来源："):
            meta.source_url = text[len("来源："):].strip()
        elif text.startswith("作者："):
            meta.author = text[len("作者："):].strip()
        elif text.startswith("采集时间："):
            meta.captured_at = text[len("采集时间："):].strip()
        elif text.startswith("平台："):
            meta.platform = text[len("平台："):].strip()

    # Summary
    meta.summary = _extract_section(content, "摘要")

    # Tags: "## 标签" section contains "#tag1 #tag2" format
    tags_section = _extract_section(content, "标签")
    if tags_section and tags_section != "无标签":
        meta.tags = re.findall(r"#([^\s#]+)", tags_section)

    return meta


def load_note(file_path: str | Path, include_content: bool = False) -> NoteMeta:
    """
    Load a single note file and parse its metadata.

    Args:
        file_path: Path to the .md file
        include_content: Whether to include full content

    Returns:
        NoteMeta with extracted metadata
    """
    path = Path(file_path)
    if not path.exists() or not path.is_file():
        return NoteMeta(file_path=str(path))

    content = path.read_text(encoding="utf-8")
    stat = path.stat()
    return parse_note(
        content=content,
        file_path=str(path),
        modified_time=stat.st_mtime,
        include_content=include_content,
    )


def load_all_notes(notes_dir: str | Path, include_content: bool = False) -> list[NoteMeta]:
    """
    Load all Markdown notes from a directory (non-recursive).

    Args:
        notes_dir: Directory containing .md files
        include_content: Whether to include full content (uses more memory)

    Returns:
        List of NoteMeta, sorted by modified_time descending
    """
    directory = Path(notes_dir)
    if not directory.exists() or not directory.is_dir():
        return []

    notes = []
    for md_file in directory.glob("*.md"):
        try:
            note = load_note(md_file, include_content=include_content)
            notes.append(note)
        except Exception:
            continue

    notes.sort(key=lambda n: n.modified_time, reverse=True)
    return notes
