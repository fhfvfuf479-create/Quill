"""
URL Extractor
Intelligently extracts URLs from mixed text (like share messages)
"""

import re
from typing import Optional
from urllib.parse import urlparse


def extract_url(text: str) -> Optional[str]:
    """
    Extract the first URL from mixed text

    Handles common share message formats:
    - "5.64 ndN:/ ... https://v.douyin.com/xxx/ 复制此链接..."
    - "【标题】https://www.bilibili.com/video/xxx?vd_source=xxx"
    - "https://example.com"

    Args:
        text: Raw text that may contain a URL

    Returns:
        The extracted URL, or None if no URL found
    """
    if not text:
        return None

    # URL pattern - matches http/https URLs
    url_pattern = r'https?://[^\s<>"{}|\\^`\[\]]+'

    matches = re.findall(url_pattern, text)
    if matches:
        # Clean up trailing punctuation that might have been captured
        url = matches[0].rstrip('.,;:!?)')

        # Remove common trailing share text that might be attached
        # e.g., "https://xxx 复制此链接" -> "https://xxx"
        # But only if they're not part of the URL query params
        for separator in ['复制此链接', '打开Dou音', '打开抖音', '点击链接']:
            if separator in url:
                url = url.split(separator)[0].rstrip()

        return url

    return None


def detect_platform(url: str) -> str:
    """
    Detect the platform from a URL

    Args:
        url: The URL to analyze

    Returns:
        Platform name: 'douyin', 'bilibili', 'article', etc.
    """
    if not url:
        return "unknown"

    url_lower = url.lower()

    if "douyin.com" in url_lower or "iesdouyin.com" in url_lower:
        return "douyin"
    elif "bilibili.com" in url_lower or "b23.tv" in url_lower:
        return "bilibili"
    elif "youtube.com" in url_lower or "youtu.be" in url_lower:
        return "youtube"
    elif "xiaohongshu.com" in url_lower or "xhslink.com" in url_lower:
        return "xiaohongshu"
    elif "zhihu.com" in url_lower:
        return "zhihu"
    elif "mp.weixin.qq.com" in url_lower:
        return "weixin"
    else:
        return "article"


def extract_bv_id(url: str) -> Optional[str]:
    """Extract BV ID from Bilibili URL"""
    match = re.search(r'/(BV[0-9a-zA-Z]+)', url)
    return match.group(1) if match else None


def extract_douyin_id(url: str) -> Optional[str]:
    """Extract video ID from Douyin URL"""
    patterns = [
        r'/video/(\d+)',
        r'modal_id=(\d+)',
        r'/(\d{19})',
    ]
    for pattern in patterns:
        match = re.search(pattern, url)
        if match:
            return match.group(1)
    return None


def clean_share_text(text: str) -> str:
    """
    Clean share text to extract just the meaningful content

    Args:
        text: Raw share text like "5.64 ndN:/ 06/15 ... 复制此链接..."

    Returns:
        Cleaned text
    """
    if not text:
        return ""

    # Remove common share prefixes (Douyin format)
    text = re.sub(r'^[\d.]+\s+[\w/]+:\s*', '', text)

    # Remove trailing share instructions
    for pattern in ['复制此链接.*', '打开Dou音.*', '打开抖音.*']:
        text = re.sub(pattern, '', text, flags=re.IGNORECASE)

    return text.strip()