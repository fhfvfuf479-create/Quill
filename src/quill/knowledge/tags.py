"""
Tag management - collect and count tags from all notes.
Provides tag cloud data for the UI.
"""

from collections import Counter
from pathlib import Path

from quill.knowledge.notes import load_all_notes


def get_all_tags(notes_dir: str | Path) -> list[dict]:
    """
    Get all tags and their usage counts from notes.

    Args:
        notes_dir: Directory containing .md files

    Returns:
        List of {"tag": str, "count": int}, sorted by count descending.
    """
    notes = load_all_notes(notes_dir)
    tag_counter: Counter = Counter()
    for note in notes:
        for tag in note.tags:
            tag_counter[tag] += 1

    return [{"tag": tag, "count": count} for tag, count in tag_counter.most_common()]


def get_tag_stats(notes_dir: str | Path) -> dict:
    """
    Get aggregate tag statistics.

    Returns:
        Dict with total_tags, total_tag_uses, most_used (top 5)
    """
    tags = get_all_tags(notes_dir)
    total_tags = len(tags)
    total_uses = sum(t["count"] for t in tags)
    return {
        "total_tags": total_tags,
        "total_uses": total_uses,
        "most_used": tags[:5],
    }
