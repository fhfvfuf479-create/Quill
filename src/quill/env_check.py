"""
Environment integrity check (v0.3 portable edition).

v0.3 全内置后一切所需组件随包分发（Python 运行时、PyQt6、QtWebEngine、
ffmpeg、yt-dlp、faster-whisper small int8 模型），因此检测改为"纯本地完
整性自检"：
  - 检查内置组件存在且可执行（不联网、不检测系统 Python、不 pip install）
  - 异常时给出明确提示（启动后异步弹出，不再阻塞启动）
  - auto_fix 仅保留 ffmpeg/yt-dlp 独立 exe 下载作为开发者模式兜底
    （便携版正常不会触发），不再尝试任何 pip install。
"""

import os
import sys
import shutil
import subprocess
import importlib
from pathlib import Path


class EnvCheckItem:
    """A single environment check item."""
    def __init__(self, name: str, status: str = "checking", detail: str = ""):
        self.name = name
        self.status = status  # "checking", "ok", "warning", "error"
        self.detail = detail


def _is_frozen() -> bool:
    """Check if running as PyInstaller frozen executable."""
    return getattr(sys, "frozen", False)


# ---------------------------------------------------------------------------
# check_environment()
# ---------------------------------------------------------------------------

def check_environment() -> list[EnvCheckItem]:
    """Run all environment checks. Returns list of results."""
    items: list[EnvCheckItem] = []
    frozen = _is_frozen()

    # === Group 1: 随包内置 → 存在即 OK ===

    # 1. Python 运行时
    version = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    if frozen:
        items.append(EnvCheckItem("Python 运行时", "ok", f"{version} (内置)"))
    elif sys.version_info >= (3, 10):
        items.append(EnvCheckItem("Python", "ok", version))
    else:
        items.append(EnvCheckItem("Python", "error", f"{version} (需要 3.10+)"))

    # 2. PyQt6
    if frozen:
        items.append(EnvCheckItem("PyQt6", "ok", "内置"))
    else:
        try:
            importlib.import_module("PyQt6")
            items.append(EnvCheckItem("PyQt6", "ok"))
        except ImportError:
            items.append(EnvCheckItem("PyQt6", "error", "未安装"))

    # 3. PyQt6 WebEngine
    if frozen:
        items.append(EnvCheckItem("PyQt6 WebEngine", "ok", "内置"))
    else:
        try:
            importlib.import_module("PyQt6.QtWebEngineWidgets")
            items.append(EnvCheckItem("PyQt6 WebEngine", "ok"))
        except ImportError:
            items.append(EnvCheckItem("PyQt6 WebEngine", "error", "未安装"))

    # 4. httpx
    if frozen:
        items.append(EnvCheckItem("httpx", "ok", "内置"))
    else:
        try:
            importlib.import_module("httpx")
            items.append(EnvCheckItem("httpx", "ok"))
        except ImportError:
            items.append(EnvCheckItem("httpx", "error", "未安装"))

    # 8. 前端页面（始终随包）
    if "--dev" not in sys.argv:
        if frozen:
            bundle_dir = Path(sys._MEIPASS)
        else:
            bundle_dir = Path(__file__).parent.parent.parent
        frontend_path = bundle_dir / "frontend" / "dist" / "index.html"
        if frontend_path.exists():
            items.append(EnvCheckItem("前端页面", "ok", "内置" if frozen else "已构建"))
        else:
            items.append(EnvCheckItem("前端页面", "warning", "未构建"))

    # === Group 2: 本地完整性自检（存在性 + 可执行性） ===

    # 5. FFmpeg（内置 exe 或系统 PATH；仅验证存在且可执行）
    ffmpeg_exe = ""
    try:
        from quill.ffmpeg_setup import get_ffmpeg_exe
        ffmpeg_exe = get_ffmpeg_exe() or ""
    except Exception:
        pass
    if not ffmpeg_exe:
        ffmpeg_exe = shutil.which("ffmpeg") or ""

    if ffmpeg_exe and os.path.isfile(ffmpeg_exe):
        ok = _ffmpeg_wav_ok(ffmpeg_exe)
        if ok:
            items.append(EnvCheckItem("FFmpeg", "ok", "内置" if _is_bundled_ffmpeg(ffmpeg_exe) else Path(ffmpeg_exe).name))
        else:
            items.append(EnvCheckItem("FFmpeg", "warning", f"无法执行或无音频支持: {ffmpeg_exe}"))
    else:
        items.append(EnvCheckItem("FFmpeg", "warning", "未找到（音频转码功能受限；开发模式可用「修复」自动下载）"))

    # 6. yt-dlp（内置 exe 或系统 PATH；仅验证存在）
    ytdlp_ok = False
    ytdlp_detail = ""
    try:
        from quill.ffmpeg_setup import get_ytdlp_exe
        ytdlp_exe = get_ytdlp_exe()
        if ytdlp_exe:
            ytdlp_ok = True
            ytdlp_detail = "内置" if "_MEIPASS" in ytdlp_exe or "_internal" in ytdlp_exe else "本地缓存"
    except Exception:
        pass
    if not ytdlp_ok:
        ytdlp_exe = shutil.which("yt-dlp")
        if ytdlp_exe:
            ytdlp_ok = True
            ytdlp_detail = "命令行"
    if not ytdlp_ok and not frozen:
        # 源码模式：venv Scripts 里的 yt-dlp.exe
        scripts_dir = os.path.join(os.path.dirname(sys.executable), "Scripts")
        if os.path.isfile(os.path.join(scripts_dir, "yt-dlp.exe")):
            ytdlp_ok = True
            ytdlp_detail = "本地缓存"
    if ytdlp_ok:
        items.append(EnvCheckItem("yt-dlp", "ok", ytdlp_detail))
    else:
        items.append(EnvCheckItem("yt-dlp", "warning", "未找到（视频下载功能受限；开发模式可用「修复」自动下载）"))

    # 7. faster-whisper（默认本地语音后端，small int8 模型随包内置）
    fw = None
    fw_bundled_model = None
    try:
        from quill.providers.speech import FasterWhisperProvider
        fw = FasterWhisperProvider()
        fw_bundled_model = fw.get_bundled_model_path()
    except Exception:
        pass

    fw_lib_ok = False
    if fw is not None:
        fw_lib_ok = fw.is_available()

    if fw_lib_ok and fw_bundled_model:
        items.append(EnvCheckItem("Whisper (语音识别)", "ok", "内置 small int8"))
    elif fw_lib_ok:
        items.append(EnvCheckItem(
            "Whisper (语音识别)",
            "warning",
            "内置模型缺失：tools/models/faster-whisper-small-int8（语音识别不可用，请从发布包恢复该目录）",
        ))
    else:
        if frozen:
            items.append(EnvCheckItem("Whisper (语音识别)", "warning", "faster-whisper 组件缺失（语音识别不可用）"))
        else:
            items.append(EnvCheckItem("Whisper (语音识别)", "warning", "未安装 faster-whisper（pip install faster-whisper）"))

    return items


