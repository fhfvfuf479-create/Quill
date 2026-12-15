"""
Knowledge Extractor
Uses LLM to extract structured information from content
"""

from typing import Any

from quill.models import ExtractedNote, ExtractionConfig, ProviderConfig, SourceInfo
from quill.providers.base import BaseLLMProvider
from quill.providers.factory import create_provider


# Default extraction prompt template
DEFAULT_PROMPT_TEMPLATE = """请从以下内容中提取关键知识：

{content}

请提取：
1. 摘要（summary）：用2-3句话概括核心内容
2. 关键要点（key_points）：列出最重要的几个要点
3. 金句摘录（quotes）：摘录有价值的句子
4. 标签（tags）：生成相关标签
5. 待办事项（todos）：如果内容中提到了需要执行的动作，请列出
6. 相关主题（related_topics）：与内容相关的其他主题

请以JSON格式返回结果。"""


class KnowledgeExtractor:
    """
    Extracts structured knowledge from raw content using LLM
    """

    def __init__(
        self,
        provider_config: ProviderConfig,
        extraction_config: ExtractionConfig | None = None,
        prompt_template: str | None = None
    ):
        self.provider: BaseLLMProvider = create_provider(provider_config)
        self.extraction_config = extraction_config or ExtractionConfig()
        self.prompt_template = prompt_template or DEFAULT_PROMPT_TEMPLATE

    async def extract(self, content: str, source: SourceInfo) -> ExtractedNote:
        """
        Extract structured note from raw content

        Args:
            content: Raw text content (transcript/article)
            source: Source metadata

        Returns:
            ExtractedNote with structured knowledge
        """
        # Prepare prompt based on config
        prompt = self._build_prompt(content)

        # Call LLM
        result = await self.provider.extract(content, prompt)

        # Build ExtractedNote
        note = ExtractedNote(
            source=source,
            summary=result.get("summary", ""),
            key_points=result.get("key_points", [])[:self.extraction_config.max_key_points],
            quotes=result.get("quotes", [])[:self.extraction_config.max_quotes],
            tags=result.get("tags", [])[:self.extraction_config.max_tags],
            todos=result.get("todos", []) if self.extraction_config.enable_todos else [],
            related_topics=result.get("related_topics", []),
            raw_transcript=content if self.extraction_config.include_raw_transcript else "",
            model_used=result.get("_meta", {}).get("model"),
            tokens_used=result.get("_meta", {}).get("tokens_used"),
        )

        return note

    def _build_prompt(self, content: str) -> str:
        """Build extraction prompt based on configuration"""
        prompt_parts = [self.prompt_template]

        # Add config-specific instructions
        if not self.extraction_config.enable_todos:
            prompt_parts.append("\n注意：不需要提取待办事项。")

        if self.extraction_config.max_key_points:
            prompt_parts.append(f"\n关键要点不超过{self.extraction_config.max_key_points}条。")

        return "\n".join(prompt_parts)

    def get_provider_info(self) -> dict[str, str]:
        """Get current provider information"""
        return self.provider.get_model_info()