"""
Unit tests for quill.adapters
Covers adapter routing logic, can_handle detection, and ArticleAdapter helpers.
Network-dependent extract_content() methods are not tested here.
"""

from bs4 import BeautifulSoup
import pytest

from quill.adapters.article import ArticleAdapter
from quill.adapters.bilibili import BilibiliAdapter
from quill.adapters.douyin import DouyinAdapter
from quill.adapters.registry import AdapterRegistry
from quill.models import SourceType


# ---------------------------------------------------------------------------
# AdapterRegistry - URL routing
# ---------------------------------------------------------------------------

class TestAdapterRegistryRouting:
    @pytest.fixture
    def registry(self):
        return AdapterRegistry()

    @pytest.mark.asyncio
    async def test_routes_douyin_url(self, registry):
        url = "https://www.douyin.com/video/7123456789012345678"
        adapter = await registry.get_adapter(url)
        assert isinstance(adapter, DouyinAdapter)

    @pytest.mark.asyncio
    async def test_routes_douyin_short_link(self, registry):
        url = "https://v.douyin.com/abc123/"
        adapter = await registry.get_adapter(url)
        assert isinstance(adapter, DouyinAdapter)

    @pytest.mark.asyncio
    async def test_routes_bilibili_url(self, registry):
        url = "https://www.bilibili.com/video/BV1xx411c7mD"
        adapter = await registry.get_adapter(url)
        assert isinstance(adapter, BilibiliAdapter)

    @pytest.mark.asyncio
    async def test_routes_b23_short_link(self, registry):
        url = "https://b23.tv/abc"
        adapter = await registry.get_adapter(url)
        assert isinstance(adapter, BilibiliAdapter)

    @pytest.mark.asyncio
    async def test_routes_article_to_article_adapter(self, registry):
        url = "https://example.com/blog/post"
        adapter = await registry.get_adapter(url)
        assert isinstance(adapter, ArticleAdapter)

    @pytest.mark.asyncio
    async def test_routes_wechat_article(self, registry):
        url = "https://mp.weixin.qq.com/s/abc123"
        adapter = await registry.get_adapter(url)
        assert isinstance(adapter, ArticleAdapter)

    @pytest.mark.asyncio
    async def test_routes_unknown_url_to_article(self, registry):
        url = "https://random-site.example.org/page"
        adapter = await registry.get_adapter(url)
        assert isinstance(adapter, ArticleAdapter)

    def test_get_all_platforms(self, registry):
        platforms = registry.get_all_platforms()
        assert "douyin" in platforms
        assert "bilibili" in platforms
        assert "article" in platforms


# ---------------------------------------------------------------------------
# DouyinAdapter.can_handle
# ---------------------------------------------------------------------------

class TestDouyinCanHandle:
    @pytest.mark.asyncio
    async def test_douyin_com(self):
        adapter = DouyinAdapter()
        assert await adapter.can_handle("https://www.douyin.com/video/123")

    @pytest.mark.asyncio
    async def test_iesdouyin_com(self):
        adapter = DouyinAdapter()
        assert await adapter.can_handle("https://www.iesdouyin.com/share/x")

    @pytest.mark.asyncio
    async def test_short_link(self):
        adapter = DouyinAdapter()
        assert await adapter.can_handle("https://v.douyin.com/abc/")

    @pytest.mark.asyncio
    async def test_rejects_other_urls(self):
        adapter = DouyinAdapter()
        assert not await adapter.can_handle("https://example.com")
        assert not await adapter.can_handle("https://bilibili.com/video/x")

    def test_supported_platforms(self):
        platforms = DouyinAdapter.get_supported_platforms()
        assert "douyin" in platforms

    def test_source_type_is_video(self):
        assert DouyinAdapter.get_source_type() == SourceType.VIDEO


# ---------------------------------------------------------------------------
# BilibiliAdapter.can_handle
# ---------------------------------------------------------------------------

class TestBilibiliCanHandle:
    @pytest.mark.asyncio
    async def test_bilibili_com(self):
        adapter = BilibiliAdapter()
        assert await adapter.can_handle("https://www.bilibili.com/video/BV1xx")

    @pytest.mark.asyncio
    async def test_b23_tv(self):
        adapter = BilibiliAdapter()
        assert await adapter.can_handle("https://b23.tv/abc")

    @pytest.mark.asyncio
    async def test_rejects_other_urls(self):
        adapter = BilibiliAdapter()
        assert not await adapter.can_handle("https://example.com")
        assert not await adapter.can_handle("https://douyin.com/video/x")

    def test_supported_platforms(self):
        platforms = BilibiliAdapter.get_supported_platforms()
        assert "bilibili" in platforms

    def test_source_type_is_video(self):
        assert BilibiliAdapter.get_source_type() == SourceType.VIDEO


