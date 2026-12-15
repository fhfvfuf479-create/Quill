"""
Knowledge graph builder.
Creates note relationship edges via two methods:
  1. Tag-based (solid): notes sharing common tags
  2. Semantic (dashed): TF-IDF cosine similarity above threshold, no shared tags

Uses scikit-learn TfidfVectorizer for semantic similarity.
For < 500 notes, computation completes in < 1s (real-time on page open).
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from quill.knowledge.notes import NoteMeta, load_all_notes


@dataclass
class GraphData:
    """Serialized graph data for frontend visualization."""
    nodes: list[dict] = field(default_factory=list)
    edges: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"nodes": self.nodes, "edges": self.edges}


def _build_tag_edges(notes: list[NoteMeta]) -> list[dict]:
    """Build edges between notes that share at least one tag."""
    edges: list[dict] = []
    seen: set[tuple[str, str]] = set()

    for i, a in enumerate(notes):
        for j, b in enumerate(notes):
            if i >= j:
                continue
            shared = set(a.tags) & set(b.tags)
            if not shared:
                continue
            key = (a.file_path, b.file_path)
            if key in seen:
                continue
            seen.add(key)
            edges.append({
                "source": a.file_path,
                "target": b.file_path,
                "type": "tag",
                "weight": len(shared),
                "shared_tags": list(shared),
            })

    return edges


def _build_semantic_edges(
    notes: list[NoteMeta],
    threshold: float,
    existing_pairs: set[tuple[str, str]],
) -> list[dict]:
    """
    Build edges based on TF-IDF cosine similarity.
    Only connects notes with no shared tags (avoids redundant edges).
    """
    if len(notes) < 2:
        return []

    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.metrics.pairwise import cosine_similarity
    except ImportError:
        # scikit-learn not installed - skip semantic edges
        return []

    # Use note content for vectorization (summary + key points if available)
    documents = [n.content or n.summary or n.title for n in notes]

    # Filter out empty documents
    if not any(doc.strip() for doc in documents):
        return []

    try:
        vectorizer = TfidfVectorizer(max_features=5000, stop_words=None)
        tfidf_matrix = vectorizer.fit_transform(documents)
        sim_matrix = cosine_similarity(tfidf_matrix)
    except Exception:
        return []

    edges: list[dict] = []
    n = len(notes)
    for i in range(n):
        for j in range(i + 1, n):
            # Skip if already connected by tags
            pair = (notes[i].file_path, notes[j].file_path)
            if pair in existing_pairs:
                continue

            similarity = float(sim_matrix[i][j])
            if similarity >= threshold:
                edges.append({
                    "source": notes[i].file_path,
                    "target": notes[j].file_path,
                    "type": "semantic",
                    "weight": round(similarity, 3),
                })

    return edges


def build_graph(
    notes_dir: str | Path,
    semantic_threshold: float = 0.3,
) -> dict:
    """
    Build the complete knowledge graph (tag + semantic edges).

    Args:
        notes_dir: Directory containing .md files
        semantic_threshold: Min cosine similarity for semantic edges (default 0.3)

    Returns:
        Dict with "nodes" and "edges" for frontend graph visualization.
    """
    notes = load_all_notes(notes_dir, include_content=True)

    if not notes:
        return GraphData().to_dict()

    # Build nodes
    nodes = []
    for note in notes:
        nodes.append({
            "id": note.file_path,
            "title": note.title or "未命名",
            "tags": note.tags,
            "platform": note.platform,
            "modified_time": note.modified_time,
        })

    # Build tag edges first
    tag_edges = _build_tag_edges(notes)

    # Track existing pairs to avoid duplicate semantic edges
    existing_pairs: set[tuple[str, str]] = set()
    for edge in tag_edges:
        existing_pairs.add((edge["source"], edge["target"]))

    # Build semantic edges (only for notes without tag connection)
    semantic_edges = _build_semantic_edges(notes, semantic_threshold, existing_pairs)

    edges = tag_edges + semantic_edges

    return {"nodes": nodes, "edges": edges}
