"""
Provider Factory
Creates LLM providers based on configuration
"""

from quill.models import ProviderConfig
from quill.providers.base import BaseLLMProvider
from quill.providers.deepseek import DeepSeekProvider


# Registry of available providers
PROVIDER_REGISTRY: dict[str, type[BaseLLMProvider]] = {
    "deepseek": DeepSeekProvider,
    "openai": DeepSeekProvider,  # OpenAI uses same interface
    "qwen": DeepSeekProvider,    # Qwen also uses OpenAI-compatible API
}


def create_provider(config: ProviderConfig) -> BaseLLMProvider:
    """
    Create a provider instance based on configuration

    Args:
        config: Provider configuration

    Returns:
        Provider instance

    Raises:
        ValueError: If provider name is not registered
    """
    provider_class = PROVIDER_REGISTRY.get(config.name.lower())

    if provider_class is None:
        raise ValueError(
            f"Unknown provider: {config.name}. "
            f"Available providers: {list(PROVIDER_REGISTRY.keys())}"
        )

    return provider_class(config)


def get_available_providers() -> list[str]:
    """Return list of available provider names"""
    return list(PROVIDER_REGISTRY.keys())