# ---------------------------------------------------------------------------
# ArticleAdapter.can_handle and helpers
# ---------------------------------------------------------------------------

class TestArticleAdapterCanHandle:
    @pytest.mark.asyncio
    async def test_handles_regular_url(self):
        adapter = ArticleAdapter()
        assert await adapter.can_handle("https://example.com/blog")

    @pytest.mark.asyncio
    async def test_rejects_video_platforms(self):
        adapter = ArticleAdapter()
        assert not await adapter.can_handle("https://www.bilibili.com/video/x")
        assert not await adapter.can_handle("https://www.douyin.com/video/x")
        assert not await adapter.can_handle("https://www.youtube.com/watch?v=x")

    def test_supported_platforms(self):
        platforms = ArticleAdapter.get_supported_platforms()
        assert "article" in platforms
        assert "weixin" in platforms

    def test_source_type_is_article(self):
        assert ArticleAdapter.get_source_type() == SourceType.ARTICLE


class TestArticleAdapterHelpers:
    def test_extract_title_og_title(self):
        html = '<html><head><meta property="og:title" content="OG Title"></head><body><title>Fallback</title></body></html>'
        soup = BeautifulSoup(html, "html.parser")
        adapter = ArticleAdapter()
        assert adapter._extract_title(soup) == "OG Title"

    def test_extract_title_h1(self):
        html = '<html><body><h1>H1 Title</h1><title>Tag Title</title></body></html>'
        soup = BeautifulSoup(html, "html.parser")
        adapter = ArticleAdapter()
        assert adapter._extract_title(soup) == "H1 Title"

    def test_extract_title_fallback_to_title_tag(self):
        html = '<html><head><title>Tag Title</title></head><body></body></html>'
        soup = BeautifulSoup(html, "html.parser")
        adapter = ArticleAdapter()
        assert adapter._extract_title(soup) == "Tag Title"

    def test_extract_title_unknown_when_missing(self):
        html = '<html><body></body></html>'
        soup = BeautifulSoup(html, "html.parser")
        adapter = ArticleAdapter()
        assert adapter._extract_title(soup) == "未知标题"

    def test_extract_author_meta(self):
        html = '<html><head><meta name="author" content="Author Name"></head></html>'
        soup = BeautifulSoup(html, "html.parser")
        adapter = ArticleAdapter()
        assert adapter._extract_author(soup) == "Author Name"

    def test_extract_author_rel(self):
        html = '<html><body><a rel="author">Rel Author</a></body></html>'
        soup = BeautifulSoup(html, "html.parser")
        adapter = ArticleAdapter()
        assert adapter._extract_author(soup) == "Rel Author"

    def test_extract_author_none(self):
        html = '<html><body><p>no author</p></body></html>'
        soup = BeautifulSoup(html, "html.parser")
        adapter = ArticleAdapter()
        assert adapter._extract_author(soup) is None

    def test_extract_content_removes_scripts(self):
        html = '''<html><body>
            <script>alert('x')</script>
            <p>Real content</p>
            <style>.x{}</style>
        </body></html>'''
        soup = BeautifulSoup(html, "html.parser")
        adapter = ArticleAdapter()
        content = adapter._extract_content(soup)
        assert "Real content" in content
        assert "alert" not in content
        assert ".x{}" not in content

    def test_extract_content_uses_article_tag(self):
        html = '''<html><body>
            <p>outside content</p>
            <article><p>article content</p></article>
        </body></html>'''
        soup = BeautifulSoup(html, "html.parser")
        adapter = ArticleAdapter()
        content = adapter._extract_content(soup)
        assert "article content" in content

    def test_extract_content_returns_placeholder_when_empty(self):
        html = '<html><body></body></html>'
        soup = BeautifulSoup(html, "html.parser")
        adapter = ArticleAdapter()
        content = adapter._extract_content(soup)
        assert content  # Should not be empty string

    def test_detect_platform_weixin(self):
        adapter = ArticleAdapter()
        assert adapter._detect_platform("https://mp.weixin.qq.com/s/abc") == "weixin"

    def test_detect_platform_zhihu(self):
        adapter = ArticleAdapter()
        assert adapter._detect_platform("https://zhuanlan.zhihu.com/p/123") == "zhihu"

    def test_detect_platform_medium(self):
        adapter = ArticleAdapter()
        assert adapter._detect_platform("https://medium.com/post") == "medium"

    def test_detect_platform_juejin(self):
        adapter = ArticleAdapter()
        assert adapter._detect_platform("https://juejin.cn/post/123") == "juejin"

    def test_detect_platform_default_web(self):
        adapter = ArticleAdapter()
        assert adapter._detect_platform("https://example.com/blog") == "web"
