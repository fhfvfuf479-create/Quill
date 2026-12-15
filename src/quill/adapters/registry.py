"""
Source Adapter Registry
Routes URLs to appropriate adapters
"""

from typing import Optional
from quill.adapters.base import BaseSourceAdapter
from quill.adapters.douyin import DouyinAdapter
from quill.adapters.bilibili import BilibiliAdapter
from quill.adapters.article import ArticleAdapter
from quill.models import SourceInfo


class AdapterRegistry:
    """
    Registry for source adapters
    Routes URLs to the appropriate adapter
    """

    def __init__(
        self,
        speech_provider=None,
        bilibili_sessdata: str = "",
        max_duration: int = 600,
        progress_callback=None,
        temp_dir: str = ""
    ):
        """
        Initialize registry

        Args:
            speech_provider: Optional speech recognition provider for video transcription
            bilibili_sessdata: Bilibili SESSDATA cookie for subtitle access
            max_duration: Max seconds to process for transcription (0 = no limit)
            progress_callback: Optional callback(percent: int) for download progress
            temp_dir: Custom temp directory for video downloads
        """
        self.adapters: list[BaseSourceAdapter] = [
            DouyinAdapter(
                speech_provider=speech_provider,
                progress_callback=progress_callback,
                temp_dir=temp_dir,
            ),
            BilibiliAdapter(
                sessdata=bilibili_sessdata,
                speech_provider=speech_provider,
                max_duration=max_duration,
                progress_callback=progress_callback,
                temp_dir=temp_dir
            ),
            ArticleAdapter(),  # Article adapter handles everything else
        ]

    async def get_adapter(self, url: str) -> BaseSourceAdapter:
        """Find the appropriate adapter for a URL"""
        for adapter in self.adapters:
            if await adapter.can_handle(url):
                return adapter
        return self.adapters[-1]  # Default to article adapter

    async def extract(self, url: str) -> tuple[str, SourceInfo]:
        """Extract content from URL using appropriate adapter"""
        adapter = await self.get_adapter(url)
        return await adapter.extract_content(url)

    def get_all_platforms(self) -> list[str]:
        """Return all supported platforms"""
        platforms = []
        for adapter in self.adapters:
            platforms.extend(adapter.get_supported_platforms())
        return platforms