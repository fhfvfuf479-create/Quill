"""
QWebChannel Bridge - the communication layer between React frontend and Python backend.

Exposes backend methods to JavaScript via @pyqtSlot decorators.
Long-running operations (extraction, batch, update check) run in QThread
and push progress/results via pyqtSignal (see doc section 2.4).

Usage:
    bridge = BackendBridge()
    channel = QWebChannel()
    channel.registerObject("backend", bridge)
    view.page().setWebChannel(channel)

Frontend calls:
    - Synchronous: window.backend.get_config(function(result) { ... })
    - Async: listen to signals via window.backend.extraction_progress.connect(callback)
             then call window.backend.start_extraction(url)
"""

import asyncio
import json
import os
import subprocess
import sys
import urllib.parse
import webbrowser
from datetime import datetime
from pathlib import Path
from typing import Optional

from PyQt6.QtCore import QObject, QThread, pyqtSignal, pyqtSlot


def _portable_history_path() -> Path:
    """V3-3 便携化：历史记录统一写入 AppData/data/quill_history.json。"""
    from quill.paths import data_dir
    return data_dir() / "quill_history.json"


# ---------------------------------------------------------------------------
# History Manager
# ---------------------------------------------------------------------------

class HistoryManager:
    """Manages extraction history records (JSON file)."""

    def __init__(self, history_path: Path):
        self.history_path = history_path

    def load(self) -> list[dict]:
        if not self.history_path.exists():
            return []
        try:
            with open(self.history_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return []

    def save(self, history: list[dict]) -> None:
        self.history_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.history_path, "w", encoding="utf-8") as f:
            json.dump(history, f, ensure_ascii=False, indent=2)

    def add(self, url: str, title: str, file_path: str,
            status: str = "success", error: str = "") -> None:
        history = self.load()
        history.append({
            "url": url,
            "title": title,
            "file_path": file_path,
            "status": status,
            "error": error,
            "timestamp": datetime.now().isoformat(),
        })
        self.save(history)

    def delete(self, timestamp: str) -> None:
        history = self.load()
        history = [h for h in history if h.get("timestamp") != timestamp]
        self.save(history)

    def clear(self) -> None:
        self.save([])


# ---------------------------------------------------------------------------
# Extraction Worker (single URL)
# ---------------------------------------------------------------------------

class ExtractionWorker(QThread):
    """Background worker for a single URL extraction."""
    progress = pyqtSignal(str, int)   # (status_text, percent 0-100, -1=indeterminate)
    finished_signal = pyqtSignal(str)  # result JSON {file_path, title}
    error = pyqtSignal(str)            # error message

    def __init__(self, url: str, config):
        super().__init__()
        self.url = url
        self.config = config
        self._cancelled = False

    def cancel(self) -> None:
        """Request cancellation. Worker checks _cancelled between stages."""
        self._cancelled = True

    def _check_cancel(self, stage_name: str = "") -> None:
        if self._cancelled:
            raise RuntimeError(f"已取消摘录{'（'+stage_name+'）' if stage_name else ''}")

    def run(self):
        loop = None
        try:
            # V3-2 兜底：ffmpeg 探测已移至后台线程，提取前带超时等待其完成，
            # 保证音频相关子流程依赖的 PATH 已就绪。
            from quill.app import wait_ffmpeg_probe
            wait_ffmpeg_probe()

            self.progress.emit("正在初始化...", -1)
            from time import time
            t0 = time()

            # ---- Stage 0: Log config for debugging ----
            print("=" * 60)
            print(f"[EXTRACT] URL: {self.url}")
            print(f"[EXTRACT] temp_dir: '{getattr(self.config, 'temp_dir', '')}'")
            print(f"[EXTRACT] whisper_cache_dir: '{getattr(self.config, 'whisper_cache_dir', '')}'")
            print(f"[EXTRACT] whisper_model: '{self.config.whisper_model}'")
            print(f"[EXTRACT] notes_save_path: '{self.config.notes_save_path}'")
            active_provider_id = getattr(self.config, 'active_provider_id', '')
            active_provider = None
            for p in self.config.providers:
                if p.id == active_provider_id and p.enabled:
                    active_provider = p
                    break
            if not active_provider:
                for p in self.config.providers:
                    if p.enabled:
                        active_provider = p
                        break
            if active_provider:
                print(f"[EXTRACT] LLM provider: {active_provider.name} model={active_provider.model} key={'***' if active_provider.api_key else '(未配置)'}")
            else:
                print(f"[EXTRACT] LLM provider: 未配置")
            print("=" * 60)

            # ---- Stage 1: Speech provider ----
            speech_provider = None
            try:
                if self.config.speech_provider == "whisper":
                    from quill.providers.speech import WhisperProvider
                    self.progress.emit("加载语音识别模型...", -1)
                    sp = WhisperProvider(
                        cache_dir=getattr(self.config, "whisper_cache_dir", ""),
                    )
                    if sp.is_available():
                        speech_provider = sp
                    else:
                        self.progress.emit("语音识别未安装，跳过转录", -1)
                        print("[EXTRACT] Whisper 未安装")
                elif self.config.speech_provider == "siliconflow":
                    from quill.providers.speech import SiliconFlowProvider
                    self.progress.emit("连接语音识别服务...", -1)
                    sp = SiliconFlowProvider(
                        api_key=self.config.siliconflow_api_key,
                    )
                    speech_provider = sp
            except Exception as e:
                print(f"[EXTRACT] 语音识别初始化失败: {e}")
                self.progress.emit("语音识别不可用，使用内容提取", -1)

            # ---- Stage 2: Content extraction ----
            from quill.adapters.registry import AdapterRegistry

            def download_progress(text: str, pct: int):
                self.progress.emit(text, pct)

            self.progress.emit("正在解析链接...", 5)
            adapter_registry = AdapterRegistry(
                speech_provider=speech_provider,
                bilibili_sessdata=self.config.bilibili_sessdata,
                max_duration=getattr(self.config, "speech_max_duration", 600),
                progress_callback=download_progress,
                temp_dir=getattr(self.config, "temp_dir", ""),
            )

            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

            self.progress.emit("正在下载并解析内容...", 15)
            content, source_info = loop.run_until_complete(
                adapter_registry.extract(self.url)
            )
            print(f"[EXTRACT] 内容提取完成: {len(content)} 字符")
            self.progress.emit(f"已获取内容 ({len(content)} 字)", 35)

            if len(content) < 20:
                err = f"内容太短 ({len(content)} 字符)，可能提取失败"
                print(f"[EXTRACT] 失败: {err}")
                self._save_history(self.url, "处理失败", "", "failed", err)
                self.error.emit(err)
                loop.close()
                loop = None
                return

            # ---- Stage 3: AI extraction (with fallback) ----
            self._check_cancel('进入AI提取')
            self.progress.emit("AI 提取关键知识中...", 50)
            from quill.extractor import KnowledgeExtractor
            from quill.models import ProviderConfig, ExtractionConfig, ExtractedNote

            provider_config = self._build_provider_config()
            print(f"[EXTRACT] LLM: name={provider_config.name} model={provider_config.model} key={'***' if provider_config.api_key else '(空)'}")

            extraction_config = ExtractionConfig(
                enable_todos=self.config.enable_todos,
                include_raw_transcript=self.config.include_raw_transcript,
                max_key_points=self.config.max_key_points,
                max_quotes=self.config.max_quotes,
                max_tags=self.config.max_tags,
            )

            note = None
            ai_error = None
            try:
                extractor = KnowledgeExtractor(provider_config, extraction_config)
                note = loop.run_until_complete(extractor.extract(content, source_info))
                self.progress.emit("AI 提取完成", 80)
                self._check_cancel('AI提取完成后')
                print(f"[EXTRACT] AI 提取成功: summary={note.summary[:50] if note.summary else '(空)'}")
            except Exception as ai_e:
                ai_error = ai_e
                print(f"[EXTRACT] AI 提取失败: {ai_e}")
                self.progress.emit(f"AI 提取失败，保存原始内容...", 75)
                # Build a basic note from raw content
                note = ExtractedNote(
                    source=source_info,
                    summary=content[:200] if content else "(无内容)",
                    key_points=[],
                    quotes=[],
                    tags=[],
                    todos=[],
                    related_topics=[],
                    raw_transcript=content,
                    model_used=None,
                )
                print(f"[EXTRACT] 使用原始转录内容创建基础笔记")

            # ---- Stage 4: Save note ----
            self.progress.emit("保存到 Obsidian...", 90)
            from quill.store import ObsidianStore
            store = ObsidianStore(self.config.notes_save_path)
            file_path = store.write_note(note)

            # Save history
            hist_status = "success" if ai_error is None else "partial"
            hist_title = note.source.title or source_info.title
            self._save_history(self.url, hist_title, str(file_path), hist_status)

            elapsed = int(time() - t0)
            if ai_error:
                self.progress.emit(f"完成 (AI失败，已保存原文) ({elapsed}s)", 100)
                ai_msg = str(ai_error)
                result = json.dumps({
                    "file_path": str(file_path),
                    "title": hist_title,
                    "warning": f"AI 提取失败（{ai_msg[:100]}），已保存原始转录内容",
                })
            else:
                self.progress.emit(f"完成 (耗时 {elapsed}s)", 100)
                result = json.dumps({
                    "file_path": str(file_path),
                    "title": hist_title,
                })
            self.finished_signal.emit(result)

        except Exception as e:
            print(f"[EXTRACT] 致命错误: {e}")
            import traceback
            traceback.print_exc()
            self._save_history(self.url, "处理失败", "", "failed", str(e))
            self.error.emit(str(e))
        finally:
            if loop:
                loop.close()

    def _build_provider_config(self):
        """Build ProviderConfig from the active provider in config."""
        from quill.models import ProviderConfig

        # Provider-specific defaults for base_url and model
        PROVIDER_DEFAULTS = {
            "deepseek": {"base_url": "https://api.deepseek.com", "model": "deepseek-chat"},
            "openai": {"base_url": "https://api.openai.com/v1", "model": "gpt-4o-mini"},
            "qwen": {"base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1", "model": "qwen-plus"},
        }

        # Try new multi-provider system first
        active = None
        for p in self.config.providers:
            if p.id == self.config.active_provider_id and p.enabled:
                active = p
                break
        if not active:
            for p in self.config.providers:
                if p.enabled:
                    active = p
                    break

        if active:
            name_lower = active.name.lower()
            defaults = PROVIDER_DEFAULTS.get(name_lower, PROVIDER_DEFAULTS["deepseek"])
            base_url = active.base_url or defaults["base_url"]
            model = active.model or defaults["model"]
            print(f"[EXTRACT] Provider: name={active.name} base_url={base_url} model={model} key={'***' if active.api_key else '(空)'}")
            return ProviderConfig(
                name=active.name,
                api_key=active.api_key,
                base_url=base_url,
                model=model,
            )

        # Fallback to legacy fields
        legacy_defaults = PROVIDER_DEFAULTS.get(self.config.llm_provider.lower(), PROVIDER_DEFAULTS["deepseek"])
        return ProviderConfig(
            name=self.config.llm_provider,
            api_key=self.config.deepseek_api_key,
            base_url=self.config.deepseek_base_url or legacy_defaults["base_url"],
            model=self.config.deepseek_model or legacy_defaults["model"],
        )

    def _save_history(self, url, title, file_path, status="success", error=""):
        from quill.config import ConfigManager
        history_path = _portable_history_path()
        manager = HistoryManager(history_path)
        manager.add(url, title, file_path, status, error)