def _ffmpeg_wav_ok(ffmpeg_exe: str) -> bool:
    """验证 ffmpeg 可执行且支持音频格式。"""
    try:
        kwargs = {
            "capture_output": True,
            "text": True,
            "errors": "replace",
            "timeout": 10,
            "cwd": os.path.dirname(ffmpeg_exe),
        }
        if sys.platform == "win32":
            kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
        result = subprocess.run([ffmpeg_exe, "-formats"], **kwargs)
        output = (result.stdout or "") + (result.stderr or "")
        return "wav" in output.lower() or "s16le" in output.lower()
    except Exception:
        return False


def _is_bundled_ffmpeg(ffmpeg_exe: str) -> bool:
    """判断 ffmpeg 是否在发布包内（_MEIPASS/_internal 或项目 tools 目录）。"""
    try:
        from quill.ffmpeg_setup import _get_bundle_dir
        bundle_dir = _get_bundle_dir()
        resolved = Path(ffmpeg_exe).resolve()
        if resolved.is_relative_to((bundle_dir / "tools" / "ffmpeg").resolve()):
            return True
    except Exception:
        pass
    return "_internal" in ffmpeg_exe or "tools" in ffmpeg_exe


# ---------------------------------------------------------------------------
# auto_fix() — 开发者模式兜底（便携版正常不会触发）
# ---------------------------------------------------------------------------

def auto_fix(items: list[EnvCheckItem]) -> list[EnvCheckItem]:
    """Attempt to auto-fix missing optional tools.

    v0.3 规则：
      - 不检测系统 Python、不执行任何 pip install（全内置后无此需求）
      - 仅保留 ffmpeg / yt-dlp 独立 exe 下载（开发者模式兜底）
      - faster-whisper 模型缺失不修复（体积大，必须从发布包恢复）

    GUARANTEE: Always returns a list with the same length as input
    (never None / empty / truncated) — so the UI never goes blank.
    """
    if not isinstance(items, list):
        return [EnvCheckItem("环境", "warning", "检测数据异常，跳过修复")]
    if len(items) == 0:
        return [EnvCheckItem("环境", "ok", "暂无检测项")]

    original_names = [it.name for it in items]

    try:
        for item in items:
            # --- FFmpeg: 下载独立 exe ---
            if item.name == "FFmpeg" and item.status == "warning":
                try:
                    from quill.ffmpeg_setup import download_ffmpeg
                    exe = download_ffmpeg()
                    if exe:
                        item.status = "ok"
                        item.detail = "已自动下载"
                    else:
                        item.detail = "下载失败，可手动下载 ffmpeg.exe 并放入 PATH"
                except Exception as e:
                    item.detail = f"下载失败（{e}），可手动安装 FFmpeg"

            # --- yt-dlp: 下载独立 exe ---
            elif item.name == "yt-dlp" and item.status in ("error", "warning"):
                try:
                    from quill.ffmpeg_setup import download_ytdlp
                    exe = download_ytdlp()
                    if exe:
                        item.status = "ok"
                        item.detail = "已自动下载"
                    else:
                        item.detail = "下载失败，可手动下载 yt-dlp.exe"
                except Exception as e:
                    item.detail = f"下载失败（{e}），可手动下载 yt-dlp.exe"

            # --- Whisper: 模型缺失无法自动修复，仅提示 ---
            elif item.name.startswith("Whisper") and item.status in ("error", "warning"):
                item.detail = "内置模型缺失，无法在线修复；请从发布包恢复 tools/models/faster-whisper-small-int8"

    except Exception:
        # Top-level safety net: never swallow / truncate the items list.
        pass

    # --- Exit invariant: same count, same names as we started with ---
    if len(items) != len(original_names):
        safe: list[EnvCheckItem] = []
        for n in original_names:
            try:
                match = next(i for i in items if getattr(i, "name", None) == n)
                safe.append(match)
            except StopIteration:
                safe.append(EnvCheckItem(n, "warning", "状态丢失，已恢复"))
        items = safe
    return items


