"""
Unit tests for quill.utils
Covers URL extraction, platform detection, ID extraction, and share text cleaning.
"""

import pytest

from quill.utils import (
    extract_url,
    detect_platform,
    extract_bv_id,
    extract_douyin_id,
    clean_share_text,
)


# ---------------------------------------------------------------------------
# extract_url
# ---------------------------------------------------------------------------

class TestExtractUrl:
    def test_plain_url(self):
        assert extract_url("https://example.com") == "https://example.com"

    def test_url_with_trailing_punctuation(self):
        assert extract_url("See https://example.com.") == "https://example.com"
        assert extract_url("(https://example.com)") == "https://example.com"

    def test_douyin_share_text(self):
        text = "5.64 ndN:/ 06/15 https://v.douyin.com/abc123/ 复制此链接，打开Dou音搜索，直接观看视频！"
        result = extract_url(text)
        assert result == "https://v.douyin.com/abc123/"

    def test_bilibili_share_text(self):
        text = "【标题】https://www.bilibili.com/video/BV1xx411c7mD?vd_source=abc 复制此链接"
        result = extract_url(text)
        assert result == "https://www.bilibili.com/video/BV1xx411c7mD?vd_source=abc"

    def test_returns_first_url_when_multiple(self):
        text = "first https://a.com second https://b.com"
        assert extract_url(text) == "https://a.com"

    def test_empty_string_returns_none(self):
        assert extract_url("") is None

    def test_none_returns_none(self):
        assert extract_url(None) is None  # type: ignore[arg-type]

    def test_no_url_returns_none(self):
        assert extract_url("just some text without url") is None

    def test_http_scheme(self):
        assert extract_url("http://example.com") == "http://example.com"


# ---------------------------------------------------------------------------
# detect_platform
# ---------------------------------------------------------------------------

class TestDetectPlatform:
    @pytest.mark.parametrize("url,expected", [
        ("https://www.douyin.com/video/123", "douyin"),
        ("https://v.douyin.com/abc/", "douyin"),
        ("https://www.iesdouyin.com/share/x", "douyin"),
        ("https://www.bilibili.com/video/BV1xx", "bilibili"),
        ("https://b23.tv/abc", "bilibili"),
        ("https://www.youtube.com/watch?v=abc", "youtube"),
        ("https://youtu.be/abc", "youtube"),
        ("https://www.xiaohongshu.com/explore/123", "xiaohongshu"),
        ("https://xhslink.com/abc", "xiaohongshu"),
        ("https://zhuanlan.zhihu.com/p/123", "zhihu"),
        ("https://mp.weixin.qq.com/s/abc", "weixin"),
        ("https://example.com/blog/post", "article"),
        ("https://medium.com/some-post", "article"),
    ])
    def test_platform_detection(self, url, expected):
        assert detect_platform(url) == expected

    def test_empty_url(self):
        assert detect_platform("") == "unknown"

    def test_none_url(self):
        assert detect_platform(None) == "unknown"  # type: ignore[arg-type]

    def test_case_insensitive(self):
        assert detect_platform("HTTPS://WWW.BILIBILI.COM/VIDEO/X") == "bilibili"


# ---------------------------------------------------------------------------
# extract_bv_id
# ---------------------------------------------------------------------------

class TestExtractBvId:
    def test_standard_bilibili_url(self):
        url = "https://www.bilibili.com/video/BV1xx411c7mD"
        assert extract_bv_id(url) == "BV1xx411c7mD"

    def test_bilibili_url_with_query(self):
        url = "https://www.bilibili.com/video/BV1xx411c7mD?vd_source=abc&t=30"
        assert extract_bv_id(url) == "BV1xx411c7mD"

    def test_no_bv_id(self):
        assert extract_bv_id("https://example.com") is None

    def test_b23_short_link(self):
        # b23.tv short links don't have BV id in URL
        assert extract_bv_id("https://b23.tv/abc") is None


# ---------------------------------------------------------------------------
# extract_douyin_id
# ---------------------------------------------------------------------------

class TestExtractDouyinId:
    def test_video_path(self):
        url = "https://www.douyin.com/video/7123456789012345678"
        assert extract_douyin_id(url) == "7123456789012345678"

    def test_modal_id_param(self):
        url = "https://www.douyin.com/discover?modal_id=7123456789012345678"
        assert extract_douyin_id(url) == "7123456789012345678"

    def test_no_id(self):
        assert extract_douyin_id("https://example.com") is None


# ---------------------------------------------------------------------------
# clean_share_text
# ---------------------------------------------------------------------------

class TestCleanShareText:
    def test_removes_douyin_prefix(self):
        # The regex strips the leading "<digits> <word>:" share prefix;
        # any trailing date/content after the colon is preserved.
        text = "5.64 ndN:/ 06/15 这是内容"
        result = clean_share_text(text)
        assert "这是内容" in result
        assert "5.64" not in result
        assert "ndN:" not in result

    def test_removes_trailing_share_instructions(self):
        text = "内容 复制此链接，打开Dou音搜索"
        result = clean_share_text(text)
        assert "复制此链接" not in result
        assert "内容" in result

    def test_empty_string(self):
        assert clean_share_text("") == ""

    def test_none(self):
        assert clean_share_text(None) == ""  # type: ignore[arg-type]

    def test_normal_text_unchanged(self):
        text = "这是一段正常的文字"
        assert clean_share_text(text) == "这是一段正常的文字"
