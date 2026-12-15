"""
Note Templates
Renders ExtractedNote to Markdown for Obsidian
"""

from datetime import datetime
from pathlib import Path
from string import Template
from typing import Optional

from quill.models import ExtractedNote


# Default template for video notes
DEFAULT_VIDEO_TEMPLATE = """# ${title}

> 来源：${source_url}
> 作者：${author}
> 采集时间：${captured_at}
> 平台：${platform}

## 摘要

${summary}

## 关键要点

${key_points}

${quotes_section}

${todos_section}

## 标签

${tags}

## 相关主题

${related_topics}

---

*由 Quill 自动提取*
"""

# Default template for article notes
DEFAULT_ARTICLE_TEMPLATE = """# ${title}

> 来源：${source_url}
> 作者：${author}
> 采集时间：${captured_at}

## 摘要

${summary}

## 关键要点

${key_points}

${quotes_section}

${todos_section}

## 标签

${tags}

## 相关主题

${related_topics}

---

*由 Quill 自动提取*
"""


class NoteRenderer:
    """
    Renders ExtractedNote to Markdown
    Supports custom templates
    """

    def __init__(self, template: Optional[str] = None):
        self.video_template = template or DEFAULT_VIDEO_TEMPLATE
        self.article_template = template or DEFAULT_ARTICLE_TEMPLATE

    def render(self, note: ExtractedNote) -> str:
        """
        Render an ExtractedNote to Markdown

        Args:
            note: The extracted note

        Returns:
            Markdown string
        """
        template = self.video_template if note.source.type.value == "video" else self.article_template

        # Format lists
        key_points = "\n".join(f"{i+1}. {p}" for i, p in enumerate(note.key_points)) if note.key_points else "无"
        quotes = "\n".join(f"> {q}" for q in note.quotes) if note.quotes else ""
        quotes_section = f"## 金句摘录\n\n{quotes}" if quotes else ""
        todos = "\n".join(f"- [ ] {t}" for t in note.todos) if note.todos else ""
        todos_section = f"## 待办事项\n\n{todos}" if todos else ""
        tags = " ".join(f"#{tag}" for tag in note.tags) if note.tags else "无标签"
        related = ", ".join(note.related_topics) if note.related_topics else "无"

        # Substitute
        md = template.replace("${title}", note.source.title or "未知标题")
        md = md.replace("${source_url}", note.source.url)
        md = md.replace("${author}", note.source.author or "未知")
        md = md.replace("${captured_at}", note.source.captured_at.strftime("%Y-%m-%d %H:%M"))
        md = md.replace("${platform}", note.source.platform or "未知平台")
        md = md.replace("${summary}", note.summary or "无摘要")
        md = md.replace("${key_points}", key_points)
        md = md.replace("${quotes_section}", quotes_section)
        md = md.replace("${todos_section}", todos_section)
        md = md.replace("${tags}", tags)
        md = md.replace("${related_topics}", related)

        return md


def generate_filename(note: ExtractedNote) -> str:
    """
    Generate a safe filename for the note

    Args:
        note: The extracted note

    Returns:
        Safe filename string (without extension)
    """
    # Use title as base
    title = note.source.title or "未命名笔记"

    # Remove unsafe characters
    safe_title = "".join(c if c.isalnum() or c in " -_" else "_" for c in title)
    safe_title = safe_title.strip("_ ")[:80]  # Limit length

    # Add timestamp to avoid conflicts
    timestamp = note.source.captured_at.strftime("%Y%m%d_%H%M%S")

    return f"{safe_title}_{timestamp}"