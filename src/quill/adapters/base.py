"""
Base Source Adapter Interface
Defines the interface for content source adapters
"""

from abc import ABC, abstractmethod
from typing import Optional

from quill.models import SourceInfo, SourceType


class BaseSourceAdapter(ABC):
    """
    Abstract base class for source adapters
    Each adapter handles a specific content source type
    """

    @abstractmethod
    async def can_handle(self, url: str) -> bool:
        """
        Check if this adapter can handle the given URL

        Args:
            url: The content URL to check

        Returns:
            True if this adapter can handle the URL
        """
        pass

    @abstractmethod
    async def extract_content(self, url: str) -> tuple[str, SourceInfo]:
        """
        Extract raw text content from the URL

        Args:
            url: The content URL

        Returns:
            Tuple of (raw_text_content, source_info)
        """
        pass

    @classmethod
    @abstractmethod
    def get_supported_platforms(cls) -> list[str]:
        """Return list of supported platform names"""
        pass

    @classmethod
    @abstractmethod
    def get_source_type(cls) -> SourceType:
        """Return the source type (video/article)"""
        pass