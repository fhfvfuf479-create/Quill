"""
Unit tests for quill.config.ConfigManager
Covers config loading, saving, migration, and provider management.
"""

import json
from pathlib import Path

import pytest

from quill.config import ConfigManager, ProviderInfo, QuillConfig


# ---------------------------------------------------------------------------
# QuillConfig defaults
# ---------------------------------------------------------------------------

class TestQuillConfigDefaults:
    def test_default_notes_save_path(self):
        cfg = QuillConfig()
        assert cfg.notes_save_path  # non-empty default

    def test_default_providers_empty(self):
        cfg = QuillConfig()
        assert cfg.providers == []

    def test_default_active_provider_id_empty(self):
        cfg = QuillConfig()
        assert cfg.active_provider_id == ""

    def test_default_speech_provider_whisper(self):
        cfg = QuillConfig()
        assert cfg.speech_provider == "whisper"

    def test_default_extraction_settings(self):
        cfg = QuillConfig()
        assert cfg.enable_todos is True
        assert cfg.include_raw_transcript is False
        assert cfg.max_key_points == 15
        assert cfg.max_quotes == 8
        assert cfg.max_tags == 10

    def test_default_save_history_true(self):
        cfg = QuillConfig()
        assert cfg.save_history is True


# ---------------------------------------------------------------------------
# ProviderInfo
# ---------------------------------------------------------------------------

class TestProviderInfo:
    def test_generates_id_by_default(self):
        p = ProviderInfo(name="Test")
        assert p.id  # non-empty auto-generated

    def test_enabled_by_default(self):
        p = ProviderInfo(name="Test")
        assert p.enabled is True

    def test_is_full_url_false_by_default(self):
        p = ProviderInfo(name="Test")
        assert p.is_full_url is False

    def test_two_providers_get_different_ids(self):
        p1 = ProviderInfo(name="A")
        p2 = ProviderInfo(name="B")
        assert p1.id != p2.id


# ---------------------------------------------------------------------------
# ConfigManager - load / save
# ---------------------------------------------------------------------------

class TestConfigManagerLoadSave:
    def test_load_creates_default_when_no_file(self, tmp_path):
        path = tmp_path / "config.json"
        mgr = ConfigManager(path)
        cfg = mgr.load()
        assert isinstance(cfg, QuillConfig)
        assert path.exists()  # Default config saved on first load

    def test_load_existing_config(self, tmp_path):
        path = tmp_path / "config.json"
        path.write_text(json.dumps({
            "notes_save_path": "/custom/path",
            "speech_provider": "siliconflow",
            "siliconflow_api_key": "sk-test",
        }), encoding="utf-8")

        mgr = ConfigManager(path)
        cfg = mgr.load()
        assert cfg.notes_save_path == "/custom/path"
        assert cfg.speech_provider == "siliconflow"
        assert cfg.siliconflow_api_key == "sk-test"

    def test_save_writes_to_file(self, tmp_path):
        path = tmp_path / "config.json"
        mgr = ConfigManager(path)
        cfg = QuillConfig(notes_save_path="/saved/path")
        mgr.save(cfg)

        data = json.loads(path.read_text(encoding="utf-8"))
        assert data["notes_save_path"] == "/saved/path"

    def test_load_corrupt_file_returns_default(self, tmp_path):
        path = tmp_path / "config.json"
        path.write_text("not valid json {{{", encoding="utf-8")

        mgr = ConfigManager(path)
        cfg = mgr.load()
        assert isinstance(cfg, QuillConfig)
        # Should fall back to default notes_save_path
        assert cfg.notes_save_path  # non-empty


# ---------------------------------------------------------------------------
# ConfigManager - migration
# ---------------------------------------------------------------------------

class TestConfigMigration:
    def test_migrates_obsidian_vault_path_to_notes_save_path(self, tmp_path):
        path = tmp_path / "config.json"
        path.write_text(json.dumps({
            "obsidian_vault_path": "/old/vault/path",
        }), encoding="utf-8")

        mgr = ConfigManager(path)
        cfg = mgr.load()
        assert cfg.notes_save_path == "/old/vault/path"
        # Old field should not be in the resulting config
        assert not hasattr(cfg, "obsidian_vault_path")

    def test_does_not_override_notes_save_path_if_both_present(self, tmp_path):
        path = tmp_path / "config.json"
        path.write_text(json.dumps({
            "obsidian_vault_path": "/old/path",
            "notes_save_path": "/new/path",
        }), encoding="utf-8")

        mgr = ConfigManager(path)
        cfg = mgr.load()
        assert cfg.notes_save_path == "/new/path"

    def test_migrates_legacy_deepseek_to_providers(self, tmp_path):
        path = tmp_path / "config.json"
        path.write_text(json.dumps({
            "deepseek_api_key": "sk-legacy",
            "deepseek_base_url": "https://api.deepseek.com",
            "deepseek_model": "deepseek-chat",
        }), encoding="utf-8")

        mgr = ConfigManager(path)
        cfg = mgr.load()
        assert len(cfg.providers) == 1
        assert cfg.providers[0].api_key == "sk-legacy"
        assert cfg.providers[0].base_url == "https://api.deepseek.com"
        assert cfg.providers[0].model == "deepseek-chat"
        assert cfg.active_provider_id == "default"

    def test_no_migration_when_providers_already_set(self, tmp_path):
        path = tmp_path / "config.json"
        path.write_text(json.dumps({
            "providers": [{"id": "x", "name": "Existing", "api_key": "sk-x"}],
            "active_provider_id": "x",
            "deepseek_api_key": "sk-legacy",  # should be ignored
        }), encoding="utf-8")

        mgr = ConfigManager(path)
        cfg = mgr.load()
        assert len(cfg.providers) == 1
        assert cfg.providers[0].id == "x"


