"""
Unit tests for quill.knowledge.search and quill.knowledge.graph
Covers full-text search, tag search, and knowledge graph construction.
"""

import pytest

from quill.knowledge.search import search_notes, search_by_tag, search_by_platform
from quill.knowledge.graph import build_graph, _build_tag_edges
from quill.knowledge.tags import get_all_tags, get_tag_stats


# Sample notes for testing
NOTE_BILIBILI = """# B站学习笔记

> 来源：https://www.bilibili.com/video/BV1xx411c7mD
> 作者：技术UP主
> 采集时间：2026-01-15 14:30
> 平台：bilibili

## 摘要

这是一篇关于Python编程的B站视频笔记，讲解了基础语法和高级特性。

## 关键要点

1. Python基础语法
2. 面向对象编程
3. 异步编程

## 标签

#Python #编程 #教程
"""

NOTE_DOUYIN = """# 抖音知识分享

> 来源：https://www.douyin.com/video/123
> 作者：知识博主
> 采集时间：2026-01-16 10:00
> 平台：douyin

## 摘要

关于Python数据分析的短视频分享，介绍了pandas库的使用。

## 标签

#Python #数据分析 #教程
"""

NOTE_ARTICLE = """# 文章阅读笔记

> 来源：https://example.com/article
> 作者：技术作家
> 采集时间：2026-01-17 09:00
> 平台：article

## 摘要

一篇关于机器学习入门的文章，涵盖了监督学习和无监督学习。

## 标签

#机器学习 #AI #教程
"""


@pytest.fixture
def notes_dir(tmp_path):
    """Create a temp directory with sample notes."""
    (tmp_path / "bilibili_note.md").write_text(NOTE_BILIBILI, encoding="utf-8")
    (tmp_path / "douyin_note.md").write_text(NOTE_DOUYIN, encoding="utf-8")
    (tmp_path / "article_note.md").write_text(NOTE_ARTICLE, encoding="utf-8")
    return tmp_path


# ---------------------------------------------------------------------------
# search_notes
# ---------------------------------------------------------------------------

class TestSearchNotes:
    def test_finds_matching_content(self, notes_dir):
        results = search_notes(notes_dir, "Python")
        assert len(results) >= 2  # bilibili and douyin notes mention Python

    def test_returns_empty_for_no_match(self, notes_dir):
        results = search_notes(notes_dir, "不存在的关键词XYZ")
        assert results == []

    def test_returns_empty_for_empty_query(self, notes_dir):
        assert search_notes(notes_dir, "") == []
        assert search_notes(notes_dir, "   ") == []

    def test_case_insensitive(self, notes_dir):
        results_lower = search_notes(notes_dir, "python")
        results_upper = search_notes(notes_dir, "PYTHON")
        assert len(results_lower) == len(results_upper)

    def test_includes_snippet(self, notes_dir):
        results = search_notes(notes_dir, "pandas")
        assert len(results) == 1
        assert "snippet" in results[0]
        assert "pandas" in results[0]["snippet"].lower()

    def test_includes_note_metadata(self, notes_dir):
        results = search_notes(notes_dir, "Python")
        first = results[0]
        assert "title" in first
        assert "file_path" in first
        assert "tags" in first
        assert "platform" in first

    def test_respects_limit(self, notes_dir):
        # limit=1 should return at most 1 result
        results = search_notes(notes_dir, "教程", limit=1)
        assert len(results) <= 1

    def test_searches_in_summary(self, notes_dir):
        results = search_notes(notes_dir, "机器学习")
        assert len(results) == 1
        assert results[0]["title"] == "文章阅读笔记"

    def test_searches_in_tags(self, notes_dir):
        # "数据分析" only appears as a tag in douyin note
        results = search_notes(notes_dir, "数据分析")
        assert len(results) == 1
        assert results[0]["title"] == "抖音知识分享"

    def test_empty_directory(self, tmp_path):
        assert search_notes(tmp_path, "anything") == []

    def test_nonexistent_directory(self):
        assert search_notes("/nonexistent/path", "test") == []


# ---------------------------------------------------------------------------
# search_by_tag
# ---------------------------------------------------------------------------