# ---------------------------------------------------------------------------
# Batch Extraction Worker
# ---------------------------------------------------------------------------

class BatchExtractionWorker(QThread):
    """Background worker for batch URL extraction."""
    task_progress = pyqtSignal(str, int, int)  # (url, current, total)
    task_done = pyqtSignal(str, str, str)      # (url, status, result_json)
    batch_finished = pyqtSignal(str)            # summary JSON
    error = pyqtSignal(str)

    def __init__(self, urls: list[str], config):
        super().__init__()
        self.urls = urls
        self.config = config
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    def run(self):
        from time import time
        from quill.adapters.registry import AdapterRegistry
        from quill.extractor import KnowledgeExtractor
        from quill.models import ProviderConfig, ExtractionConfig
        from quill.store import ObsidianStore
        from quill.config import ConfigManager

        # V3-2 兜底：提取前带超时等待后台 ffmpeg 探测完成（保证 PATH 就绪）
        from quill.app import wait_ffmpeg_probe
        wait_ffmpeg_probe()

        total = len(self.urls)
        results = []
        success_count = 0
        t0 = time()

        # Build shared components
        provider_config = self._build_provider_config()
        extraction_config = ExtractionConfig(
            enable_todos=self.config.enable_todos,
            include_raw_transcript=self.config.include_raw_transcript,
            max_key_points=self.config.max_key_points,
            max_quotes=self.config.max_quotes,
            max_tags=self.config.max_tags,
        )
        extractor = KnowledgeExtractor(provider_config, extraction_config)
        store = ObsidianStore(self.config.notes_save_path)
        history_path = _portable_history_path()
        history = HistoryManager(history_path)

        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

        for i, url in enumerate(self.urls, 1):
            if self._cancelled:
                break
            self.task_progress.emit(url, i, total)
            result = {"url": url, "success": False, "file_path": "", "title": "", "error": ""}

            try:
                # Speech provider (recreated per task to avoid state issues)
                speech_provider = None
                try:
                    if self.config.speech_provider == "whisper":
                        from quill.providers.speech import WhisperProvider
                        sp = WhisperProvider(
                            model_size=self.config.whisper_model,
                            cache_dir=getattr(self.config, "whisper_cache_dir", ""),
                        )
                        if sp.is_available():
                            speech_provider = sp
                    elif self.config.speech_provider == "siliconflow":
                        from quill.providers.speech import SiliconFlowProvider
                        sp = SiliconFlowProvider(
                            api_key=self.config.siliconflow_api_key,
                        )
                        speech_provider = sp
                except Exception as e:
                    print(f"语音识别初始化失败: {e}")

                adapter_registry = AdapterRegistry(
                    speech_provider=speech_provider,
                    bilibili_sessdata=self.config.bilibili_sessdata,
                    max_duration=getattr(self.config, "speech_max_duration", 600),
                    temp_dir=getattr(self.config, "temp_dir", ""),
                )

                content, source_info = loop.run_until_complete(
                    adapter_registry.extract(url)
                )

                if len(content) < 20:
                    raise ValueError(f"内容太短 ({len(content)} 字符)")

                note = loop.run_until_complete(extractor.extract(content, source_info))
                file_path = store.write_note(note)

                result["success"] = True
                result["file_path"] = str(file_path)
                result["title"] = source_info.title
                success_count += 1
                history.add(url, source_info.title, str(file_path), "success")

            except Exception as e:
                result["error"] = str(e)
                history.add(url, "处理失败", "", "failed", str(e))

            results.append(result)
            self.task_done.emit(url, "success" if result["success"] else "failed",
                                json.dumps(result))

        loop.close()

        summary = {
            "total": total,
            "success": success_count,
            "failed": total - success_count,
            "elapsed_seconds": int(time() - t0),
            "results": results,
        }
        self.batch_finished.emit(json.dumps(summary))

    def _build_provider_config(self):
        from quill.models import ProviderConfig
        active = None
        for p in self.config.providers:
            if p.id == self.config.active_provider_id and p.enabled:
                active = p
                break
        if not active:
            for p in self.config.providers:
                if p.enabled:
                    active = p
                    break
        if active:
            return ProviderConfig(
                name=active.name,
                api_key=active.api_key,
                base_url=active.base_url,
                model=active.model,
            )
        return ProviderConfig(
            name=self.config.llm_provider,
            api_key=self.config.deepseek_api_key,
            base_url=self.config.deepseek_base_url,
            model=self.config.deepseek_model,
        )


# ---------------------------------------------------------------------------
# Update Checker
# ---------------------------------------------------------------------------

class UpdateChecker(QThread):
    """Checks GitHub releases for a newer version.
    Primary: scrape /releases/latest HTML (no rate limit).
    Fallback: GitHub API + cache.
    """
    update_available = pyqtSignal(str, str)  # (latest_version, download_url)
    no_update = pyqtSignal()
    check_error = pyqtSignal(str)

    GITHUB_RELEASES = "https://github.com/Serendipity103/Quill/releases/latest"
    GITHUB_API = "https://api.github.com/repos/Serendipity103/Quill/releases/latest"

    @staticmethod
    def _cache_file() -> str:
        """V3-3 便携化：更新缓存写入 AppData/data/update_cache.json
        （原 ~/.quill_update_cache.json，旧文件由 paths.migrate_legacy_data 迁移）。"""
        from quill.paths import update_cache_file
        return str(update_cache_file())

    def __init__(self, current_version: str):
        super().__init__()
        self.current_version = current_version

    @staticmethod
    def _parse_from_html(html: str):
        """Extract (tag, html_url) from GitHub releases HTML page."""
        import re
        # /Serendipity103/Quill/releases/tag/v0.1.0
        m = re.search(r"/Serendipity103/Quill/releases/tag/([^\"'\s<>]+)", html)
        if not m:
            m = re.search(r"/releases/tag/([^\"'\s<>]+)", html)
        if m:
            tag = m.group(1).strip()
            return (tag, f"https://github.com/Serendipity103/Quill/releases/tag/{tag}")
        return None

    def _finish(self, tag: str, html_url: str):
        import time
        self._save_cache(tag, html_url)
        latest = tag.lstrip("v").strip()
        if self._is_newer(latest, self.current_version):
            self.update_available.emit(latest, html_url)
        else:
            self.no_update.emit()

    def _fail_from_cache_or_error(self, msg: str):
        cached = self._load_cache()
        if cached:
            tag, html_url = cached
            self._finish(tag, html_url)
        else:
            self.check_error.emit(msg)

    def run(self):
        import requests
        result = None

        # 1) HTML page (most reliable, no rate limit)
        try:
            resp = requests.get(
                self.GITHUB_RELEASES,
                timeout=15,
                allow_redirects=True,
                headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                    "Accept": "text/html,application/xhtml+xml",
                    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
                },
            )
            if resp.status_code == 200:
                result = self._parse_from_html(resp.text)
        except Exception:
            pass

        # 2) API fallback
        if not result:
            try:
                resp = requests.get(
                    self.GITHUB_API,
                    timeout=10,
                    headers={
                        "Accept": "application/vnd.github+json",
                        "User-Agent": "Quill-App",
                    },
                )
                if resp.status_code == 200:
                    data = resp.json()
                    tag = data.get("tag_name", "")
                    url = data.get("html_url", "")
                    if tag:
                        result = (tag, url)
            except Exception:
                pass

        if result:
            self._finish(*result)
        else:
            self._fail_from_cache_or_error("无法连接到 GitHub，请检查网络后重试")

    @classmethod
    def _load_cache(cls):
        """Load cached release info (TTL = 24 hours)."""
        import time
        try:
            import json
            if os.path.exists(cls._cache_file()):
                with open(cls._cache_file(), "r", encoding="utf-8") as f:
                    data = json.load(f)
                age = time.time() - data.get("timestamp", 0)
                if age < 86400:  # 24 hours
                    return (data.get("tag", ""), data.get("html_url", ""))
        except Exception:
            pass
        return None

    @classmethod
    def _save_cache(cls, tag: str, html_url: str):
        """Save release info to cache."""
        import time
        try:
            import json
            data = {"tag": tag, "html_url": html_url, "timestamp": time.time()}
            with open(cls._cache_file(), "w", encoding="utf-8") as f:
                json.dump(data, f)
        except Exception:
            pass

    @staticmethod
    def _is_newer(latest: str, current: str) -> bool:
        """Compare semantic version strings (e.g. '0.3.0' > '0.2.0')."""
        try:
            def parse(v):
                return tuple(int(x) for x in v.split("."))
            return parse(latest) > parse(current)
        except Exception:
            return False


