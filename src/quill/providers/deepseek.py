"""
DeepSeek LLM Provider
OpenAI-compatible API implementation
"""

import json
from typing import Any, Optional

from openai import AsyncOpenAI

from quill.models import ProviderConfig
from quill.providers.base import BaseLLMProvider


class DeepSeekProvider(BaseLLMProvider):
    """
    DeepSeek provider using OpenAI-compatible API
    This can also be used for any OpenAI-compatible endpoint
    """

    def __init__(self, config: ProviderConfig):
        super().__init__(config)
        self.client = AsyncOpenAI(
            api_key=config.api_key,
            base_url=config.base_url
        )

    async def extract(
        self,
        content: str,
        prompt_template: str,
        **kwargs: Any
    ) -> dict[str, Any]:
        """
        Extract structured information using JSON mode
        """
        system_prompt = """你是一个知识提取助手。请从给定的内容中提取关键信息，并以JSON格式返回结果。

返回的JSON必须包含以下字段：
- summary: 内容摘要（2-3句话）
- key_points: 关键要点列表
- quotes: 金句摘录（如果有）
- tags: 相关标签
- todos: 待办事项（如果内容中提到了需要执行的动作）
- related_topics: 相关主题

请确保返回有效的JSON格式。"""

        user_prompt = prompt_template.format(content=content) if "{content}" in prompt_template else f"{prompt_template}\n\n内容：\n{content}"

        response = await self.client.chat.completions.create(
            model=self.config.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            temperature=kwargs.get("temperature", self.config.temperature),
            max_tokens=kwargs.get("max_tokens", min(self.config.max_tokens, 2000)),  # Cap for speed
            response_format={"type": "json_object"},
            timeout=60.0  # 60s timeout
        )

        result_text = response.choices[0].message.content
        result = json.loads(result_text)

        # Add metadata
        result["_meta"] = {
            "model": self.config.model,
            "provider": "deepseek",
            "tokens_used": response.usage.total_tokens if response.usage else None
        }

        return result

    async def chat(
        self,
        messages: list[dict[str, str]],
        **kwargs: Any
    ) -> str:
        """Simple chat completion"""
        response = await self.client.chat.completions.create(
            model=self.config.model,
            messages=messages,
            temperature=kwargs.get("temperature", self.config.temperature),
            max_tokens=kwargs.get("max_tokens", self.config.max_tokens)
        )
        return response.choices[0].message.content or ""