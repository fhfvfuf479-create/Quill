"""
Article/Web Page Adapter
Extracts main content from web articles
"""

import re
from typing import Optional

import httpx
from bs4 import BeautifulSoup

from quill.models import SourceInfo, SourceType
from quill.adapters.base import BaseSourceAdapter


class ArticleAdapter(BaseSourceAdapter):
    """
    Adapter for web articles and blog posts
    Uses readability-like extraction for main content
    """

    @classmethod
    def get_supported_platforms(cls) -> list[str]:
        return ["article", "web", "blog", "微信文章", "weixin"]

    @classmethod
    def get_source_type(cls) -> SourceType:
        return SourceType.ARTICLE

    async def can_handle(self, url: str) -> bool:
        """
        Check if URL is an article
        This adapter handles any URL that's not a video platform
        """
        # Check if it's NOT a video platform
        video_platforms = ["douyin", "bilibili", "youtube", "tiktok"]
        return not any(platform in url.lower() for platform in video_platforms)

    async def extract_content(self, url: str) -> tuple[str, SourceInfo]:
        """
        Extract article content from URL

        Strategy:
        1. Fetch the page
        2. Extract title and main content
        3. Clean up the content
        """
        async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
            response = await client.get(
                url,
                headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
                }
            )
            html = response.text

        # Parse and extract
        soup = BeautifulSoup(html, "html.parser")
        title = self._extract_title(soup)
        content = self._extract_content(soup)
        author = self._extract_author(soup)

        source_info = SourceInfo(
            type=SourceType.ARTICLE,
            url=url,
            title=title,
            author=author,
            platform=self._detect_platform(url)
        )

        return content, source_info

    def _extract_title(self, soup: BeautifulSoup) -> str:
        """Extract page title"""
        # Try og:title first
        og_title = soup.find("meta", property="og:title")
        if og_title and og_title.get("content"):
            return og_title["content"]

        # Try h1
        h1 = soup.find("h1")
        if h1:
            return h1.get_text(strip=True)

        # Fall back to title tag
        title = soup.find("title")
        if title:
            return title.get_text(strip=True)

        return "未知标题"

    def _extract_content(self, soup: BeautifulSoup) -> str:
        """
        Extract main content using simplified readability approach
        """
        # Remove unwanted elements
        for tag in soup(["script", "style", "nav", "header", "footer", "aside", "iframe", "noscript"]):
            tag.decompose()

        # Try to find main content area
        main_content = None

        # Common content selectors
        content_selectors = [
            "article",
            "[class*='content']",
            "[class*='article']",
            "[class*='post']",
            "[class*='entry']",
            "#content",
            "#article",
            ".main-content",
            "main",
        ]

        for selector in content_selectors:
            main_content = soup.select_one(selector)
            if main_content:
                break

        # If no main content found, use body
        if not main_content:
            main_content = soup.find("body") or soup

        # Extract text
        paragraphs = main_content.find_all(["p", "h1", "h2", "h3", "h4", "h5", "h6", "li"])

        if paragraphs:
            content = "\n\n".join(
                p.get_text(strip=True)
                for p in paragraphs
                if p.get_text(strip=True)
            )
        else:
            content = main_content.get_text(strip=True, separator="\n")

        # Clean up
        content = re.sub(r"\n{3,}", "\n\n", content)
        content = content.strip()

        return content if content else "无法提取文章内容。"

    def _extract_author(self, soup: BeautifulSoup) -> Optional[str]:
        """Try to extract author name"""
        # Common author selectors
        author_selectors = [
            "[class*='author']",
            "[rel='author']",
            "[itemprop='author']",
            "meta[name='author']",
        ]

        for selector in author_selectors:
            element = soup.select_one(selector)
            if element:
                if element.name == "meta":
                    return element.get("content")
                return element.get_text(strip=True)

        return None

    def _detect_platform(self, url: str) -> str:
        """Detect platform from URL"""
        if "mp.weixin.qq.com" in url:
            return "weixin"
        if "zhihu.com" in url:
            return "zhihu"
        if "medium.com" in url:
            return "medium"
        if "juejin.cn" in url:
            return "juejin"
        return "web"