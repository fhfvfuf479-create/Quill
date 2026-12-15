"""
Data models for Quill
Defines the unified note structure for extraction results
"""

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class SourceType(str, Enum):
    VIDEO = "video"
    ARTICLE = "article"


class SourceInfo(BaseModel):
    """Source metadata"""
    type: SourceType
    url: str
    title: str
    author: Optional[str] = None
    captured_at: datetime = Field(default_factory=datetime.now)
    platform: Optional[str] = None  # douyin, bilibili, weixin, etc.


class ExtractedNote(BaseModel):
    """
    Unified extraction result structure
    This is the intermediate format that will be rendered to Markdown
    """
    source: SourceInfo
    summary: str = ""
    key_points: list[str] = Field(default_factory=list)
    quotes: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    todos: list[str] = Field(default_factory=list)  # Optional, controlled by settings
    related_topics: list[str] = Field(default_factory=list)
    raw_transcript: str = ""

    # Metadata
    model_used: Optional[str] = None
    extraction_time: datetime = Field(default_factory=datetime.now)
    tokens_used: Optional[int] = None


class ExtractionConfig(BaseModel):
    """Configuration for extraction behavior"""
    enable_todos: bool = True  # Whether to extract action items
    include_raw_transcript: bool = False  # Whether to include full transcript
    max_key_points: int = 10
    max_quotes: int = 5
    max_tags: int = 8


class ProviderConfig(BaseModel):
    """Configuration for LLM provider"""
    name: str = "deepseek"
    api_key: str = ""
    base_url: str = "https://api.deepseek.com"
    model: str = "deepseek-chat"
    temperature: float = 0.7
    max_tokens: int = 4096