# ---------------------------------------------------------------------------
# ConfigManager - provider management
# ---------------------------------------------------------------------------

class TestProviderManagement:
    def test_get_active_provider_returns_selected(self, tmp_path):
        mgr = ConfigManager(tmp_path / "config.json")
        cfg = mgr.load()
        p1 = ProviderInfo(id="p1", name="A", enabled=True)
        p2 = ProviderInfo(id="p2", name="B", enabled=True)
        cfg.providers = [p1, p2]
        cfg.active_provider_id = "p2"
        mgr.save(cfg)

        active = mgr.get_active_provider()
        assert active is not None
        assert active.id == "p2"

    def test_get_active_provider_falls_back_to_first_enabled(self, tmp_path):
        mgr = ConfigManager(tmp_path / "config.json")
        cfg = mgr.load()
        p1 = ProviderInfo(id="p1", name="A", enabled=True)
        p2 = ProviderInfo(id="p2", name="B", enabled=False)
        cfg.providers = [p1, p2]
        cfg.active_provider_id = "nonexistent"
        mgr.save(cfg)

        active = mgr.get_active_provider()
        assert active is not None
        assert active.id == "p1"

    def test_get_active_provider_skips_disabled(self, tmp_path):
        mgr = ConfigManager(tmp_path / "config.json")
        cfg = mgr.load()
        p1 = ProviderInfo(id="p1", name="A", enabled=False)
        p2 = ProviderInfo(id="p2", name="B", enabled=True)
        cfg.providers = [p1, p2]
        cfg.active_provider_id = "p1"  # p1 is disabled
        mgr.save(cfg)

        active = mgr.get_active_provider()
        assert active is not None
        assert active.id == "p2"

    def test_get_active_provider_returns_none_when_empty(self, tmp_path):
        mgr = ConfigManager(tmp_path / "config.json")
        mgr.load()
        assert mgr.get_active_provider() is None

    def test_add_provider(self, tmp_path):
        mgr = ConfigManager(tmp_path / "config.json")
        mgr.load()
        p = ProviderInfo(id="new", name="New Provider", api_key="sk-x")
        mgr.add_provider(p)
        assert len(mgr.config.providers) == 1
        assert mgr.config.providers[0].id == "new"

    def test_add_provider_sets_active_when_empty(self, tmp_path):
        mgr = ConfigManager(tmp_path / "config.json")
        mgr.load()
        p = ProviderInfo(id="first", name="First")
        mgr.add_provider(p)
        assert mgr.config.active_provider_id == "first"

    def test_add_provider_does_not_override_active(self, tmp_path):
        mgr = ConfigManager(tmp_path / "config.json")
        mgr.load()
        mgr.config.providers = [ProviderInfo(id="existing", name="Existing")]
        mgr.config.active_provider_id = "existing"
        mgr.save(mgr.config)

        mgr.add_provider(ProviderInfo(id="new", name="New"))
        assert mgr.config.active_provider_id == "existing"

    def test_update_provider(self, tmp_path):
        mgr = ConfigManager(tmp_path / "config.json")
        mgr.load()
        p = ProviderInfo(id="p1", name="Old", api_key="sk-old")
        mgr.add_provider(p)

        mgr.update_provider("p1", name="New Name", api_key="sk-new")
        assert mgr.config.providers[0].name == "New Name"
        assert mgr.config.providers[0].api_key == "sk-new"

    def test_update_nonexistent_provider_no_error(self, tmp_path):
        mgr = ConfigManager(tmp_path / "config.json")
        mgr.load()
        # Should not raise
        mgr.update_provider("nonexistent", name="X")

    def test_remove_provider(self, tmp_path):
        mgr = ConfigManager(tmp_path / "config.json")
        mgr.load()
        p1 = ProviderInfo(id="p1", name="A")
        p2 = ProviderInfo(id="p2", name="B")
        mgr.add_provider(p1)
        mgr.add_provider(p2)

        mgr.remove_provider("p1")
        assert len(mgr.config.providers) == 1
        assert mgr.config.providers[0].id == "p2"

    def test_remove_active_provider_resets_active(self, tmp_path):
        mgr = ConfigManager(tmp_path / "config.json")
        mgr.load()
        p1 = ProviderInfo(id="p1", name="A")
        p2 = ProviderInfo(id="p2", name="B")
        mgr.add_provider(p1)
        mgr.add_provider(p2)
        mgr.config.active_provider_id = "p1"
        mgr.save(mgr.config)

        mgr.remove_provider("p1")
        # Active should fall back to first remaining provider
        assert mgr.config.active_provider_id == "p2"

    def test_remove_last_provider_clears_active(self, tmp_path):
        mgr = ConfigManager(tmp_path / "config.json")
        mgr.load()
        p = ProviderInfo(id="p1", name="Only")
        mgr.add_provider(p)
        mgr.config.active_provider_id = "p1"
        mgr.save(mgr.config)

        mgr.remove_provider("p1")
        assert mgr.config.active_provider_id == ""
        assert len(mgr.config.providers) == 0
