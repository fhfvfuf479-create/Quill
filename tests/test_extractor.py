"""
Unit tests for quill.extractor.KnowledgeExtractor
Uses a mock LLM provider to avoid real API calls.
"""

from datetime import datetime
from typing import Any

import pytest

from quill.models import (
    ExtractedNote,
    ExtractionConfig,
    ProviderConfig,
    SourceInfo,
    SourceType,
)
from quill.providers.base import BaseLLMProvider
from quill.extractor import KnowledgeExtractor


class MockLLMProvider(BaseLLMProvider):
    """Mock LLM provider that returns a fixed extraction result."""

    def __init__(self, config: ProviderConfig, result: dict[str, Any] | None = None):
        super().__init__(config)
        self._result = result or {
            "summary": "Mock summary",
            "key_points": ["point 1", "point 2", "point 3"],
            "quotes": ["quote 1"],
            "tags": ["tag1", "tag2"],
            "todos": ["todo 1"],
            "related_topics": ["topic A"],
            "_meta": {"model": "mock-model", "tokens_used": 100},
        }
        self.last_content: str | None = None
        self.last_prompt: str | None = None
        self.call_count = 0

    async def extract(self, content: str, prompt_template: str, **kwargs: Any) -> dict[str, Any]:
        self.last_content = content
        self.last_prompt = prompt_template
        self.call_count += 1
        return self._result

    async def chat(self, messages: list[dict[str, str]], **kwargs: Any) -> str:
        return "mock response"


def make_source() -> SourceInfo:
    return SourceInfo(
        type=SourceType.VIDEO,
        url="https://www.bilibili.com/video/BV1xx411c7mD",
        title="Test Video",
        author="Tester",
        platform="bilibili",
        captured_at=datetime(2026, 1, 15, 14, 30),
    )


def make_extractor(
    mock_result: dict[str, Any] | None = None,
    extraction_config: ExtractionConfig | None = None,
) -> tuple[KnowledgeExtractor, MockLLMProvider]:
    """Build a KnowledgeExtractor with a mock provider injected."""
    provider_config = ProviderConfig(name="deepseek", api_key="sk-test")
    mock = MockLLMProvider(provider_config, result=mock_result)

    extractor = KnowledgeExtractor(
        provider_config=provider_config,
        extraction_config=extraction_config or ExtractionConfig(),
    )
    # Inject the mock provider (bypass factory)
    extractor.provider = mock
    return extractor, mock


# ---------------------------------------------------------------------------
# extract()
# ---------------------------------------------------------------------------

class TestKnowledgeExtractorExtract:
    @pytest.mark.asyncio
    async def test_returns_extracted_note(self):
        extractor, _ = make_extractor()
        note = await extractor.extract("some content", make_source())
        assert isinstance(note, ExtractedNote)

    @pytest.mark.asyncio
    async def test_preserves_source_info(self):
        extractor, _ = make_extractor()
        source = make_source()
        note = await extractor.extract("content", source)
        assert note.source == source

    @pytest.mark.asyncio
    async def test_extracts_summary(self):
        extractor, _ = make_extractor(mock_result={"summary": "My summary"})
        note = await extractor.extract("content", make_source())
        assert note.summary == "My summary"

    @pytest.mark.asyncio
    async def test_extracts_key_points(self):
        extractor, _ = make_extractor(mock_result={"key_points": ["a", "b"]})
        note = await extractor.extract("content", make_source())
        assert note.key_points == ["a", "b"]

    @pytest.mark.asyncio
    async def test_extracts_quotes(self):
        extractor, _ = make_extractor(mock_result={"quotes": ["q1", "q2"]})
        note = await extractor.extract("content", make_source())
        assert note.quotes == ["q1", "q2"]

    @pytest.mark.asyncio
    async def test_extracts_tags(self):
        extractor, _ = make_extractor(mock_result={"tags": ["t1", "t2"]})
        note = await extractor.extract("content", make_source())
        assert note.tags == ["t1", "t2"]

    @pytest.mark.asyncio
    async def test_extracts_todos(self):
        extractor, _ = make_extractor(mock_result={"todos": ["do x"]})
        note = await extractor.extract("content", make_source())
        assert note.todos == ["do x"]

    @pytest.mark.asyncio
    async def test_extracts_related_topics(self):
        extractor, _ = make_extractor(mock_result={"related_topics": ["rt1"]})
        note = await extractor.extract("content", make_source())
        assert note.related_topics == ["rt1"]

    @pytest.mark.asyncio
    async def test_passes_content_to_provider(self):
        extractor, mock = make_extractor()
        await extractor.extract("my test content", make_source())
        assert mock.last_content == "my test content"

    @pytest.mark.asyncio
    async def test_passes_prompt_to_provider(self):
        extractor, mock = make_extractor()
        await extractor.extract("content", make_source())
        assert mock.last_prompt is not None
        assert "关键知识" in mock.last_prompt  # Default prompt contains this


