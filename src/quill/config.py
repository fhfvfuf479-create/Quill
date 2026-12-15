"""
Configuration Manager
Handles all Quill configuration: API keys, cookies, vault path, etc.
Supports multiple LLM providers
"""

import json
import uuid
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field


class ProviderInfo(BaseModel):
    """Single LLM provider configuration"""
    id: str = Field(default_factory=lambda: str(uuid.uuid4())[:8])
    name: str = ""  # Display name, e.g. "DeepSeek"
    remark: str = ""  # Note/remark
    website: str = ""  # Official website
    api_key: str = ""
    get_key_url: str = ""  # URL to get API key
    base_url: str = ""  # API base URL
    model: str = ""  # Model name
    enabled: bool = True
    is_full_url: bool = False  # Whether base_url is a full URL


class QuillConfig(BaseModel):
    """Main configuration for Quill"""

    # Obsidian / File settings
    notes_save_path: str = r"D:\Obsidian Vault\Knowledge Base\Quill KB"
    obsidian_subfolder: Optional[str] = None
    open_method: str = "obsidian"  # "obsidian", "ima", "custom"
    custom_open_path: str = ""  # Custom app path for opening files
    last_save_dir: str = ""  # Remember last save-as directory

    # LLM Providers (multiple supported)
    providers: list[ProviderInfo] = Field(default_factory=list)
    active_provider_id: str = ""  # Currently selected provider

    # Speech recognition settings
    speech_provider: str = "whisper"  # "whisper" or "siliconflow"
    whisper_model: str = "small"  # tiny, base, small, medium, large
    speech_max_duration: int = 0  # Max seconds to process (0 = no limit, full video)
    whisper_cache_dir: str = ""  # Whisper model cache dir (empty = default ~/.cache/whisper)
    siliconflow_api_key: str = ""

    # Bilibili settings
    bilibili_sessdata: str = ""  # Cookie for B站字幕 access

    # Temp/download paths
    temp_dir: str = ""  # Temp directory for video downloads (empty = D:\...\quill-core\temp)

    # Extraction settings
    enable_todos: bool = True
    include_raw_transcript: bool = False
    max_key_points: int = 15
    max_quotes: int = 8
    max_tags: int = 10

    # Display settings
    recent_notes_count: int = 5  # 0-10, 0=hide recent notes section

    # Custom video player (for preview)
    custom_player_path: str = ""  # Custom video player exe path (e.g. potplayer)

    # History settings
    save_history: bool = True
    history_file: str = "quill_history.json"

    # Legacy fields (for backward compatibility)
    llm_provider: str = "deepseek"
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-chat"
    obsidian_exe_path: str = ""


class ConfigManager:
    """Manages configuration loading and saving"""

    @staticmethod
    def data_dir() -> Path:
        """Get the data directory: next to exe if frozen, otherwise quill-core/"""
        import sys
        if getattr(sys, 'frozen', False):
            return Path(sys.executable).parent
        else:
            return Path(__file__).parent.parent.parent

    def __init__(self, config_path: Optional[str | Path] = None):
        if config_path:
            self.config_path = Path(config_path)
        else:
            self.config_path = self.data_dir() / "config.json"

        self.config: Optional[QuillConfig] = None

    def load(self) -> QuillConfig:
        """Load configuration from file"""
        if self.config_path.exists():
            try:
                with open(self.config_path, "r", encoding="utf-8") as f:
                    data = json.load(f)

                # Migration: rename obsidian_vault_path to notes_save_path (v0.2.0)
                if "obsidian_vault_path" in data and "notes_save_path" not in data:
                    data["notes_save_path"] = data.pop("obsidian_vault_path")

                # Migration: if no providers list, create from legacy fields
                if not data.get("providers") and data.get("deepseek_api_key"):
                    data["providers"] = [{
                        "id": "default",
                        "name": "DeepSeek",
                        "remark": "默认供应商",
                        "website": "https://platform.deepseek.com",
                        "api_key": data.get("deepseek_api_key", ""),
                        "get_key_url": "https://platform.deepseek.com/api-keys",
                        "base_url": data.get("deepseek_base_url", "https://api.deepseek.com"),
                        "model": data.get("deepseek_model", "deepseek-chat"),
                        "enabled": True,
                        "is_full_url": False
                    }]
                    data["active_provider_id"] = "default"

                self.config = QuillConfig(**data)
            except Exception as e:
                print(f"Warning: Failed to load config: {e}")
                self.config = QuillConfig()
        else:
            self.config = QuillConfig()
            self.save()

        return self.config

    def save(self, config: Optional[QuillConfig] = None) -> None:
        """Save configuration to file"""
        if config:
            self.config = config

        if not self.config:
            return

        self.config_path.parent.mkdir(parents=True, exist_ok=True)

        with open(self.config_path, "w", encoding="utf-8") as f:
            json.dump(self.config.model_dump(), f, ensure_ascii=False, indent=2)

    def get_active_provider(self) -> Optional[ProviderInfo]:
        """Get the currently active provider"""
        if not self.config:
            self.load()

        for p in self.config.providers:
            if p.id == self.config.active_provider_id and p.enabled:
                return p

        # Fallback to first enabled provider
        for p in self.config.providers:
            if p.enabled:
                return p

        return None

    def add_provider(self, provider: ProviderInfo) -> None:
        """Add a new provider"""
        if not self.config:
            self.load()
        self.config.providers.append(provider)
        if not self.config.active_provider_id:
            self.config.active_provider_id = provider.id
        self.save()

    def update_provider(self, provider_id: str, **kwargs) -> None:
        """Update a provider"""
        if not self.config:
            self.load()
        for p in self.config.providers:
            if p.id == provider_id:
                for key, value in kwargs.items():
                    if hasattr(p, key):
                        setattr(p, key, value)
                break
        self.save()

    def remove_provider(self, provider_id: str) -> None:
        """Remove a provider"""
        if not self.config:
            self.load()
        self.config.providers = [p for p in self.config.providers if p.id != provider_id]
        if self.config.active_provider_id == provider_id:
            if self.config.providers:
                self.config.active_provider_id = self.config.providers[0].id
            else:
                self.config.active_provider_id = ""
        self.save()