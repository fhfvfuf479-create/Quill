"""
Full-text search across Quill notes.
Searches note content and returns matching notes with context snippets.
"""

from pathlib import Path
from typing import Optional

from quill.knowledge.notes import NoteMeta, load_all_notes, load_note


def search_notes(
    notes_dir: str | Path,
    query: str,
    limit: int = 50,
) -> list[dict]:
    """
    Search notes for a query string (case-insensitive substring match).

    Args:
        notes_dir: Directory containing .md files
        query: Search query
        limit: Max number of results

    Returns:
        List of matching notes with snippet, sorted by modified time desc.
        Each dict has all NoteMeta fields plus "snippet".
    """
    if not query or not query.strip():
        return []

    query_lower = query.lower().strip()
    notes = load_all_notes(notes_dir, include_content=True)

    results: list[dict] = []
    for note in notes:
        content_lower = note.content.lower()
        if query_lower not in content_lower:
            continue

        # Find snippet around first match
        idx = content_lower.find(query_lower)
        start = max(0, idx - 40)
        end = min(len(note.content), idx + len(query_lower) + 40)
        snippet = note.content[start:end]
        if start > 0:
            snippet = "..." + snippet
        if end < len(note.content):
            snippet = snippet + "..."

        item = note.to_dict()
        item["snippet"] = snippet
        results.append(item)

    return results[:limit]


def search_by_tag(
    notes_dir: str | Path,
    tags: list[str],
) -> list[dict]:
    """
    Filter notes that contain any of the specified tags.

    Args:
        notes_dir: Directory containing .md files
        tags: Tags to filter by (OR logic)

    Returns:
        List of matching notes as dicts
    """
    if not tags:
        return []

    tags_lower = {t.lower() for t in tags}
    notes = load_all_notes(notes_dir)

    results: list[dict] = []
    for note in notes:
        note_tags_lower = {t.lower() for t in note.tags}
        if note_tags_lower & tags_lower:
            results.append(note.to_dict())

    return results


def search_by_platform(
    notes_dir: str | Path,
    platform: str,
) -> list[dict]:
    """Filter notes by platform (douyin/bilibili/article)."""
    if not platform:
        return []

    notes = load_all_notes(notes_dir)
    return [n.to_dict() for n in notes if n.platform.lower() == platform.lower()]