# ---------------------------------------------------------------------------
# ExtractionConfig limits
# ---------------------------------------------------------------------------

class TestExtractionConfigLimits:
    @pytest.mark.asyncio
    async def test_limits_key_points(self):
        config = ExtractionConfig(max_key_points=2)
        extractor, _ = make_extractor(
            mock_result={"key_points": ["a", "b", "c", "d"]},
            extraction_config=config,
        )
        note = await extractor.extract("content", make_source())
        assert len(note.key_points) == 2
        assert note.key_points == ["a", "b"]

    @pytest.mark.asyncio
    async def test_limits_quotes(self):
        config = ExtractionConfig(max_quotes=1)
        extractor, _ = make_extractor(
            mock_result={"quotes": ["q1", "q2", "q3"]},
            extraction_config=config,
        )
        note = await extractor.extract("content", make_source())
        assert len(note.quotes) == 1

    @pytest.mark.asyncio
    async def test_limits_tags(self):
        config = ExtractionConfig(max_tags=2)
        extractor, _ = make_extractor(
            mock_result={"tags": ["t1", "t2", "t3"]},
            extraction_config=config,
        )
        note = await extractor.extract("content", make_source())
        assert len(note.tags) == 2

    @pytest.mark.asyncio
    async def test_disables_todos_when_config_says_so(self):
        config = ExtractionConfig(enable_todos=False)
        extractor, _ = make_extractor(
            mock_result={"todos": ["should be ignored"]},
            extraction_config=config,
        )
        note = await extractor.extract("content", make_source())
        assert note.todos == []

    @pytest.mark.asyncio
    async def test_includes_raw_transcript_when_enabled(self):
        config = ExtractionConfig(include_raw_transcript=True)
        extractor, _ = make_extractor(extraction_config=config)
        note = await extractor.extract("raw transcript text", make_source())
        assert note.raw_transcript == "raw transcript text"

    @pytest.mark.asyncio
    async def test_excludes_raw_transcript_by_default(self):
        extractor, _ = make_extractor()
        note = await extractor.extract("raw transcript text", make_source())
        assert note.raw_transcript == ""


# ---------------------------------------------------------------------------
# Metadata
# ---------------------------------------------------------------------------

class TestExtractionMetadata:
    @pytest.mark.asyncio
    async def test_records_model_used(self):
        extractor, _ = make_extractor(
            mock_result={"_meta": {"model": "deepseek-chat"}}
        )
        note = await extractor.extract("content", make_source())
        assert note.model_used == "deepseek-chat"

    @pytest.mark.asyncio
    async def test_records_tokens_used(self):
        extractor, _ = make_extractor(
            mock_result={"_meta": {"tokens_used": 500}}
        )
        note = await extractor.extract("content", make_source())
        assert note.tokens_used == 500

    @pytest.mark.asyncio
    async def test_no_meta_returns_none(self):
        extractor, _ = make_extractor(mock_result={"summary": "x"})
        note = await extractor.extract("content", make_source())
        assert note.model_used is None
        assert note.tokens_used is None


# ---------------------------------------------------------------------------
# Prompt building
# ---------------------------------------------------------------------------

class TestPromptBuilding:
    @pytest.mark.asyncio
    async def test_disables_todos_adds_instruction(self):
        config = ExtractionConfig(enable_todos=False)
        extractor, mock = make_extractor(extraction_config=config)
        await extractor.extract("content", make_source())
        assert "不需要提取待办事项" in mock.last_prompt

    @pytest.mark.asyncio
    async def test_max_key_points_added_to_prompt(self):
        config = ExtractionConfig(max_key_points=5)
        extractor, mock = make_extractor(extraction_config=config)
        await extractor.extract("content", make_source())
        assert "5" in mock.last_prompt

    @pytest.mark.asyncio
    async def test_get_provider_info(self):
        extractor, _ = make_extractor()
        info = extractor.get_provider_info()
        assert "provider" in info
        assert "model" in info