class TestSearchByTag:
    def test_finds_notes_with_tag(self, notes_dir):
        results = search_by_tag(notes_dir, ["Python"])
        assert len(results) == 2  # bilibili and douyin

    def test_or_logic_multiple_tags(self, notes_dir):
        results = search_by_tag(notes_dir, ["机器学习", "数据分析"])
        assert len(results) == 2  # article + douyin

    def test_case_insensitive(self, notes_dir):
        results_lower = search_by_tag(notes_dir, ["python"])
        results_upper = search_by_tag(notes_dir, ["PYTHON"])
        assert len(results_lower) == len(results_upper)

    def test_empty_tags_returns_empty(self, notes_dir):
        assert search_by_tag(notes_dir, []) == []

    def test_nonexistent_tag_returns_empty(self, notes_dir):
        assert search_by_tag(notes_dir, ["不存在的标签"]) == []

    def test_returns_note_dicts(self, notes_dir):
        results = search_by_tag(notes_dir, ["Python"])
        for item in results:
            assert "title" in item
            assert "file_path" in item
            assert "tags" in item


# ---------------------------------------------------------------------------
# search_by_platform
# ---------------------------------------------------------------------------

class TestSearchByPlatform:
    def test_filter_bilibili(self, notes_dir):
        results = search_by_platform(notes_dir, "bilibili")
        assert len(results) == 1
        assert results[0]["title"] == "B站学习笔记"

    def test_filter_douyin(self, notes_dir):
        results = search_by_platform(notes_dir, "douyin")
        assert len(results) == 1
        assert results[0]["title"] == "抖音知识分享"

    def test_filter_article(self, notes_dir):
        results = search_by_platform(notes_dir, "article")
        assert len(results) == 1
        assert results[0]["title"] == "文章阅读笔记"

    def test_case_insensitive(self, notes_dir):
        results = search_by_platform(notes_dir, "BILIBILI")
        assert len(results) == 1

    def test_empty_platform(self, notes_dir):
        assert search_by_platform(notes_dir, "") == []

    def test_nonexistent_platform(self, notes_dir):
        assert search_by_platform(notes_dir, "youtube") == []


# ---------------------------------------------------------------------------
# get_all_tags / get_tag_stats
# ---------------------------------------------------------------------------

class TestTagStats:
    def test_get_all_tags_returns_list(self, notes_dir):
        tags = get_all_tags(notes_dir)
        assert isinstance(tags, list)

    def test_get_all_tags_includes_expected_tags(self, notes_dir):
        tags = get_all_tags(notes_dir)
        tag_names = [t["tag"] for t in tags]
        assert "Python" in tag_names
        assert "编程" in tag_names
        assert "机器学习" in tag_names

    def test_get_all_tags_has_counts(self, notes_dir):
        tags = get_all_tags(notes_dir)
        for t in tags:
            assert "count" in t
            assert t["count"] > 0

    def test_get_all_tags_python_count_is_2(self, notes_dir):
        tags = get_all_tags(notes_dir)
        python_tag = next(t for t in tags if t["tag"] == "Python")
        assert python_tag["count"] == 2  # bilibili + douyin

    def test_get_tag_stats_structure(self, notes_dir):
        stats = get_tag_stats(notes_dir)
        assert "total_tags" in stats
        assert "most_used" in stats
        assert isinstance(stats["most_used"], list)

    def test_get_tag_stats_total_tags(self, notes_dir):
        stats = get_tag_stats(notes_dir)
        # Unique tags: Python, 编程, 教程, 数据分析, 机器学习, AI = 6
        assert stats["total_tags"] == 6

    def test_get_tag_stats_empty_dir(self, tmp_path):
        tags = get_all_tags(tmp_path)
        assert tags == []


# ---------------------------------------------------------------------------
# build_graph
# ---------------------------------------------------------------------------