# ---------------------------------------------------------------------------
# Legacy standalone dialog (not used in startup flow; kept for API compat)
# ---------------------------------------------------------------------------

def show_env_check_dialog() -> bool:
    """Show the environment check dialog. Returns True if all checks pass."""
    from PyQt6.QtCore import Qt
    from PyQt6.QtWidgets import (
        QDialog, QVBoxLayout, QLabel, QPushButton,
        QHBoxLayout, QFrame,
    )
    from PyQt6.QtGui import QGuiApplication

    items = check_environment()
    has_errors = any(i.status == "error" for i in items)
    has_warnings = any(i.status == "warning" for i in items)
    if has_errors or has_warnings:
        items = auto_fix(items)
        has_errors = any(i.status == "error" for i in items)

    dialog = QDialog()
    dialog.setWindowTitle("Quill - Environment Check")
    dialog.setFixedSize(480, 400)
    dialog.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog)
    dialog.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

    container = QFrame()
    container.setStyleSheet("""
        QFrame {
            background: #1a1a2e;
            border-radius: 16px;
            border: 1px solid #2a2a4e;
        }
    """)
    layout = QVBoxLayout(dialog)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.addWidget(container)
    inner = QVBoxLayout(container)
    inner.setContentsMargins(32, 28, 32, 28)
    inner.setSpacing(10)

    title = QLabel("Quill")
    title.setStyleSheet("color: #DF6F2A; font-size: 28px; font-weight: bold; background: transparent; border: none;")
    title.setAlignment(Qt.AlignmentFlag.AlignCenter)
    inner.addWidget(title)
    subtitle = QLabel("Environment Check")
    subtitle.setStyleSheet("color: #888; font-size: 13px; background: transparent; border: none;")
    subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
    inner.addWidget(subtitle)
    inner.addSpacing(6)

    icons = {"ok": "✓", "warning": "⚠", "error": "✗"}
    colors = {"ok": "#4CAF50", "warning": "#FF9800", "error": "#F44336", "checking": "#888"}
    for it in items:
        row = QFrame()
        row.setStyleSheet(f"QFrame {{ background: {colors.get(it.status, '#888')}15; border-radius: 10px; border: none; }}")
        hl = QHBoxLayout(row)
        hl.setContentsMargins(12, 10, 12, 10)
        icon = QLabel(icons.get(it.status, "○"))
        icon.setStyleSheet(
            f"color: {colors.get(it.status, '#888')}; font-size: 16px; font-weight: bold; "
            f"background: white; border-radius: 12px; border: 1.5px solid {colors.get(it.status, '#888')};"
        )
        icon.setFixedSize(24, 24)
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hl.addWidget(icon)
        name_lbl = QLabel(it.name)
        name_lbl.setStyleSheet("color: #ddd; font-size: 14px; background: transparent; border: none;")
        hl.addWidget(name_lbl)
        hl.addStretch()
        if it.detail:
            detail_lbl = QLabel(it.detail)
            detail_lbl.setStyleSheet("color: #888; font-size: 12px; background: transparent; border: none;")
            hl.addWidget(detail_lbl)
        inner.addWidget(row)

    inner.addStretch()
    btn = QPushButton("Continue")
    btn.setStyleSheet("""
        QPushButton {
            background: #DF6F2A; color: white; border: none; border-radius: 8px;
            padding: 10px 24px; font-size: 14px; font-weight: bold;
        }
        QPushButton:hover { background: #E88040; }
    """)
    btn.clicked.connect(dialog.accept)
    inner.addWidget(btn)

    screen = QGuiApplication.primaryScreen().geometry()
    dialog.move((screen.width() - dialog.width()) // 2, (screen.height() - dialog.height()) // 2)
    dialog.exec()
    return not has_errors