# ---------------------------------------------------------------------------
# Weekly Summary Worker
# ---------------------------------------------------------------------------

class WeeklySummaryWorker(QThread):
    """Background worker that generates an AI summary of this week's notes."""
    summary_ready = pyqtSignal(str)
    summary_error = pyqtSignal(str)

    def __init__(self, config):
        super().__init__()
        self.config = config

    def run(self):
        try:
            from datetime import datetime, timedelta
            from quill.knowledge.notes import load_all_notes

            notes = load_all_notes(self.config.notes_save_path)
            week_ago = datetime.now() - timedelta(days=7)
            recent = [
                n for n in notes
                if datetime.fromtimestamp(n.modified_time) >= week_ago
            ]

            if not recent:
                self.summary_ready.emit("本周没有新增笔记。")
                return

            # Build prompt from recent notes
            notes_text = ""
            for n in recent:
                notes_text += f"- {n.title}（{n.platform}）\n  摘要：{n.summary}\n  标签：{', '.join(n.tags)}\n\n"

            prompt = (
                "请根据以下本周新增的笔记，生成一份周报摘要。要求：\n"
                "1. 概述本周学习的核心主题（2-3 句）\n"
                "2. 列出 3-5 个关键知识点\n"
                "3. 推荐下一步学习方向\n\n"
                f"本周笔记（共 {len(recent)} 篇）：\n\n{notes_text}"
            )

            # Use LLM to generate summary
            from quill.extractor import KnowledgeExtractor
            from quill.models import ProviderConfig, ExtractionConfig

            provider_config = self._build_provider_config()
            extractor = KnowledgeExtractor(provider_config, ExtractionConfig())

            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

            # Use chat method for free-form summary
            result = loop.run_until_complete(
                extractor.provider.chat([
                    {"role": "system", "content": "你是一个知识管理助手，擅长总结学习内容。"},
                    {"role": "user", "content": prompt},
                ])
            )
            loop.close()

            self.summary_ready.emit(result)
        except Exception as e:
            self.summary_error.emit(str(e))

    def _build_provider_config(self):
        from quill.models import ProviderConfig
        active = None
        for p in self.config.providers:
            if p.id == self.config.active_provider_id and p.enabled:
                active = p
                break
        if not active:
            for p in self.config.providers:
                if p.enabled:
                    active = p
                    break
        if active:
            return ProviderConfig(
                name=active.name,
                api_key=active.api_key,
                base_url=active.base_url,
                model=active.model,
            )
        return ProviderConfig(
            name=self.config.llm_provider,
            api_key=self.config.deepseek_api_key,
            base_url=self.config.deepseek_base_url,
            model=self.config.deepseek_model,
        )


# ---------------------------------------------------------------------------
# Environment Fix Worker (async, non-blocking)
# ---------------------------------------------------------------------------

class EnvFixWorker(QThread):
    """Background worker that runs auto_fix without blocking the Qt event loop."""
    fix_finished = pyqtSignal(str)   # result JSON: list of updated items
    fix_error = pyqtSignal(str)      # error message

    def __init__(self, items_json: str, parent=None):
        super().__init__(parent)
        self.items_json = items_json

    def run(self):
        try:
            from quill.env_check import EnvCheckItem, auto_fix
            raw = json.loads(self.items_json)
            items = [EnvCheckItem(r["name"], r.get("status", "checking"), r.get("detail", "")) for r in raw]
            fixed = auto_fix(items)
            result = json.dumps([
                {"name": it.name, "status": it.status, "detail": it.detail}
                for it in fixed
            ], ensure_ascii=False)
            self.fix_finished.emit(result)
        except Exception as e:
            self.fix_error.emit(str(e))


# ---------------------------------------------------------------------------
# Backend Bridge (exposed to frontend via QWebChannel)
# ---------------------------------------------------------------------------