class TestBuildGraph:
    def test_returns_nodes_and_edges(self, notes_dir):
        data = build_graph(notes_dir)
        assert "nodes" in data
        assert "edges" in data
        assert isinstance(data["nodes"], list)
        assert isinstance(data["edges"], list)

    def test_node_count_matches_notes(self, notes_dir):
        data = build_graph(notes_dir)
        assert len(data["nodes"]) == 3

    def test_node_has_required_fields(self, notes_dir):
        data = build_graph(notes_dir)
        node = data["nodes"][0]
        assert "id" in node
        assert "title" in node
        assert "tags" in node
        assert "platform" in node
        assert "modified_time" in node

    def test_creates_tag_edges_for_shared_tags(self, notes_dir):
        data = build_graph(notes_dir)
        # Bilibili and Douyin share "Python" and "教程" tags
        tag_edges = [e for e in data["edges"] if e["type"] == "tag"]
        assert len(tag_edges) >= 1

    def test_tag_edge_has_shared_tags_field(self, notes_dir):
        data = build_graph(notes_dir)
        tag_edges = [e for e in data["edges"] if e["type"] == "tag"]
        for edge in tag_edges:
            assert "shared_tags" in edge
            assert isinstance(edge["shared_tags"], list)
            assert len(edge["shared_tags"]) > 0

    def test_edge_has_source_and_target(self, notes_dir):
        data = build_graph(notes_dir)
        for edge in data["edges"]:
            assert "source" in edge
            assert "target" in edge
            assert edge["source"] != edge["target"]

    def test_edge_has_type(self, notes_dir):
        data = build_graph(notes_dir)
        for edge in data["edges"]:
            assert edge["type"] in ("tag", "semantic")

    def test_edge_has_weight(self, notes_dir):
        data = build_graph(notes_dir)
        for edge in data["edges"]:
            assert "weight" in edge
            assert edge["weight"] > 0

    def test_empty_directory(self, tmp_path):
        data = build_graph(tmp_path)
        assert data == {"nodes": [], "edges": []}

    def test_nonexistent_directory(self):
        data = build_graph("/nonexistent/path")
        assert data == {"nodes": [], "edges": []}

    def test_semantic_edges_type(self, notes_dir):
        """Semantic edges (if any) should have type 'semantic'."""
        data = build_graph(notes_dir, semantic_threshold=0.0)
        semantic_edges = [e for e in data["edges"] if e["type"] == "semantic"]
        # With threshold 0.0, there should be semantic edges
        # (unless sklearn is not installed)
        # Just verify structure if any exist
        for edge in semantic_edges:
            assert edge["weight"] >= 0.0


# ---------------------------------------------------------------------------
# _build_tag_edges (internal)
# ---------------------------------------------------------------------------

class TestBuildTagEdges:
    def test_no_edges_for_disjoint_tags(self):
        from quill.knowledge.notes import NoteMeta
        notes = [
            NoteMeta(file_path="a", title="A", tags=["x"]),
            NoteMeta(file_path="b", title="B", tags=["y"]),
        ]
        edges = _build_tag_edges(notes)
        assert edges == []

    def test_creates_edge_for_shared_tag(self):
        from quill.knowledge.notes import NoteMeta
        notes = [
            NoteMeta(file_path="a", title="A", tags=["shared", "x"]),
            NoteMeta(file_path="b", title="B", tags=["shared", "y"]),
        ]
        edges = _build_tag_edges(notes)
        assert len(edges) == 1
        assert edges[0]["source"] == "a"
        assert edges[0]["target"] == "b"
        assert edges[0]["type"] == "tag"
        assert "shared" in edges[0]["shared_tags"]

    def test_weight_equals_shared_tag_count(self):
        from quill.knowledge.notes import NoteMeta
        notes = [
            NoteMeta(file_path="a", title="A", tags=["t1", "t2", "t3"]),
            NoteMeta(file_path="b", title="B", tags=["t1", "t2", "t3"]),
        ]
        edges = _build_tag_edges(notes)
        assert edges[0]["weight"] == 3

    def test_no_duplicate_edges(self):
        from quill.knowledge.notes import NoteMeta
        notes = [
            NoteMeta(file_path="a", title="A", tags=["x"]),
            NoteMeta(file_path="b", title="B", tags=["x"]),
        ]
        edges = _build_tag_edges(notes)
        assert len(edges) == 1  # only one edge between a and b

    def test_empty_notes(self):
        edges = _build_tag_edges([])
        assert edges == []

    def test_single_note(self):
        from quill.knowledge.notes import NoteMeta
        notes = [NoteMeta(file_path="a", title="A", tags=["x"])]
        edges = _build_tag_edges(notes)
        assert edges == []
