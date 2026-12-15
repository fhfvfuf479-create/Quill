"""
Base LLM Provider Interface
Defines the pluggable interface for different LLM providers
"""

from abc import ABC, abstractmethod
from typing import Any, Optional

from quill.models import ProviderConfig


class BaseLLMProvider(ABC):
    """
    Abstract base class for LLM providers
    All providers must implement this interface
    """

    def __init__(self, config: ProviderConfig):
        self.config = config

    @abstractmethod
    async def extract(
        self,
        content: str,
        prompt_template: str,
        **kwargs: Any
    ) -> dict[str, Any]:
        """
        Extract structured information from content

        Args:
            content: The raw content (transcript/article text)
            prompt_template: The extraction prompt template
            **kwargs: Additional parameters

        Returns:
            Structured extraction result as dict
        """
        pass

    @abstractmethod
    async def chat(
        self,
        messages: list[dict[str, str]],
        **kwargs: Any
    ) -> str:
        """
        Simple chat completion

        Args:
            messages: List of message dicts with role and content
            **kwargs: Additional parameters

        Returns:
            Assistant response text
        """
        pass

    def get_model_info(self) -> dict[str, str]:
        """Return information about the current model"""
        return {
            "provider": self.config.name,
            "model": self.config.model,
            "base_url": self.config.base_url
        }