class BackendBridge(QObject):
    """
    Bridge object registered on QWebChannel.
    Frontend accesses methods via window.backend.
    """

    # --- Signals (async operation results pushed to frontend) ---
    extraction_progress = pyqtSignal(str, int)   # (status_text, percent)
    extraction_done = pyqtSignal(str)            # result JSON
    extraction_error = pyqtSignal(str)           # error message

    batch_progress = pyqtSignal(str, int, int)   # (url, current, total)
    batch_task_done = pyqtSignal(str, str, str)  # (url, status, result_json)
    batch_finished = pyqtSignal(str)             # summary JSON

    update_available = pyqtSignal(str, str)      # (latest_version, download_url)
    no_update = pyqtSignal()
    update_check_error = pyqtSignal(str)

    weekly_summary_ready = pyqtSignal(str)       # summary text
    weekly_summary_error = pyqtSignal(str)       # error message

    env_fix_finished = pyqtSignal(str)           # result JSON: list of fixed items
    env_fix_error = pyqtSignal(str)              # error message

    def __init__(self, config_manager, parent=None):
        super().__init__(parent)
        self.config_manager = config_manager
        self._window = None  # reference to MainWindow for window control
        self._workers: list[QThread] = []  # keep references to prevent GC

    def set_window(self, window) -> None:
        """Set the main window reference (for window control methods)."""
        self._window = window

    # ------------------------------------------------------------------
    # Window control (for custom titlebar in frontend)
    # ------------------------------------------------------------------

    @pyqtSlot()
    def minimize_window(self) -> None:
        if self._window:
            self._window.showMinimized()

    @pyqtSlot()
    def toggle_maximize(self) -> None:
        if self._window:
            if self._window.isMaximized():
                self._window.showNormal()
            else:
                self._window.showMaximized()

    @pyqtSlot(result=bool)
    def is_maximized(self) -> bool:
        if self._window:
            return self._window.isMaximized()
        return False

    @pyqtSlot()
    def close_window(self) -> None:
        """Close the application — unconditional force exit."""
        import os
        # NOTE: Avoid any sys.stdout write (print/flush) here — in
        # PyInstaller console=False mode the wrapped TextIOWrapper may
        # raise "write() argument must be str, not bytes".
        os._exit(0)

    @pyqtSlot(str)
    def set_theme(self, theme: str) -> None:
        """
        Propagate frontend theme choice to the Qt backend.

        Sets a property on QApplication so that context menus and other
        Qt-native UI elements can match the frontend's light/dark mode.
        """
        try:
            from PyQt6.QtWidgets import QApplication
            app = QApplication.instance()
            if app and theme in ("light", "dark"):
                app.setProperty("quill_theme", theme)
        except Exception:
            pass

    @pyqtSlot()
    def start_window_drag(self) -> None:
        """Start window drag.

        Strategy (order matters):
          1. **Native Win32 drag loop (preferred)**: Uses ReleaseCapture +
             PostMessage(WM_SYSCOMMAND, SC_MOVE | HTCAPTION) on the top-level
             HWND. This enters Windows' own modal message loop for dragging,
             which natively supports:
                - Aero Snap (drag to screen edges / corners)
                - Shake to minimize
                - Snap layout suggestions (Windows 11)
                - Virtual desktop gestures
             Since `WS_THICKFRAME` is now set on the window (see app.py),
             this should succeed reliably.

          2. **QTimer polling (fallback)**: If the native approach raises an
             exception (e.g. older PyQt6 builds, unusual HWND layouts), fall
             back to the original ~60fps QTimer + mouseButtons() poller.

        Why not a pure event filter? QWebEngineView's Chromium HWND captures
        mouse input before the Qt main window sees it, so the JS -> Python
        bridge call is the only reliable way to *detect* the drag start.
        """
        if not self._window:
            return

        # Cannot drag when maximized — double-click title bar to restore first
        if self._window.isMaximized():
            return

        # --- Strategy 1: Native Win32 modal drag loop ---
        native_ok = self._try_native_drag()
        if native_ok:
            return

        # --- Strategy 2: QTimer polling fallback ---
        self._start_polling_drag()

    def _try_native_drag(self) -> bool:
        """
        Try to start a native Win32 modal drag loop.

        Returns True on success, False if we should fall back to polling.
        Any exception inside is swallowed and triggers fallback.

        Details:
          ReleaseCapture() releases the mouse from whatever child HWND
          captured it (QWebEngine/Chromium), then WM_SYSCOMMAND with
          SC_MOVE + HTCAPTION tells DefWindowProc to start its own modal
          move/drag loop. That loop correctly handles:
            * WM_ENTERSIZEMOVE / WM_EXITSIZEMOVE
            * WM_MOVING tracking for Aero Snap hot zones
            * Screen-edge snapping (WM_WINDOWPOSCHANGING)
        """
        try:
            import ctypes
            from ctypes import wintypes

            WM_SYSCOMMAND = 0x0112
            SC_MOVE = 0xF010
            HTCAPTION = 2

            user32 = ctypes.windll.user32

            # Get current cursor position in screen coordinates
            from PyQt6.QtGui import QCursor
            cursor_pos = QCursor.pos()
            # Pack cursor pos into LPARAM: low word = x, high word = y
            lparam = (cursor_pos.y() << 16) | (cursor_pos.x() & 0xFFFF)

            # Release any existing mouse capture (usually from Chromium child HWND)
            try:
                user32.ReleaseCapture()
            except Exception:
                pass

            # Get the top-level HWND of our main window
            try:
                hwnd = int(self._window.winId())
            except Exception:
                return False
            if not hwnd:
                return False

            # Post (not Send) so the current onMouseDown handler can finish
            # cleanly before Windows enters the modal drag loop.
            # SC_MOVE | HTCAPTION = "start moving as if on caption bar"
            result = user32.PostMessageW(
                wintypes.HWND(hwnd),
                wintypes.UINT(WM_SYSCOMMAND),
                wintypes.WPARAM(SC_MOVE | HTCAPTION),
                wintypes.LPARAM(lparam),
            )
            # PostMessage returns non-zero on success
            return bool(result)
        except Exception as e:
            print(f"[DRAG] Native drag unavailable, falling back: {e}")
            return False

    def _start_polling_drag(self) -> None:
        """Legacy polling-based drag (fallback)."""
        from PyQt6.QtCore import QTimer
        from PyQt6.QtGui import QCursor

        try:
            window_pos = self._window.frameGeometry().topLeft()
        except Exception:
            window_pos = self._window.pos()

        cursor_pos = QCursor.pos()
        self._drag_offset = cursor_pos - window_pos
        self._drag_tick_count = 0
        self._drag_active = False

        if not hasattr(self, "_drag_timer") or self._drag_timer is None:
            self._drag_timer = QTimer(self._window)
            self._drag_timer.setInterval(16)
            self._drag_timer.timeout.connect(self._on_drag_tick)
        self._drag_timer.start()

    def _on_drag_tick(self) -> None:
        """Poll mouse button state and move window while left button is pressed."""
        from PyQt6.QtCore import Qt
        from PyQt6.QtGui import QCursor
        from PyQt6.QtWidgets import QApplication

        left_pressed = bool(QApplication.mouseButtons() & Qt.MouseButton.LeftButton)

        if not left_pressed:
            self._drag_stop()
            return

        cursor = QCursor.pos()
        try:
            delta = cursor - self._drag_offset
            # Threshold: only activate drag after 5px movement to avoid jitter
            if not self._drag_active and (abs(delta.x()) > 5 or abs(delta.y()) > 5):
                self._drag_active = True
            if self._drag_active:
                self._window.move(delta)
        except Exception:
            self._drag_stop()
            return

        self._drag_tick_count += 1
        if self._drag_tick_count > 312:  # 5s safety timeout
            self._drag_stop()

    def _drag_stop(self) -> None:
        """Stop the drag timer and reset state."""
        if hasattr(self, "_drag_timer") and self._drag_timer is not None:
            self._drag_timer.stop()
        self._drag_tick_count = 0
        self._drag_active = False

    def _cleanup_drag(self) -> None:
        """Legacy cleanup, delegates to _drag_stop."""
        self._drag_stop()


    # ------------------------------------------------------------------
    # Config
    # ------------------------------------------------------------------

    @pyqtSlot(result=str)
    def get_config(self) -> str:
        """Return current config as JSON (API keys masked)."""
        config = self.config_manager.load()
        data = config.model_dump()
        # Mask API keys for security
        for p in data.get("providers", []):
            if p.get("api_key"):
                p["api_key"] = "***"
        data["siliconflow_api_key"] = "***" if data.get("siliconflow_api_key") else ""
        data["bilibili_sessdata"] = "***" if data.get("bilibili_sessdata") else ""
        return json.dumps(data, ensure_ascii=False, default=str)

    @pyqtSlot(str, result=str)
    def save_config(self, config_json: str) -> str:
        """Save config from JSON. Returns success JSON."""
        try:
            from quill.config import QuillConfig
            data = json.loads(config_json)

            # Preserve existing secrets if masked value "***" is passed
            existing = self.config_manager.load().model_dump()
            for p in data.get("providers", []):
                if p.get("api_key") == "***":
                    for ep in existing.get("providers", []):
                        if ep.get("id") == p.get("id"):
                            p["api_key"] = ep.get("api_key", "")
                            break
            for secret_field in ("siliconflow_api_key", "bilibili_sessdata"):
                if data.get(secret_field) == "***":
                    data[secret_field] = existing.get(secret_field, "")

            config = QuillConfig(**data)
            self.config_manager.save(config)
            return json.dumps({"success": True})
        except Exception as e:
            return json.dumps({"success": False, "error": str(e)})

    @pyqtSlot(result=str)
    def get_providers(self) -> str:
        """Return provider list (API keys masked)."""
        config = self.config_manager.load()
        providers = []
        for p in config.providers:
            d = p.model_dump()
            if d.get("api_key"):
                d["api_key"] = "***"
            providers.append(d)
        return json.dumps({
            "providers": providers,
            "active_provider_id": config.active_provider_id,
        }, ensure_ascii=False)

    @pyqtSlot(str, result=str)
    def add_provider(self, provider_json: str) -> str:
        """Add a new provider. Returns updated provider list JSON."""
        try:
            from quill.config import ProviderInfo
            data = json.loads(provider_json)
            provider = ProviderInfo(**data)
            self.config_manager.add_provider(provider)
            return self.get_providers()
        except Exception as e:
            return json.dumps({"error": str(e)})

    @pyqtSlot(str, str, result=str)
    def update_provider(self, provider_id: str, updates_json: str) -> str:
        """Update a provider's fields. Returns updated provider list JSON."""
        try:
            updates = json.loads(updates_json)
            # Preserve secret if masked
            if updates.get("api_key") == "***":
                updates.pop("api_key")
            self.config_manager.update_provider(provider_id, **updates)
            return self.get_providers()
        except Exception as e:
            return json.dumps({"error": str(e)})

    @pyqtSlot(str, result=str)
    def remove_provider(self, provider_id: str) -> str:
        """Remove a provider. Returns updated provider list JSON."""
        try:
            self.config_manager.remove_provider(provider_id)
            return self.get_providers()
        except Exception as e:
            return json.dumps({"error": str(e)})

    @pyqtSlot(str)
    def set_active_provider(self, provider_id: str) -> None:
        """Set the active provider."""
        config = self.config_manager.load()
        config.active_provider_id = provider_id
        self.config_manager.save(config)

    # ------------------------------------------------------------------
    # URL utilities
    # ------------------------------------------------------------------

    @pyqtSlot(str, result=str)
    def detect_platform(self, url: str) -> str:
        from quill.utils import detect_platform as dp
        return dp(url)

    @pyqtSlot(str, result=str)
    def extract_url(self, text: str) -> str:
        """Extract first URL from text. Returns JSON {url, platform}."""
        from quill.utils import extract_url, detect_platform
        url = extract_url(text)
        return json.dumps({
            "url": url,
            "platform": detect_platform(url) if url else "",
        })

    # ------------------------------------------------------------------
    # Notes library
    # ------------------------------------------------------------------

    @pyqtSlot(result=str)
    def list_notes(self) -> str:
        """List all notes with metadata. Returns JSON array."""
        from quill.knowledge.notes import load_all_notes
        config = self.config_manager.load()
        notes = load_all_notes(config.notes_save_path)
        return json.dumps([n.to_dict() for n in notes], ensure_ascii=False, default=str)

    @pyqtSlot(str, result=str)
    def get_note_content(self, file_path: str) -> str:
        """Read full note content. Returns JSON {content}."""
        try:
            path = Path(file_path)
            if not path.exists():
                return json.dumps({"error": "文件不存在"})
            content = path.read_text(encoding="utf-8")
            return json.dumps({"content": content})
        except Exception as e:
            return json.dumps({"error": str(e)})

    @pyqtSlot(str, result=str)
    def search_notes(self, query: str) -> str:
        """Full-text search. Returns JSON array of matches."""
        from quill.knowledge.search import search_notes
        config = self.config_manager.load()
        results = search_notes(config.notes_save_path, query)
        return json.dumps(results, ensure_ascii=False, default=str)

    @pyqtSlot(str, result=str)
    def search_by_tag(self, tags_json: str) -> str:
        """Filter notes by tags. tags_json is a JSON array of tag strings."""
        from quill.knowledge.search import search_by_tag
        config = self.config_manager.load()
        tags = json.loads(tags_json)
        results = search_by_tag(config.notes_save_path, tags)
        return json.dumps(results, ensure_ascii=False, default=str)

    @pyqtSlot(result=str)
    def get_all_tags(self) -> str:
        """Return all tags with counts. JSON array of {tag, count}."""
        from quill.knowledge.tags import get_all_tags
        config = self.config_manager.load()
        tags = get_all_tags(config.notes_save_path)
        return json.dumps(tags, ensure_ascii=False)

    @pyqtSlot(str, result=str)
    def delete_note(self, file_path: str) -> str:
        """Delete a note file. Returns JSON {success}."""
        try:
            path = Path(file_path)
            if path.exists():
                path.unlink()
            return json.dumps({"success": True})
        except Exception as e:
            return json.dumps({"success": False, "error": str(e)})

    @pyqtSlot(str)
    def open_note(self, file_path: str) -> None:
        """Open a note in Obsidian (via URI) or system default."""
        config = self.config_manager.load()
        open_method = getattr(config, "open_method", "obsidian")

        if open_method in ("obsidian", "obsidian_uri"):
            if self._open_with_obsidian_uri(file_path, config):
                return

        # Fallback: system default
        try:
            if sys.platform == "win32":
                os.startfile(file_path)
            elif sys.platform == "darwin":
                subprocess.run(["open", file_path])
            else:
                subprocess.run(["xdg-open", file_path])
        except Exception:
            pass

    def _open_with_obsidian_uri(self, file_path: str, config) -> bool:
        """Try to open note via obsidian:// URI. Returns True on success."""
        try:
            resolved = Path(file_path).resolve()

            # Find vault info from Obsidian config
            obsidian_config_path = Path.home() / "AppData" / "Roaming" / "obsidian" / "obsidian.json"
            vault_name = None
            file_rel_path = None

            if obsidian_config_path.exists():
                with open(obsidian_config_path, "r", encoding="utf-8") as f:
                    obsidian_config = json.load(f)
                for vinfo in obsidian_config.get("vaults", {}).values():
                    vdir = Path(vinfo.get("path", "")).resolve()
                    try:
                        # Check if the file is inside this vault
                        file_rel_path = str(resolved.relative_to(vdir)).replace("\\", "/")
                        vault_name = vdir.name
                        break
                    except ValueError:
                        continue

            # Fallback: walk up from notes_save_path looking for .obsidian folder
            if not vault_name:
                vault_path = Path(config.notes_save_path)
                current = vault_path
                while current != current.parent:
                    if (current / ".obsidian").exists():
                        vault_name = current.name
                        try:
                            file_rel_path = str(resolved.relative_to(current)).replace("\\", "/")
                        except ValueError:
                            file_rel_path = resolved.name
                        break
                    current = current.parent
                if not vault_name:
                    vault_name = vault_path.name
                    file_rel_path = resolved.name

            if file_rel_path and file_rel_path.endswith(".md"):
                file_rel_path = file_rel_path[:-3]

            print(f"[OPEN] vault={vault_name}, file={file_rel_path}")

            uri = f"obsidian://open?vault={urllib.parse.quote(vault_name)}&file={urllib.parse.quote(file_rel_path)}"
            print(f"[OPEN] uri={uri}")

            if sys.platform == "win32":
                os.startfile(uri)
            elif sys.platform == "darwin":
                subprocess.run(["open", uri])
            else:
                subprocess.run(["xdg-open", uri])
            return True
        except Exception as e:
            print(f"[OPEN] Obsidian URI failed: {e}")
            return False

    # ------------------------------------------------------------------
    # Knowledge graph
    # ------------------------------------------------------------------

    @pyqtSlot(result=str)
    def get_graph_data(self) -> str:
        """Return knowledge graph data (nodes + edges)."""
        from quill.knowledge.graph import build_graph
        config = self.config_manager.load()
        data = build_graph(config.notes_save_path)
        return json.dumps(data, ensure_ascii=False, default=str)

    # ------------------------------------------------------------------
    # History
    # ------------------------------------------------------------------

    @pyqtSlot(result=str)
    def get_history(self) -> str:
        """Return extraction history as JSON array."""
        from quill.config import ConfigManager
        history_path = _portable_history_path()
        manager = HistoryManager(history_path)
        history = manager.load()
        history.reverse()  # newest first
        return json.dumps(history, ensure_ascii=False, default=str)

    @pyqtSlot(str, result=str)
    def delete_history(self, timestamp: str) -> str:
        """Delete a history entry by timestamp."""
        from quill.config import ConfigManager
        history_path = _portable_history_path()
        manager = HistoryManager(history_path)
        manager.delete(timestamp)
        return json.dumps({"success": True})

    @pyqtSlot(result=str)
    def clear_history(self) -> str:
        """Clear all history."""
        from quill.config import ConfigManager
        history_path = _portable_history_path()
        manager = HistoryManager(history_path)
        manager.clear()
        return json.dumps({"success": True})

    # ------------------------------------------------------------------
    # Stats
    # ------------------------------------------------------------------

    @pyqtSlot(result=str)
    def get_stats(self) -> str:
        """Return statistics: note count, this month count, tag count, etc."""
        from quill.knowledge.notes import load_all_notes
        from quill.knowledge.tags import get_tag_stats
        config = self.config_manager.load()

        notes = load_all_notes(config.notes_save_path)
        total_notes = len(notes)

        now = datetime.now()
        this_month = sum(
            1 for n in notes
            if datetime.fromtimestamp(n.modified_time).year == now.year
            and datetime.fromtimestamp(n.modified_time).month == now.month
        )

        tag_stats = get_tag_stats(config.notes_save_path)

        platform_dist: dict[str, int] = {}
        for n in notes:
            p = n.platform or "unknown"
            platform_dist[p] = platform_dist.get(p, 0) + 1

        return json.dumps({
            "total_notes": total_notes,
            "this_month": this_month,
            "total_tags": tag_stats["total_tags"],
            "platform_distribution": platform_dist,
            "most_used_tags": tag_stats["most_used"],
        }, ensure_ascii=False)

    # ------------------------------------------------------------------
    # Version
    # ------------------------------------------------------------------

    @pyqtSlot(result=str)
    def get_version(self) -> str:
        """Return app version string."""
        from quill import __version__
        return __version__

    @pyqtSlot(str)
    def open_url(self, url: str) -> None:
        """Open a URL in the system's default browser."""
        webbrowser.open(url)

    # ------------------------------------------------------------------
    # Async: single extraction
    # ------------------------------------------------------------------

    @pyqtSlot(str)
    def start_extraction(self, url: str) -> None:
        """Start async extraction. Results via extraction_* signals."""
        # Extract URL from share text
        url = self._extract_url_from_text(url)
        config = self.config_manager.load()
        worker = ExtractionWorker(url, config)
        worker.progress.connect(self.extraction_progress)
        worker.finished_signal.connect(self.extraction_done)
        worker.error.connect(self.extraction_error)
        # Keep reference and clean up on finish
        self._workers.append(worker)
        worker.finished_signal.connect(lambda _: self._cleanup_worker(worker))
        worker.error.connect(lambda _: self._cleanup_worker(worker))
        worker.start()

    # ------------------------------------------------------------------
    # Async: batch extraction
    # ------------------------------------------------------------------

    @pyqtSlot(str)
    def start_batch_extraction(self, urls_json: str) -> None:
        """Start async batch extraction. Results via batch_* signals."""
        urls = json.loads(urls_json)
        # De-duplicate
        seen = set()
        unique = []
        for u in urls:
            if u not in seen:
                seen.add(u)
                unique.append(u)

        config = self.config_manager.load()
        worker = BatchExtractionWorker(unique, config)
        worker.task_progress.connect(self.batch_progress)
        worker.task_done.connect(self.batch_task_done)
        worker.batch_finished.connect(self.batch_finished)
        self._workers.append(worker)
        worker.batch_finished.connect(lambda _: self._cleanup_worker(worker))
        worker.start()

    # ------------------------------------------------------------------
    # Async: update check
    # ------------------------------------------------------------------

    @pyqtSlot()
    def check_update(self) -> None:
        """Check GitHub for a newer release. Results via update_* signals."""
        from quill import __version__
        checker = UpdateChecker(__version__)
        checker.update_available.connect(self.update_available)
        checker.no_update.connect(self.no_update)
        checker.check_error.connect(self.update_check_error)
        self._workers.append(checker)
        checker.no_update.connect(lambda: self._cleanup_worker(checker))
        checker.update_available.connect(lambda *_: self._cleanup_worker(checker))
        checker.check_error.connect(lambda _: self._cleanup_worker(checker))
        checker.start()

    # ------------------------------------------------------------------
    # Duplicate detection
    # ------------------------------------------------------------------

    @pyqtSlot(str, result=str)
    def check_duplicate(self, url: str) -> str:
        """Check if a URL was already extracted. Returns JSON {duplicate, note}."""
        from quill.knowledge.notes import load_all_notes
        config = self.config_manager.load()
        notes = load_all_notes(config.notes_save_path)
        for n in notes:
            if n.source_url and n.source_url == url:
                return json.dumps({
                    "duplicate": True,
                    "note": n.to_dict(),
                    "reason": "相同链接",
                }, ensure_ascii=False, default=str)
        # Also check by title similarity would require content; skip for URL check
        return json.dumps({"duplicate": False}, ensure_ascii=False)

    @pyqtSlot(str, str, result=str)
    def check_title_similarity(self, title: str, content: str) -> str:
        """Check if existing notes have similar title. Returns JSON array."""
        from quill.knowledge.notes import load_all_notes
        config = self.config_manager.load()
        notes = load_all_notes(config.notes_save_path)
        title_lower = title.lower().strip()
        matches = []
        for n in notes:
            if not n.title:
                continue
            # Simple word overlap ratio
            n_title = n.title.lower()
            overlap = self._word_overlap(title_lower, n_title)
            if overlap >= 0.6:
                matches.append({
                    "note": n.to_dict(),
                    "similarity": round(overlap, 2),
                })
        matches.sort(key=lambda x: x["similarity"], reverse=True)
        return json.dumps(matches[:5], ensure_ascii=False, default=str)

    @staticmethod
    def _word_overlap(a: str, b: str) -> float:
        """Compute Jaccard similarity between two strings by words."""
        wa = set(a.split())
        wb = set(b.split())
        if not wa or not wb:
            return 0.0
        return len(wa & wb) / len(wa | wb)

    # ------------------------------------------------------------------
    # Source preview (fetch title/author without full extraction)
    # ------------------------------------------------------------------

    @pyqtSlot(str, result=str)
    def preview_url(self, url: str) -> str:
        """Quick preview of a URL: detect platform, fetch title/author.
        Returns JSON {url, platform, title, author}."""
        from quill.utils import detect_platform
        platform = detect_platform(url)

        try:
            if platform == "article":
                import requests
                from bs4 import BeautifulSoup
                resp = requests.get(url, timeout=8, headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"
                })
                resp.encoding = resp.apparent_encoding
                soup = BeautifulSoup(resp.text, "html.parser")
                title = ""
                og = soup.find("meta", property="og:title")
                if og:
                    title = og.get("content", "")
                if not title:
                    h1 = soup.find("h1")
                    if h1:
                        title = h1.get_text(strip=True)
                if not title:
                    t = soup.find("title")
                    if t:
                        title = t.get_text(strip=True)
                author = ""
                a = soup.find("meta", attrs={"name": "author"})
                if a:
                    author = a.get("content", "")
                return json.dumps({
                    "url": url, "platform": platform,
                    "title": title, "author": author,
                }, ensure_ascii=False)
            else:
                # Video platforms - just return platform info
                return json.dumps({
                    "url": url, "platform": platform,
                    "title": "", "author": "",
                }, ensure_ascii=False)
        except Exception as e:
            return json.dumps({
                "url": url, "platform": platform,
                "title": "", "author": "", "error": str(e),
            }, ensure_ascii=False)

    # ------------------------------------------------------------------
    # Export note to PDF / Word
    # ------------------------------------------------------------------

    @pyqtSlot(str, str, result=str)
    def export_note(self, file_path: str, format: str) -> str:
        """Export a note to PDF, Word, or plain Markdown.
        Args:
            file_path: Path to .md note
            format: 'pdf', 'word', or 'md'
        Returns JSON {success, output_path}."""
        try:
            path = Path(file_path)
            if not path.exists():
                return json.dumps({"success": False, "error": "文件不存在"})
            content = path.read_text(encoding="utf-8")

            # Export to same directory as the note, not a subfolder
            output_dir = path.parent
            output_dir.mkdir(parents=True, exist_ok=True)
            stem = path.stem

            fmt = format.lower()
            if fmt == "pdf":
                output_path = output_dir / f"{stem}.pdf"
                self._md_to_pdf(content, str(output_path))
            elif fmt == "word" or fmt == "docx":
                output_path = output_dir / f"{stem}.docx"
                self._md_to_word(content, str(output_path))
            elif fmt == "md" or fmt == "markdown":
                output_path = output_dir / f"{stem}_export.md"
                output_path.write_text(content, encoding="utf-8")
            elif fmt == "html":
                output_path = output_dir / f"{stem}.html"
                self._md_to_html(content, str(output_path))
            else:
                return json.dumps({"success": False, "error": f"不支持的格式: {format}"})

            print(f"[EXPORT] 导出成功: {output_path}")
            return json.dumps({
                "success": True,
                "output_path": str(output_path),
            }, ensure_ascii=False)
        except Exception as e:
            import traceback
            traceback.print_exc()
            return json.dumps({"success": False, "error": str(e)})

    @staticmethod
    def _md_to_pdf(content: str, output_path: str) -> None:
        """Convert markdown to PDF using fpdf2. Falls back gracefully if CJK font issues."""
        from fpdf import FPDF
        import re

        pdf = FPDF(format="A4")
        pdf.set_auto_page_break(auto=True, margin=15)
        pdf.add_page()

        # Find a working Chinese font - try TTC fonts first (more reliable for CJK)
        font_family = "Helvetica"
        font_candidates = [
            r"C:\Windows\Fonts\msyh.ttc",
            r"C:\Windows\Fonts\simsun.ttc",
            r"C:\Windows\Fonts\msyhbd.ttc",
            r"C:\Windows\Fonts\simhei.ttf",  # fallback
        ]

        font_loaded = False
        for font_path in font_candidates:
            if Path(font_path).exists():
                try:
                    pdf.add_font("zh", "", font_path, uni=True)
                    # Test if the font actually works
                    pdf.set_font("zh", size=11)
                    pdf.multi_cell(0, 8, "测试")
                    pdf.set_font("zh", size=11)
                    font_family = "zh"
                    font_loaded = True
                    print(f"[EXPORT] 字体可用: {font_path}")
                    break
                except Exception:
                    # Font doesn't work, try next
                    pdf = FPDF(format="A4")
                    pdf.set_auto_page_break(auto=True, margin=15)
                    pdf.add_page()
                    continue

        if not font_loaded:
            print("[EXPORT] 警告: 未找到可用中文字体，PDF 可能显示异常")

        for line in content.split("\n"):
            line = line.rstrip()
            if not line:
                pdf.ln(4)
                continue
            line = re.sub(r'`([^`]+)`', r'\1', line)
            try:
                if line.startswith("# "):
                    pdf.set_font(font_family, size=18)
                    pdf.multi_cell(0, 14, line[2:])
                    pdf.set_font(font_family, size=11)
                elif line.startswith("## "):
                    pdf.set_font(font_family, size=14)
                    pdf.multi_cell(0, 12, line[3:])
                    pdf.set_font(font_family, size=11)
                elif line.startswith("### "):
                    pdf.set_font(font_family, size=12)
                    pdf.multi_cell(0, 10, line[4:])
                    pdf.set_font(font_family, size=11)
                elif line.startswith("> "):
                    pdf.set_text_color(120, 120, 120)
                    pdf.multi_cell(0, 8, "  " + line[2:])
                    pdf.set_text_color(0, 0, 0)
                elif line.startswith("- ") or line.startswith("* "):
                    pdf.multi_cell(0, 8, "  - " + line[2:])
                elif line.startswith("---"):
                    pdf.ln(3)
                    pdf.line(10, pdf.get_y(), 200, pdf.get_y())
                    pdf.ln(4)
                else:
                    pdf.multi_cell(0, 8, line)
            except Exception:
                # Skip problematic lines instead of failing entirely
                pdf.ln(4)
                continue

        pdf.output(output_path)

    @staticmethod
    def _md_to_word(content: str, output_path: str) -> None:
        """Convert markdown to Word using python-docx."""
        from docx import Document
        from docx.shared import Pt, RGBColor

        doc = Document()
        for line in content.split("\n"):
            line = line.rstrip()
            if not line:
                doc.add_paragraph("")
                continue
            if line.startswith("# "):
                doc.add_heading(line[2:], level=1)
            elif line.startswith("## "):
                doc.add_heading(line[3:], level=2)
            elif line.startswith("### "):
                doc.add_heading(line[4:], level=3)
            elif line.startswith("> "):
                p = doc.add_paragraph(line[2:])
                p.style = "Intense Quote" if "Intense Quote" in [s.name for s in doc.styles] else p.style
            elif line.startswith("- ") or line.startswith("* "):
                doc.add_paragraph(line[2:], style="List Bullet")
            elif line[0].isdigit() and ". " in line[:4]:
                doc.add_paragraph(line.split(". ", 1)[1], style="List Number")
            else:
                doc.add_paragraph(line)

        doc.save(output_path)

    @staticmethod
    def _md_to_html(content: str, output_path: str) -> None:
        """Convert markdown to simple HTML."""
        import html
        import re

        lines = content.split("\n")
        html_parts = [
            "<!DOCTYPE html><html><head><meta charset='utf-8'>",
            "<style>",
            "body{font-family:-apple-system,'Segoe UI',sans-serif;max-width:800px;margin:40px auto;padding:0 20px;line-height:1.8;color:#333}",
            "h1{border-bottom:2px solid #333;padding-bottom:10px}",
            "h2{border-bottom:1px solid #ccc;padding-bottom:5px}",
            "blockquote{border-left:4px solid #ddd;margin:1em 0;padding:0.5em 20px;color:#666;background:#f9f9f9}",
            "code{background:#f0f0f0;padding:2px 5px;border-radius:3px;font-family:monospace}",
            "pre{background:#f0f0f0;padding:15px;border-radius:5px;overflow-x:auto}",
            "table{border-collapse:collapse;width:100%}td,th{border:1px solid #ddd;padding:8px}",
            "img{max-width:100%}",
            "</style></head><body>",
        ]

        in_code = False
        for line in lines:
            line = html.escape(line)
            if line.startswith("```"):
                if in_code:
                    html_parts.append("</pre>")
                    in_code = False
                else:
                    html_parts.append("<pre><code>")
                    in_code = True
                continue
            if in_code:
                html_parts.append(line + "\n")
                continue
            if line.startswith("# "):
                html_parts.append(f"<h1>{line[2:]}</h1>")
            elif line.startswith("## "):
                html_parts.append(f"<h2>{line[3:]}</h2>")
            elif line.startswith("### "):
                html_parts.append(f"<h3>{line[4:]}</h3>")
            elif line.startswith("> "):
                html_parts.append(f"<blockquote>{line[2:]}</blockquote>")
            elif line.startswith("- ") or line.startswith("* "):
                html_parts.append(f"<li>{line[2:]}</li>")
            elif line.startswith("---"):
                html_parts.append("<hr>")
            elif line.strip() == "":
                html_parts.append("<br>")
            else:
                html_parts.append(f"<p>{line}</p>")

        html_parts.append("</body></html>")
        Path(output_path).write_text("".join(html_parts), encoding="utf-8")

    # ------------------------------------------------------------------
    # Backlinks (which notes reference a given note)
    # ------------------------------------------------------------------

    @pyqtSlot(str, result=str)
    def get_backlinks(self, file_path: str) -> str:
        """Find notes that link to the given note.
        Returns JSON array of {file_path, title, snippet}."""
        from quill.knowledge.notes import load_all_notes
        config = self.config_manager.load()
        notes = load_all_notes(config.notes_save_path, include_content=True)

        target_name = Path(file_path).stem
        target_patterns = [
            f"[[{target_name}]]",
            f"[[{target_name}|",
        ]

        backlinks = []
        for n in notes:
            if n.file_path == file_path:
                continue
            if not n.content:
                continue
            content_lower = n.content.lower()
            found = False
            snippet = ""
            for pattern in target_patterns:
                idx = content_lower.find(pattern.lower())
                if idx >= 0:
                    found = True
                    start = max(0, idx - 30)
                    end = min(len(n.content), idx + len(pattern) + 30)
                    snippet = n.content[start:end]
                    break
            if found:
                backlinks.append({
                    "file_path": n.file_path,
                    "title": n.title,
                    "snippet": snippet,
                })
        return json.dumps(backlinks, ensure_ascii=False, default=str)

    # ------------------------------------------------------------------
    # Weekly summary (AI-generated)
    # ------------------------------------------------------------------

    @pyqtSlot(result=str)
    def generate_weekly_summary(self) -> None:
        """Generate AI summary of notes added this week.
        Results via weekly_summary_ready signal."""
        worker = WeeklySummaryWorker(self.config_manager.load())
        worker.summary_ready.connect(self.weekly_summary_ready)
        worker.summary_error.connect(self.weekly_summary_error)
        self._workers.append(worker)
        worker.summary_ready.connect(lambda _: self._cleanup_worker(worker))
        worker.summary_error.connect(lambda _: self._cleanup_worker(worker))
        worker.start()

    # ------------------------------------------------------------------
    # Environment check
    # ------------------------------------------------------------------

    @pyqtSlot(result=str)
    def check_environment(self) -> str:
        """Run all environment checks. Returns JSON array of check items."""
        try:
            from quill.env_check import check_environment as _check
            items = _check()
            return json.dumps([
                {"name": it.name, "status": it.status, "detail": it.detail}
                for it in items
            ], ensure_ascii=False)
        except Exception as e:
            return json.dumps([{"name": "检测失败", "status": "error", "detail": str(e)}], ensure_ascii=False)

    @pyqtSlot(str, result=str)
    def auto_fix_environment(self, items_json: str) -> str:
        """Start async auto-fix. Returns immediately with "started" status.

        The actual fix runs in a background QThread (EnvFixWorker).
        When done, the env_fix_finished signal is emitted with the result JSON.
        The frontend should listen to that signal instead of relying on
        the return value of this method.
        """
        try:
            worker = EnvFixWorker(items_json, parent=self)
            worker.fix_finished.connect(self._on_env_fix_finished)
            worker.fix_error.connect(self._on_env_fix_error)
            self._workers.append(worker)
            worker.start()
            return json.dumps({"status": "started"}, ensure_ascii=False)
        except Exception as e:
            return json.dumps([{"name": "修复失败", "status": "error", "detail": str(e)}], ensure_ascii=False)

    def _on_env_fix_finished(self, result_json: str) -> None:
        """Called when EnvFixWorker completes. Re-checks environment for fresh results."""
        try:
            # Re-run check_environment() to get fresh, authoritative results
            # (the fix may have installed packages that are now detectable)
            from quill.env_check import check_environment as _check
            items = _check()
            fresh = json.dumps([
                {"name": it.name, "status": it.status, "detail": it.detail}
                for it in items
            ], ensure_ascii=False)
            self.env_fix_finished.emit(fresh)
        except Exception:
            # Fallback: emit the worker's result directly
            self.env_fix_finished.emit(result_json)

    def _on_env_fix_error(self, error_msg: str) -> None:
        """Called when EnvFixWorker fails."""
        self.env_fix_error.emit(error_msg)

    # ------------------------------------------------------------------
    # Clipboard URL extraction
    # ------------------------------------------------------------------

    @pyqtSlot(result=str)
    def get_clipboard_url(self) -> str:
        """Get URL from clipboard. Returns JSON {url, platform}."""
        try:
            import pyperclip
            text = pyperclip.paste()
            from quill.utils import extract_url, detect_platform
            url = extract_url(text)
            return json.dumps({
                "url": url or "",
                "platform": detect_platform(url) if url else "",
            }, ensure_ascii=False)
        except Exception as e:
            return json.dumps({"url": "", "platform": "", "error": str(e)})

    # ------------------------------------------------------------------
    # Load URLs from file
    # ------------------------------------------------------------------

    @pyqtSlot(str, result=str)
    def load_urls_from_file(self, file_path: str) -> str:
        """Load URLs from a text file. Returns JSON array of URLs."""
        try:
            from quill.batch import BatchProcessor
            urls = BatchProcessor.load_urls_from_file(file_path)
            return json.dumps(urls, ensure_ascii=False)
        except Exception as e:
            return json.dumps([], ensure_ascii=False)

    # ------------------------------------------------------------------
    # Notes grouped by platform/tag (for reordering)
    # ------------------------------------------------------------------

    @pyqtSlot(str, result=str)
    def list_notes_grouped(self, group_by: str) -> str:
        """List notes grouped by 'platform' or 'tag'.
        Returns JSON {groups: [{key, notes: [...]}]}."""
        from quill.knowledge.notes import load_all_notes
        config = self.config_manager.load()
        notes = load_all_notes(config.notes_save_path)

        groups: dict[str, list] = {}
        if group_by == "platform":
            for n in notes:
                key = n.platform or "unknown"
                groups.setdefault(key, []).append(n.to_dict())
        elif group_by == "tag":
            for n in notes:
                if not n.tags:
                    groups.setdefault("无标签", []).append(n.to_dict())
                for t in n.tags:
                    groups.setdefault(t, []).append(n.to_dict())
        else:  # by month
            from datetime import datetime
            for n in notes:
                try:
                    dt = datetime.fromtimestamp(n.modified_time)
                    key = f"{dt.year}-{dt.month:02d}"
                except Exception:
                    key = "未知"
                groups.setdefault(key, []).append(n.to_dict())

        result = [{"key": k, "notes": v} for k, v in groups.items()]
        return json.dumps({"groups": result}, ensure_ascii=False, default=str)

    # ------------------------------------------------------------------
    # 
    def _extract_url_from_text(self, text: str) -> str:
        """Extract a URL from share text. If text is already a URL, returns it unchanged.
        Handles formats like:
        - "https://v.douyin.com/xxx/"
        - "分享文本 https://v.douyin.com/xxx/ 复制此链接"
        - "打开Dou音搜索，直接观看视频！https://v.douyin.com/xxx/"
        """
        import re
        if not text:
            return text
        # If already a clean URL, return as-is
        text = text.strip()
        if re.match(r'^https?://', text):
            return text
        # Find first URL in the text
        url_pattern = r'https?://[^\s<>"{}|\\^`\[\]]+'
        match = re.search(url_pattern, text)
        if match:
            url = match.group(0)
            # Clean trailing punctuation
            url = url.rstrip('.,;:!?)')
            # Remove common share text suffixes
            for sep in ['复制此链接', '打开Dou音', '打开抖音', '打开Bilibili', '打开哔哩哔哩']:
                if sep in url:
                    url = url.split(sep)[0].rstrip()
            return url
        return text

    # ------------------------------------------------------------------
    # Cancel extraction
    # ------------------------------------------------------------------

    @pyqtSlot()
    def cancel_extraction(self) -> None:
        """Cancel the currently running extraction (single or batch)."""
        for w in list(self._workers):
            if hasattr(w, "cancel"):
                try:
                    w.cancel()
                except Exception:
                    pass

    # ------------------------------------------------------------------
    # Recycle bin (soft delete)
    # ------------------------------------------------------------------

    @pyqtSlot(str, result=str)
    def delete_note(self, file_path: str) -> str:
        """Move a note to the recycle bin (.trash/ subfolder)."""
        try:
            path = Path(file_path)
            if not path.exists():
                return json.dumps({"success": False, "error": "文件不存在"})
            trash_dir = path.parent / ".trash"
            trash_dir.mkdir(parents=True, exist_ok=True)
            dest = trash_dir / path.name
            # Avoid collision
            if dest.exists():
                from datetime import datetime
                stem, suf = dest.stem, dest.suffix
                ts = datetime.now().strftime("%H%M%S")
                dest = trash_dir / f"{stem}.{ts}{suf}"
            path.rename(dest)
            return json.dumps({"success": True, "trash_path": str(dest)}, ensure_ascii=False)
        except Exception as e:
            return json.dumps({"success": False, "error": str(e)})

    @pyqtSlot(result=str)
    def list_trash(self) -> str:
        """List notes in the recycle bin. JSON array of NoteMeta-like dicts."""
        from quill.knowledge.notes import parse_note, load_all_notes
        config = self.config_manager.load()
        base = Path(config.notes_save_path)
        trash_dir = base / ".trash"
        if not trash_dir.exists():
            return json.dumps([], ensure_ascii=False, default=str)
        items = []
        for md in sorted(trash_dir.glob("*.md"), key=lambda p: p.stat().st_mtime, reverse=True):
            try:
                content = md.read_text(encoding="utf-8")
                stat = md.stat()
                meta = parse_note(content, str(md), stat.st_mtime)
                d = meta.to_dict()
                d["trash_path"] = str(md)
                d["original_path"] = str(base / md.name)
                d["deleted_at"] = stat.st_mtime
                items.append(d)
            except Exception:
                continue
        return json.dumps(items, ensure_ascii=False, default=str)

    @pyqtSlot(str, result=str)
    def restore_note(self, trash_path: str) -> str:
        """Restore a note from the recycle bin back to the notes directory."""
        try:
            src = Path(trash_path)
            if not src.exists():
                return json.dumps({"success": False, "error": "回收站文件不存在"})
            dest = src.parent.parent / src.name
            if dest.exists():
                from datetime import datetime
                stem, suf = dest.stem, dest.suffix
                ts = datetime.now().strftime("%H%M%S")
                dest = src.parent.parent / f"{stem}.{ts}{suf}"
            src.rename(dest)
            return json.dumps({"success": True, "file_path": str(dest)}, ensure_ascii=False)
        except Exception as e:
            return json.dumps({"success": False, "error": str(e)})

    @pyqtSlot(str, result=str)
    def permanent_delete(self, trash_path: str) -> str:
        """Permanently delete a note from the recycle bin (irreversible)."""
        try:
            path = Path(trash_path)
            if path.exists():
                path.unlink()
            return json.dumps({"success": True})
        except Exception as e:
            return json.dumps({"success": False, "error": str(e)})

    @pyqtSlot(result=str)
    def empty_trash(self) -> str:
        """Permanently delete all notes in the recycle bin."""
        try:
            config = self.config_manager.load()
            trash_dir = Path(config.notes_save_path) / ".trash"
            if trash_dir.exists():
                for md in trash_dir.glob("*.md"):
                    try: md.unlink()
                    except Exception: pass
            return json.dumps({"success": True})
        except Exception as e:
            return json.dumps({"success": False, "error": str(e)})

    # ------------------------------------------------------------------
    # Note version comparison
    # ------------------------------------------------------------------

    @pyqtSlot(str, str, result=str)
    def compare_notes(self, old_path: str, new_path: str) -> str:
        """Compare two markdown files and return an HTML diff.
        Returns JSON {diff_html, added_lines, removed_lines}."""
        try:
            import difflib
            if not Path(old_path).exists() or not Path(new_path).exists():
                return json.dumps({"success": False, "error": "文件不存在"})

            old_lines = Path(old_path).read_text(encoding="utf-8").splitlines()
            new_lines = Path(new_path).read_text(encoding="utf-8").splitlines()

            diff_html = difflib.HtmlDiff(tabsize=2, wrapcolumn=80).make_table(
                old_lines, new_lines,
                fromdesc="旧版本", todesc="新版本",
                context=True, numlines=2
            )

            # Also count + / - lines for stats
            added = sum(1 for line in new_lines if line not in set(old_lines))
            removed = sum(1 for line in old_lines if line not in set(new_lines))

            return json.dumps({
                "success": True,
                "diff_html": diff_html,
                "added_lines": added,
                "removed_lines": removed,
            }, ensure_ascii=False)
        except Exception as e:
            return json.dumps({"success": False, "error": str(e)})
    # ------------------------------------------------------------------
    # File management: save-as, rename, copy, properties, compress, convert
    # ------------------------------------------------------------------

    @pyqtSlot(str, str, result=str)
    def save_as_file(self, file_path: str, format: str) -> str:
        """Save a note to a custom location via file dialog.
        Returns JSON {success, output_path} or {success:false, error}."""
        try:
            from PyQt6.QtWidgets import QFileDialog

            path = Path(file_path)
            if not path.exists():
                return json.dumps({"success": False, "error": "文件不存在"})

            config = self.config_manager.load()
            ext_map = {"pdf": "PDF 文件 (*.pdf)", "word": "Word 文档 (*.docx)",
                       "md": "Markdown (*.md)", "html": "HTML 文件 (*.html)",
                       "txt": "文本文件 (*.txt)"}
            ext = format.lower()
            filter_str = ext_map.get(ext, f"{format} 文件 (*.{ext})")

            # Default name: same stem, new extension
            default_name = f"{path.stem}.{ext}"
            default_dir = getattr(config, "last_save_dir", str(path.parent))

            file_path_str, _ = QFileDialog.getSaveFileName(
                None, "另存为",
                str(Path(default_dir) / default_name),
                filter_str
            )
            if not file_path_str:
                return json.dumps({"success": False, "error": "用户取消"})

            # Remember last dir
            config.last_save_dir = str(Path(file_path_str).parent)
            self.config_manager.save(config)

            # Handle overwrite confirmation
            out_path = Path(file_path_str)
            if out_path.exists():
                from PyQt6.QtWidgets import QMessageBox
                ret = QMessageBox.question(
                    None, "确认覆盖",
                    f"文件 '{out_path.name}' 已存在，是否覆盖？",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
                )
                if ret != QMessageBox.StandardButton.Yes:
                    return json.dumps({"success": False, "error": "用户拒绝覆盖"})

            # Read source content
            content = path.read_text(encoding="utf-8")

            # Convert based on format
            fmt = ext
            if fmt == "pdf":
                self._md_to_pdf(content, str(out_path))
            elif fmt == "word" or fmt == "docx":
                self._md_to_word(content, str(out_path))
            elif fmt == "html":
                self._md_to_html(content, str(out_path))
            elif fmt == "txt":
                # Strip markdown
                import re
                txt = re.sub(r'[#*>`_\-]', '', content)
                out_path.write_text(txt, encoding="utf-8")
            elif fmt == "md" or fmt == "markdown":
                out_path.write_text(content, encoding="utf-8")
            else:
                return json.dumps({"success": False, "error": f"不支持的格式: {format}"})

            print(f"[SAVE_AS] {fmt} -> {out_path}")
            return json.dumps({"success": True, "output_path": str(out_path)}, ensure_ascii=False)
        except Exception as e:
            import traceback
            traceback.print_exc()
            return json.dumps({"success": False, "error": str(e)})

    @pyqtSlot(str, str, result=str)
    def rename_note(self, file_path: str, new_name: str) -> str:
        """Rename a note file. new_name should include extension."""
        try:
            path = Path(file_path)
            if not path.exists():
                return json.dumps({"success": False, "error": "文件不存在"})
            if not new_name.endswith(".md"):
                new_name += ".md"
            dest = path.parent / new_name
            if dest.exists():
                return json.dumps({"success": False, "error": "目标文件已存在"})
            path.rename(dest)
            return json.dumps({"success": True, "file_path": str(dest)}, ensure_ascii=False)
        except Exception as e:
            return json.dumps({"success": False, "error": str(e)})

    @pyqtSlot(str, result=str)
    def copy_to_clipboard(self, file_path: str) -> str:
        """Copy note content to clipboard."""
        try:
            from PyQt6.QtWidgets import QApplication
            path = Path(file_path)
            if not path.exists():
                return json.dumps({"success": False, "error": "文件不存在"})
            content = path.read_text(encoding="utf-8")
            cb = QApplication.clipboard()
            cb.setText(content)
            return json.dumps({"success": True, "char_count": len(content)})
        except Exception as e:
            return json.dumps({"success": False, "error": str(e)})

    @pyqtSlot(str, result=str)
    def get_file_properties(self, file_path: str) -> str:
        """Return file properties: size, created, modified, etc."""
        try:
            path = Path(file_path)
            if not path.exists():
                return json.dumps({"success": False, "error": "文件不存在"})
            stat = path.stat()
            from datetime import datetime
            props = {
                "name": path.name,
                "path": str(path),
                "size_bytes": stat.st_size,
                "size_display": self._format_size(stat.st_size),
                "created": datetime.fromtimestamp(stat.st_ctime).strftime("%Y-%m-%d %H:%M:%S"),
                "modified": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
                "extension": path.suffix,
                "is_dir": path.is_dir(),
            }
            return json.dumps({"success": True, "properties": props}, ensure_ascii=False)
        except Exception as e:
            return json.dumps({"success": False, "error": str(e)})

    @pyqtSlot(str, result=str)
    def show_in_folder(self, file_path: str) -> str:
        """Open file location in file explorer."""
        try:
            path = Path(file_path)
            if not path.exists():
                return json.dumps({"success": False, "error": "文件不存在"})
            if sys.platform == "win32":
                subprocess.run(["explorer", "/select,", str(path)], check=False)
            elif sys.platform == "darwin":
                subprocess.run(["open", "-R", str(path)], check=False)
            else:
                subprocess.run(["xdg-open", str(path.parent)], check=False)
            return json.dumps({"success": True})
        except Exception as e:
            return json.dumps({"success": False, "error": str(e)})

    @pyqtSlot(str, str, result=str)
    def convert_format(self, file_path: str, target_format: str) -> str:
        """Convert a note to another format (txt, html, pdf, word)."""
        try:
            path = Path(file_path)
            if not path.exists():
                return json.dumps({"success": False, "error": "文件不存在"})
            content = path.read_text(encoding="utf-8")
            ext = target_format.lower()
            out_path = path.with_suffix(f".{ext}")

            if ext == "pdf":
                self._md_to_pdf(content, str(out_path))
            elif ext == "word" or ext == "docx":
                self._md_to_word(content, str(out_path))
            elif ext == "html":
                self._md_to_html(content, str(out_path))
            elif ext == "txt":
                import re
                txt = re.sub(r'[#*>`_\-]', '', content)
                out_path.write_text(txt, encoding="utf-8")
            elif ext == "md" or ext == "markdown":
                out_path.write_text(content, encoding="utf-8")
            else:
                return json.dumps({"success": False, "error": f"不支持的格式: {target_format}"})

            print(f"[CONVERT] {path.name} -> {ext}: {out_path}")
            return json.dumps({"success": True, "output_path": str(out_path)}, ensure_ascii=False)
        except Exception as e:
            import traceback
            traceback.print_exc()
            return json.dumps({"success": False, "error": str(e)})

    @pyqtSlot(str, result=str)
    def compress_pdf(self, file_path: str) -> str:
        """Compress a PDF file (simple optimization)."""
        try:
            path = Path(file_path)
            if not path.exists():
                return json.dumps({"success": False, "error": "文件不存在"})
            if path.suffix.lower() != ".pdf":
                return json.dumps({"success": False, "error": "仅支持 PDF 文件"})

            # Try PyPDF for compression
            try:
                from pypdf import PdfReader, PdfWriter
                reader = PdfReader(str(path))
                writer = PdfWriter()
                for page in reader.pages:
                    writer.add_page(page)
                # Compress by removing unused objects
                for page in writer.pages:
                    try:
                        page.compress_content_streams()
                    except Exception:
                        pass
                out_path = path.parent / f"{path.stem}_compressed.pdf"
                with open(out_path, "wb") as f:
                    writer.write(f)
                original_size = path.stat().st_size
                new_size = out_path.stat().st_size
                return json.dumps({
                    "success": True,
                    "output_path": str(out_path),
                    "original_size": original_size,
                    "compressed_size": new_size,
                }, ensure_ascii=False)
            except ImportError:
                return json.dumps({"success": False, "error": "需要安装 pypdf 库"})
        except Exception as e:
            return json.dumps({"success": False, "error": str(e)})

    @staticmethod
    def _format_size(size_bytes: int) -> str:
        if size_bytes < 1024:
            return f"{size_bytes} B"
        elif size_bytes < 1024 * 1024:
            return f"{size_bytes / 1024:.1f} KB"
        elif size_bytes < 1024 * 1024 * 1024:
            return f"{size_bytes / (1024 * 1024):.1f} MB"
        else:
            return f"{size_bytes / (1024 * 1024 * 1024):.1f} GB"

    # ------------------------------------------------------------------
    # Worker cleanup
    # ------------------------------------------------------------------

    def _cleanup_worker(self, worker: QThread) -> None:
        """Remove finished worker from reference list."""
        try:
            worker.quit()
            worker.wait(2000)
        except Exception:
            pass
        if worker in self._workers:
            self._workers.remove(worker)
