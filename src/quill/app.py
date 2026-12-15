"""
Quill application entry point.

Integrates:
  - Splash animation (feather pen writing Q)
  - QWebChannel bridge (BackendBridge)
  - React frontend (loaded from frontend/dist/ or dev server)

Usage:
  python app.py          # production mode (loads frontend/dist/index.html)
  python app.py --dev    # dev mode (loads http://localhost:5173)
"""

import os
import sys
import io
import json
import time
import webbrowser
import atexit
from pathlib import Path
import ctypes
from ctypes import wintypes

# ============================================================================
# V3-1 启动打点：毫秒级时间戳，写入 AppData/logs/startup.log
# _T0 必须在本模块被导入的最早期设置（ffmpeg 探测发生在下方模块导入期）。
# ============================================================================
_T0 = time.perf_counter()


def _logs_dir() -> Path:
    """AppData/logs 目录（V3-3 起由 paths.py 统一提供）。"""
    from quill.paths import logs_dir
    return logs_dir()


def _mark(stage: str) -> None:
    """记录一个启动阶段打点（相对 _T0 的毫秒数），失败静默。"""
    try:
        d = _logs_dir()
        d.mkdir(parents=True, exist_ok=True)
        elapsed = int((time.perf_counter() - _T0) * 1000)
        with open(d / "startup.log", "a", encoding="utf-8") as f:
            f.write(f"+{elapsed:>6} ms  {stage}\n")
    except Exception:
        pass


def _mark_session_header() -> None:
    try:
        d = _logs_dir()
        d.mkdir(parents=True, exist_ok=True)
        with open(d / "startup.log", "a", encoding="utf-8") as f:
            f.write(
                f"===== Quill start {time.strftime('%Y-%m-%d %H:%M:%S')} "
                f"pid={os.getpid()} =====\n"
            )
    except Exception:
        pass


_mark_session_header()

# --- Fix for PyInstaller console=False mode: stdout/stderr may be None ---
if sys.stdout is None:
    sys.stdout = io.TextIOWrapper(open(os.devnull, "w", encoding="utf-8"), encoding="utf-8")
if sys.stderr is None:
    sys.stderr = io.TextIOWrapper(open(os.devnull, "w", encoding="utf-8"), encoding="utf-8")

# --- Cached user32 / kernel32 function pointers with correct signatures ----
_user32 = ctypes.windll.user32
_kernel32 = ctypes.windll.kernel32

# DefWindowProcW: The magic sauce. After we compute the HT_* result for
# WM_NCHITTEST, we *still* call DefWindowProcW with our computed result so
# that Windows's own modal sizing/moving message loop (EnterSizingLoop /
# EnterMovingLoop) actually fires and produces the correct cursors.
_DefWindowProcW = _user32.DefWindowProcW
_DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
_DefWindowProcW.restype = ctypes.c_ssize_t  # LRESULT is signed pointer-sized

# FFmpeg path - auto-detect (prefer imageio-ffmpeg for full audio support)
import shutil as _shutil
import subprocess as _subprocess

def _run_ffmpeg_check(ffmpeg_exe: str) -> bool:
    """Run ffmpeg -formats and verify audio support."""
    try:
        kwargs = {
            "capture_output": True,
            "text": True,
            "errors": "replace",
            "timeout": 10,
            "cwd": os.path.dirname(ffmpeg_exe),
        }
        if sys.platform == "win32":
            kwargs["creationflags"] = _subprocess.CREATE_NO_WINDOW
        result = _subprocess.run([ffmpeg_exe, '-formats'], **kwargs)
        output = (result.stdout or "") + (result.stderr or "")
        return 'wav' in output.lower() or 's16le' in output.lower()
    except Exception:
        return False


def _find_ffmpeg_path() -> str:
    # 1. Prefer bundled / project-local ffmpeg via ffmpeg_setup
    from quill.ffmpeg_setup import get_ffmpeg_exe

    bundled = get_ffmpeg_exe()
    if bundled and os.path.isfile(bundled):
        if _run_ffmpeg_check(bundled):
            return os.path.dirname(bundled)

    # 2. Try imageio-ffmpeg (has full audio codec support)
    try:
        import imageio_ffmpeg
        ffmpeg_bin = imageio_ffmpeg.get_ffmpeg_exe()
        if os.path.isfile(ffmpeg_bin):
            if _run_ffmpeg_check(ffmpeg_bin):
                return os.path.dirname(ffmpeg_bin)
    except Exception:
        pass

    # 3. Try system PATH ffmpeg
    ffmpeg_bin = _shutil.which("ffmpeg")
    if ffmpeg_bin:
        if _run_ffmpeg_check(ffmpeg_bin):
            return os.path.dirname(ffmpeg_bin)

    # 4. Try candidate locations
    for candidate in [
        r"d:\Trae CN\resources\app\bin",
        r"C:\Program Files\ffmpeg\bin",
        r"C:\ffmpeg\bin",
    ]:
        ffmpeg_exe = os.path.join(candidate, "ffmpeg.exe")
        if os.path.isfile(ffmpeg_exe):
            if _run_ffmpeg_check(ffmpeg_exe):
                return candidate

    # No working ffmpeg found (audio extraction will fail)
    return ""

_mark("ffmpeg_probe_begin")
# V3-2 S1：ffmpeg 探测不再阻塞模块导入期，移入后台线程（见 start_ffmpeg_probe）。
# FFMPEG_PATH 由探测线程填充；启动阶段需要 ffmpeg 的入口用 wait_ffmpeg_probe() 带超时兜底。
FFMPEG_PATH = ""
FFMPEG_PROBE_TIMEOUT = 8.0  # 秒；探测兜底超时（覆盖无 ffmpeg 机器上 10s×N 的最坏情形）

_ffmpeg_probe_thread = None


def start_ffmpeg_probe():
    """启动后台 ffmpeg 探测线程（幂等）。探测完成后自动补 PATH。"""
    global _ffmpeg_probe_thread
    if _ffmpeg_probe_thread is None:
        def _probe():
            global FFMPEG_PATH
            _mark("ffmpeg_probe_thread_begin")
            FFMPEG_PATH = _find_ffmpeg_path()
            # 探测完成后补 PATH（原 setup_paths 逻辑，改由线程完成后执行）
            if os.path.isdir(FFMPEG_PATH) and FFMPEG_PATH not in os.environ.get("PATH", ""):
                os.environ["PATH"] = FFMPEG_PATH + os.pathsep + os.environ.get("PATH", "")
            _mark(f"ffmpeg_probe_thread_end result={FFMPEG_PATH or '(none)'}")
        import threading
        _ffmpeg_probe_thread = threading.Thread(
            target=_probe, daemon=True, name="quill-ffmpeg-probe"
        )
        _ffmpeg_probe_thread.start()
    return _ffmpeg_probe_thread


def wait_ffmpeg_probe(timeout: float | None = None) -> str:
    """提取入口兜底（V3-2 兜底清单第 3 条）：带超时等待探测完成。
    超时后返回当前值（可能为空字符串，此时音频相关功能降级）。"""
    t = start_ffmpeg_probe()
    if t.is_alive():
        t.join(FFMPEG_PROBE_TIMEOUT if timeout is None else timeout)
    return FFMPEG_PATH


_mark("ffmpeg_probe_deferred_to_background")

# QWebEngine flags - MUST be set before QApplication is created
os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = "--disable-gpu --no-sandbox --disable-dev-shm-usage"
os.environ["QT_OPENGL"] = "software"


def setup_paths() -> None:
    """Add src/ to sys.path and FFmpeg to PATH."""
    if getattr(sys, "frozen", False):
        bundle_dir = sys._MEIPASS
    else:
        # app.py is in src/quill/, project root is 3 levels up
        bundle_dir = str(Path(__file__).parent.parent.parent)

    src_dir = os.path.join(bundle_dir, "src")
    if os.path.isdir(src_dir) and src_dir not in sys.path:
        sys.path.insert(0, src_dir)

    # V3-2 S1: FFmpeg 的 PATH 前插改由后台探测线程完成后执行（start_ffmpeg_probe），
    # 此处不再依赖 FFMPEG_PATH（导入期它尚未就绪）。

    # 启动后台 ffmpeg 探测（与 splash/主窗口创建并行）
    start_ffmpeg_probe()


def get_frontend_path() -> Path:
    """Get path to built frontend index.html."""
    if getattr(sys, "frozen", False):
        bundle_dir = Path(sys._MEIPASS)
    else:
        bundle_dir = Path(__file__).parent.parent.parent
    return bundle_dir / "frontend" / "dist" / "index.html"


def is_dev_mode() -> bool:
    """Check if running in dev mode (loads Vite dev server)."""
    return "--dev" in sys.argv


# ---------------------------------------------------------------------------
# Windows native window integration for frameless window
# ---------------------------------------------------------------------------

# Windows message constants
_WM_NCHITTEST = 0x0084
_WM_GETMINMAXINFO = 0x0024
_WM_NCCALCSIZE = 0x0083
_WM_DPICHANGED = 0x02E0
_WM_CREATE = 0x0001
_WM_WINDOWPOSCHANGING = 0x0046
_WM_WINDOWPOSCHANGED = 0x0047

# Hit test return values
_HTCLIENT = 1
_HTCAPTION = 2
_HTLEFT = 10
_HTRIGHT = 11
_HTTOP = 12
_HTTOPLEFT = 13
_HTTOPRIGHT = 14
_HTBOTTOM = 15
_HTBOTTOMLEFT = 16
_HTBOTTOMRIGHT = 17

# Windows styles and extended styles
_GWL_STYLE = -16
_GWL_EXSTYLE = -20
_WS_THICKFRAME = 0x00040000
_WS_MAXIMIZEBOX = 0x00010000
_WS_MINIMIZEBOX = 0x00020000
_WS_SYSMENU = 0x00080000
_WS_CAPTION = 0x00C00000
_WS_EX_APPWINDOW = 0x00040000
_WS_EX_WINDOWEDGE = 0x00000100

# DPI awareness
_DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = ctypes.c_void_p(-4)
_SetProcessDpiAwarenessContext = None
try:
    _user32 = ctypes.windll.user32
    if hasattr(_user32, 'SetProcessDpiAwarenessContext'):
        _SetProcessDpiAwarenessContext = _user32.SetProcessDpiAwarenessContext
        _SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        _SetProcessDpiAwarenessContext.restype = wintypes.BOOL
        # Set per-monitor v2 DPI awareness for best Windows 10/11 experience
        try:
            _SetProcessDpiAwarenessContext(_DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2)
        except Exception:
            pass
except Exception:
    pass


class _MINMAXINFO(ctypes.Structure):
    """Windows MINMAXINFO structure for WM_GETMINMAXINFO."""
    _fields_ = [
        ("ptReserved", wintypes.POINT),
        ("ptMaxSize", wintypes.POINT),
        ("ptMaxPosition", wintypes.POINT),
        ("ptMinTrackSize", wintypes.POINT),
        ("ptMaxTrackSize", wintypes.POINT),
    ]


class _WINDOWPOS(ctypes.Structure):
    """Windows WINDOWPOS structure for WM_WINDOWPOSCHANGING/CHANGED."""
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("hwndInsertAfter", wintypes.HWND),
        ("x", ctypes.c_int),
        ("y", ctypes.c_int),
        ("cx", ctypes.c_int),
        ("cy", ctypes.c_int),
        ("flags", ctypes.c_uint),
    ]


class _NCCALCSIZE_PARAMS(ctypes.Structure):
    """Windows NCCALCSIZE_PARAMS structure for WM_NCCALCSIZE."""
    _fields_ = [
        ("rgrc", wintypes.RECT * 3),
        ("lppos", ctypes.POINTER(_WINDOWPOS)),
    ]


def _apply_native_window_styles(hwnd):
    """
    Apply native Win32 window styles for proper Windows integration:
    - WS_THICKFRAME: Enables Aero Snap, native resize handling, window animations
    - WS_EX_APPWINDOW: Ensures window appears correctly on taskbar
    
    IMPORTANT: We do NOT add WS_CAPTION, WS_SYSMENU, WS_MAXIMIZEBOX, or WS_MINIMIZEBOX
    because those would cause Windows to show a native title bar. Our custom
    title bar (rendered by the React frontend) handles minimize/maximize/close
    via QWebChannel bridge calls.
    """
    if not hwnd:
        return False
    try:
        user32 = ctypes.windll.user32

        # Setup proper signatures based on pointer width
        ptr_size = ctypes.sizeof(ctypes.c_void_p)
        if ptr_size == 8:
            # 64-bit: SetWindowLongPtrW uses LONG_PTR (64-bit)
            SetWindowLongPtrW = user32.SetWindowLongPtrW
            SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
            SetWindowLongPtrW.restype = ctypes.c_ssize_t
            GetWindowLongPtrW = user32.GetWindowLongPtrW
            GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
            GetWindowLongPtrW.restype = ctypes.c_ssize_t
        else:
            # 32-bit: SetWindowLongPtrW == SetWindowLongW, uses LONG (32-bit)
            SetWindowLongPtrW = user32.SetWindowLongW
            SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.LONG]
            SetWindowLongPtrW.restype = wintypes.LONG
            GetWindowLongPtrW = user32.GetWindowLongW
            GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
            GetWindowLongPtrW.restype = wintypes.LONG

        # Get current style and ONLY add WS_THICKFRAME (for Aero Snap + resize).
        # DO NOT add WS_CAPTION, WS_SYSMENU, WS_MAXIMIZEBOX, WS_MINIMIZEBOX
        # as these would cause a native title bar to appear.
        current_style = GetWindowLongPtrW(hwnd, _GWL_STYLE)
        # Ensure WS_CAPTION is NOT set (no native title bar)
        new_style = (current_style | _WS_THICKFRAME) & ~_WS_CAPTION
        SetWindowLongPtrW(hwnd, _GWL_STYLE, new_style)

        # Extended styles for taskbar integration only
        current_exstyle = GetWindowLongPtrW(hwnd, _GWL_EXSTYLE)
        new_exstyle = current_exstyle | _WS_EX_APPWINDOW
        SetWindowLongPtrW(hwnd, _GWL_EXSTYLE, new_exstyle)

        # Force a frame recalculation
        user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0,
                            0x0027 | 0x0080)  # SWP_NOMOVE|SWP_NOSIZE|SWP_NOZORDER|SWP_FRAMECHANGED
        print("[WIN_STYLES] Native window styles applied (frameless with thickframe)")
        return True
    except Exception as e:
        print(f"[WARN] Failed to apply native window styles: {e}")
        import traceback
        traceback.print_exc()
        return False


def _get_title_bar_info(win):
    """Get title bar configuration from window instance or use defaults."""
    border = getattr(win, '_resize_border', 8)
    title_height = getattr(win, '_title_bar_height', 48)
    btn_width = getattr(win, '_button_area_width', 150)
    return border, title_height, btn_width


def _compute_nchittest(win, x_screen, y_screen):
    """
    Pure computation for WM_NCHITTEST. Returns an HT_* constant or None
    if the default window procedure should decide instead.

    Edges and corners are handled natively (HTLEFT/HTRIGHT/etc.) so that
    Windows provides proper resize cursors and Aero Snap.

    The title bar area returns None — drag is handled by the frontend via
    the BackendBridge (WM_SYSCOMMAND + SC_MOVE | HTCAPTION). This avoids
    conflicts between the native event loop and the bridge-based drag.
    """
    rect = win.frameGeometry()
    lx = x_screen - rect.x()
    ly = y_screen - rect.y()
    w = rect.width()
    h = rect.height()

    BORDER_WIDTH, TITLE_BAR_HEIGHT, BUTTON_AREA_WIDTH = _get_title_bar_info(win)

    if win.isMaximized():
        # When maximized, no resize or native drag — the bridge handles it.
        return _HTCLIENT

    # Corners (priority over edges)
    if lx < BORDER_WIDTH:
        if ly < BORDER_WIDTH:
            return _HTTOPLEFT
        if ly >= h - BORDER_WIDTH:
            return _HTBOTTOMLEFT
    elif lx >= w - BORDER_WIDTH:
        if ly < BORDER_WIDTH:
            return _HTTOPRIGHT
        if ly >= h - BORDER_WIDTH:
            return _HTBOTTOMRIGHT

    # Edges
    if lx < BORDER_WIDTH:
        return _HTLEFT
    if lx >= w - BORDER_WIDTH:
        return _HTRIGHT
    if ly < BORDER_WIDTH:
        return _HTTOP
    if ly >= h - BORDER_WIDTH:
        return _HTBOTTOM

    # Title bar area — do NOT return HTCAPTION here.
    # Drag is handled by the frontend via bridge.start_window_drag(),
    # which sends WM_SYSCOMMAND with SC_MOVE | HTCAPTION to Windows.
    # Returning HTCAPTION from nativeEvent would conflict with this.

    return None  # default handling (client area)


def create_frameless_window():
    """
    Create a SIMPLE frameless QMainWindow.

    Uses pure Qt FramelessWindowHint - no Win32 hackery, no nativeEvent overrides.
    This is the most reliable approach:
      - Qt's FramelessWindowHint reliably removes the native title bar
      - Custom title bar rendered by React frontend (TitleBar.tsx)
      - Window drag handled via bridge.start_window_drag()
      - Minimize/Maximize/Close handled via bridge methods
    """
    from PyQt6.QtCore import Qt
    from PyQt6.QtWidgets import QMainWindow

    class _Impl(QMainWindow):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            # PURE Qt frameless window - no Win32 style manipulation
            flags = (
                Qt.WindowType.FramelessWindowHint
                | Qt.WindowType.Window
                | Qt.WindowType.WindowMinimizeButtonHint
                | Qt.WindowType.WindowMaximizeButtonHint
                | Qt.WindowType.WindowCloseButtonHint
            )
            self.setWindowFlags(flags)
            # Do NOT use WA_TranslucentBackground - it causes visual issues
            # on some systems. Opaque background is fine since frontend CSS
            # sets body background to match.
            self._closing = False

        def closeEvent(self, event):
            self._closing = True
            super().closeEvent(event)

    win = _Impl()
    return win


# ---------------------------------------------------------------------------
# Unified Context Menu (replaces all Chrome-native right-click menus)
# ---------------------------------------------------------------------------

_CONTEXT_MENU_QSS_LIGHT = """
QMenu {
    background-color: #FFFFFF;
    border: 1px solid #E5E5E0;
    border-radius: 12px;
    padding: 6px 0;
    box-shadow: 0 8px 24px rgba(0, 0, 0, 0.12);
}
QMenu::item {
    padding: 8px 28px 8px 16px;
    border-radius: 4px;
    margin: 2px 6px;
    color: #1A1A1A;
    font-size: 13px;
    selection-background-color: #F5F5F3;
    selection-color: #1A1A1A;
}
QMenu::item:selected {
    background-color: #F5F5F3;
    color: #1A1A1A;
}
QMenu::item:disabled {
    color: #BBBBBB;
}
QMenu::separator {
    height: 1px;
    background: #EEEEEA;
    margin: 6px 12px;
}
QMenu::icon {
    width: 16px;
    height: 16px;
    margin-left: 8px;
}
"""

_CONTEXT_MENU_QSS_DARK = """
QMenu {
    background-color: #252525;
    border: 1px solid #3A3A3A;
    border-radius: 12px;
    padding: 6px 0;
    box-shadow: 0 8px 24px rgba(0, 0, 0, 0.4);
}
QMenu::item {
    padding: 8px 28px 8px 16px;
    border-radius: 4px;
    margin: 2px 6px;
    color: #E8E8E8;
    font-size: 13px;
    selection-background-color: #323232;
    selection-color: #E8E8E8;
}
QMenu::item:selected {
    background-color: #323232;
    color: #E8E8E8;
}
QMenu::item:disabled {
    color: #666666;
}
QMenu::separator {
    height: 1px;
    background: #333333;
    margin: 6px 12px;
}
QMenu::icon {
    width: 16px;
    height: 16px;
    margin-left: 8px;
}
"""

# JavaScript to detect element under cursor
_CONTEXT_DETECT_JS = """
(function() {
    var el = document.elementFromPoint(%1, %2);
    if (!el) return { type: 'page', link: '', image: '', text: '' };

    var info = { type: 'page', link: '', image: '', text: '' };

    // Check for selected text
    var sel = window.getSelection();
    if (sel && sel.toString().trim()) {
        info.type = 'text';
        info.text = sel.toString().trim().substring(0, 500);
    }

    // Check for link
    var anchor = el.closest('a[href]');
    if (anchor) {
        info.type = 'link';
        info.link = anchor.href || '';
    }

    // Check for image
    if (el.tagName === 'IMG') {
        info.type = info.type === 'link' ? 'image' : 'image';
        info.image = el.src || '';
    }

    // Check for input/textarea/contenteditable
    if (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA' || el.isContentEditable) {
        if (info.type === 'page') info.type = 'editable';
        info.hasSelection = !!(el.value && el.selectionStart !== undefined && el.selectionStart !== el.selectionEnd);
    }

    // Check for video/audio
    if (el.tagName === 'VIDEO' || el.tagName === 'AUDIO') {
        info.type = 'media';
    }

    return info;
})()
"""


def _get_is_dark_theme():
    """Check if the user has set dark mode preference."""
    try:
        from PyQt6.QtWidgets import QApplication
        from PyQt6.QtGui import QPalette
        app = QApplication.instance()
        if app:
            theme = app.property("quill_theme")
            if theme == "dark":
                return True
            # Fallback: check system palette
            palette = app.palette()
            bg = palette.color(QPalette.ColorRole.Window)
            brightness = (bg.red() * 299 + bg.green() * 587 + bg.blue() * 114) / 1000
            return brightness < 128
    except Exception:
        pass
    return False


def _set_context_menu_theme(qmenu):
    """Apply light or dark QSS to a QMenu based on current theme."""
    is_dark = _get_is_dark_theme()
    qmenu.setStyleSheet(_CONTEXT_MENU_QSS_DARK if is_dark else _CONTEXT_MENU_QSS_LIGHT)
    return is_dark


def _build_context_menu(view, global_pos, page_pos, bridge):
    """
    Build and show a unified context menu.

    Uses JavaScript to detect the element under the cursor, then
    constructs an appropriate QMenu with consistent Quill styling.
    """
    from PyQt6.QtCore import QPoint, QPointF, Qt
    from PyQt6.QtGui import QAction, QKeySequence
    from PyQt6.QtWidgets import QMenu, QApplication

    # Run JS to detect element type at cursor position
    x_js = page_pos.x()
    y_js = page_pos.y()
    js = _CONTEXT_DETECT_JS % (x_js, y_js)

    def on_detected(info_json):
        try:
            info = json.loads(info_json)
        except Exception:
            info = {"type": "page", "link": "", "image": "", "text": ""}

        m = QMenu(view)
        _set_context_menu_theme(m)

        detected_type = info.get("type", "page")
        link_url = info.get("link", "")
        image_url = info.get("image", "")
        has_text = bool(info.get("text", ""))
        is_editable = detected_type == "editable"
        is_link = detected_type in ("link",)
        is_image = detected_type == "image"
        is_media = detected_type == "media"

        # === Text editing actions ===
        if is_editable and (has_text or info.get("hasSelection")):
            act_cut = QAction("剪切", m)
            act_cut.setShortcut(QKeySequence.StandardKey.Cut)
            act_cut.setEnabled(has_text)
            act_cut.triggered.connect(lambda: view.page().runJavaScript("document.execCommand('cut')"))
            m.addAction(act_cut)

            act_copy = QAction("复制", m)
            act_copy.setShortcut(QKeySequence.StandardKey.Copy)
            act_copy.setEnabled(has_text)
            act_copy.triggered.connect(lambda: view.page().runJavaScript("document.execCommand('copy')"))
            m.addAction(act_copy)

            act_paste = QAction("粘贴", m)
            act_paste.setShortcut(QKeySequence.StandardKey.Paste)
            act_paste.triggered.connect(lambda: view.page().runJavaScript("document.execCommand('paste')"))
            m.addAction(act_paste)

            act_sel_all = QAction("全选", m)
            act_sel_all.setShortcut(QKeySequence.StandardKey.SelectAll)
            act_sel_all.triggered.connect(lambda: view.page().runJavaScript("document.execCommand('selectAll')"))
            m.addAction(act_sel_all)

            m.addSeparator()

        # === Link actions ===
        if is_link and link_url:
            act_copy_link = QAction("复制链接", m)
            act_copy_link.triggered.connect(
                lambda: QApplication.clipboard().setText(link_url)
            )
            m.addAction(act_copy_link)

            act_open_link = QAction("在新窗口打开链接", m)
            act_open_link.triggered.connect(
                lambda: webbrowser.open(link_url)
            )
            m.addAction(act_open_link)
            m.addSeparator()

        # === Image actions ===
        if is_image and image_url:
            act_copy_img = QAction("复制图片地址", m)
            act_copy_img.triggered.connect(
                lambda: QApplication.clipboard().setText(image_url)
            )
            m.addAction(act_copy_img)
            m.addSeparator()

        # === Media actions ===
        if is_media:
            act_pic = QAction("图片另存为...", m)
            m.addAction(act_pic)
            m.addSeparator()

        # === Text selection (non-editable) ===
        if has_text and not is_editable:
            act_copy_text = QAction("复制", m)
            act_copy_text.setShortcut(QKeySequence.StandardKey.Copy)
            act_copy_text.triggered.connect(
                lambda: QApplication.clipboard().setText(info.get("text", ""))
            )
            m.addAction(act_copy_text)
            m.addSeparator()

        # === Always-available actions ===
        act_reload = QAction("刷新", m)
        act_reload.setShortcut(QKeySequence.StandardKey.Refresh)
        act_reload.triggered.connect(view.reload)
        m.addAction(act_reload)

        act_sel_all_pg = QAction("全选页面", m)
        act_sel_all_pg.setShortcut(QKeySequence.StandardKey.SelectAll)
        act_sel_all_pg.triggered.connect(
            lambda: view.page().runJavaScript("document.execCommand('selectAll')")
        )
        m.addAction(act_sel_all_pg)

        m.addSeparator()

        act_inspect = QAction("开发者工具", m)
        act_inspect.setShortcut(QKeySequence(Qt.Key.Key_F12))
        act_inspect.triggered.connect(view.showDevTools)
        m.addAction(act_inspect)

        # Show menu at global cursor position
        m.popup(global_pos)
        m.exec()
        m.deleteLater()

    view.page().runJavaScript(js, on_detected)


class _ContextMenuEventFilter:
    """
    Context menu handler for QWebEngineView.

    Uses the contextMenuRequested signal on QWebEnginePage, which is the
    official and most reliable way to intercept right-click menus in
    QtWebEngine. Falls back to eventFilter if the signal is unavailable.
    """

    @staticmethod
    def setup(view, bridge=None):
        """
        Connect to the page's contextMenuRequested signal and suppress
        the default Chrome menu by setting CustomContextMenu policy.
        """
        from PyQt6.QtCore import Qt, QPoint, QEvent, QObject

        # Use CustomContextMenu on the view widget so Qt/WebEngine
        # doesn't show its built-in menu, but still emits the
        # contextMenuRequested signal for us to handle
        view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)

        # --- Primary approach: contextMenuRequested signal (PyQt6 >= 6.2) ---
        try:
            def on_context_menu_requested(request):
                """Handle contextMenuRequested signal from QWebEnginePage."""
                try:
                    if request is None:
                        return
                    request.setAccepted(True)
                    screen_pos = request.position()
                    global_pos = QPoint(int(screen_pos.x()), int(screen_pos.y()))
                    view_pos = view.mapFromGlobal(global_pos)
                    page_pos = QPoint(view_pos.x(), view_pos.y())
                    _build_context_menu(view, global_pos, page_pos, bridge)
                except Exception as e:
                    print(f"[CONTEXT_MENU] Error: {e}")

            view.page().contextMenuRequested.connect(on_context_menu_requested)
            view._context_handler = on_context_menu_requested
        except (AttributeError, TypeError):
            # Signal not available in this PyQt6 version, use fallback
            print("[CONTEXT_MENU] contextMenuRequested not available, using event filter fallback")

        # --- Backup: event filter on the view widget ---
        class _BackupFilter(QObject):
            def eventFilter(self, obj, event):
                if event.type() == QEvent.Type.ContextMenu:
                    try:
                        global_pos = event.globalPos()
                        page_pos = event.pos()
                        _build_context_menu(view, global_pos, page_pos, bridge)
                    except Exception as e:
                        print(f"[CONTEXT_MENU] Error (backup): {e}")
                    event.accept()
                    return True
                return False

        _backup = _BackupFilter(view)
        view.installEventFilter(_backup)
        view._context_filter = _backup

        return view


class _ContextWebEngineView:
    """
    Backward-compatible alias for the context menu setup.

    Delegates to _ContextMenuEventFilter internally.
    """

    @staticmethod
    def setup(view, bridge=None):
        return _ContextMenuEventFilter.setup(view, bridge)


class MainWindow:
    """
    Main application window.

    Frameless window containing a QWebEngineView that loads the React
    frontend. The BackendBridge is registered on QWebChannel so the
    frontend can call Python methods via window.backend.
    """

    def __init__(self, dev_mode: bool = False):
        from PyQt6.QtCore import QUrl
        from PyQt6.QtGui import QColor
        from PyQt6.QtWebEngineWidgets import QWebEngineView
        from PyQt6.QtWebChannel import QWebChannel

        # Frameless window with native resize + Windows integration
        window = create_frameless_window()
        window.setWindowTitle("Quill")
        window.setMinimumSize(960, 640)
        window.resize(1200, 800)

        # Config manager
        from quill.config import ConfigManager
        config_manager = ConfigManager()

        # Web engine view
        view = QWebEngineView()
        # Opaque white background — the frontend CSS (html/body/#root)
        # also sets background-color: #FFFFFF, so both layers agree.
        view.page().setBackgroundColor(QColor(255, 255, 255))

        # V3-1: 页面加载完成打点；V3-2: 记录加载完成标志（竞态双保险用）
        self._load_finished = False

        def _on_load_finished(ok: bool) -> None:
            self._load_finished = True
            _mark(f"page_load_finished ok={ok}")

        view.loadFinished.connect(_on_load_finished)

        # Bridge + WebChannel
        from quill.bridge import BackendBridge
        bridge = BackendBridge(config_manager)
        bridge.set_window(window)

        channel = QWebChannel()
        channel.registerObject("backend", bridge)
        view.page().setWebChannel(channel)

        # CRITICAL: Install qwebchannel.js shim BEFORE loading the page.
        # file:// URLs do NOT get Qt's auto-injected qrc:///qtwebchannel/qwebchannel.js,
        # so we must embed the official implementation directly.
        MainWindow._install_qwebchannel_shim(view)

        # Polling-based quit detection: check a JS flag every 150ms.
        # When the user clicks the close button, frontend sets window.__shouldQuit = true.
        # This bypasses QWebChannel entirely for maximum reliability.
        import os as _os_for_quit
        from PyQt6.QtCore import QTimer as _QTimer_for_quit

        def _check_quit_flag():
            try:
                if view is None:
                    return
                page = view.page()
                if page is None:
                    return
                page.runJavaScript(
                    "Number(window.__shouldQuit === true)",
                    lambda result: (
                        _os_for_quit._exit(0)
                        if (result is True or result == 1 or result == "1" or
                            (isinstance(result, (int, float)) and int(result) > 0))
                        else None
                    )
                )
            except Exception:
                pass

        _quit_timer = _QTimer_for_quit()
        _quit_timer.timeout.connect(_check_quit_flag)
        _quit_timer.start(150)

        # Set up unified context menu (replacing all Chrome-native menus)
        _ContextWebEngineView.setup(view, bridge)

        # In dev mode load from Vite dev server, otherwise from built dist.
        if dev_mode:
            view.load(QUrl("http://localhost:5173"))
        else:
            frontend_path = get_frontend_path()
            if frontend_path.exists():
                view.load(QUrl.fromLocalFile(str(frontend_path)))
            else:
                view.setHtml(
                    "<html><body style='font-family:sans-serif;padding:40px;'>"
                    "<h2>前端未构建</h2>"
                    "<p>请在 frontend 目录运行 npm install && npm run build</p>"
                    "</body></html>"
                )

        window.setCentralWidget(view)

        # Store references on the window to prevent GC
        window._view = view
        window._bridge = bridge
        window._channel = channel

        self.window = window
        self.bridge = bridge
        _mark("mainwindow_created")

    # ------------------------------------------------------------------
    # QWebChannel JS shim for production mode (file:// URL)
    # ------------------------------------------------------------------
    @staticmethod
    def _install_qwebchannel_shim(view):
        """
        Inject qwebchannel.js at DocumentCreation time.
        file:// URLs don't get Qt's auto-injected qrc:///qtwebchannel/qwebchannel.js,
        so we embed the official Qt 6.2.0 implementation directly in Python.
        No file loading required — zero risk of path issues.
        """
        try:
            from PyQt6.QtWebEngineCore import QWebEngineScript

            # Official Qt qwebchannel.js 6.2.0 (embedded, no file dependency)
            # This is the exact implementation from npm package "qwebchannel@6.2.0"
            qwc_js = r'''
"use strict";
var QWebChannelMessageTypes = {
    signal: 1,
    propertyUpdate: 2,
    init: 3,
    idle: 4,
    debug: 5,
    invokeMethod: 6,
    connectToSignal: 7,
    disconnectFromSignal: 8,
    setProperty: 9,
    response: 10,
};
var QWebChannel = function(transport, initCallback) {
    if (typeof transport !== "object" || (typeof transport.send !== "function" && typeof transport.sendMessage !== "function")) {
        console.error("QWebChannel: transport must have send() or sendMessage()");
        return;
    }
    var channel = this;
    this.transport = transport;
    this.send = function(data) {
        if (typeof(data) !== "string") { data = JSON.stringify(data); }
        try { channel.transport.send(data); }
        catch(e1) {
            try { channel.transport.sendMessage(data); }
            catch(e2) { console.error("QWebChannel send failed:", e1, e2); }
        }
    };
    this.transport.onmessage = function(message) {
        var data;
        if (typeof message === "string") { data = message; }
        else if (message && message.data) { data = message.data; }
        else if (message && typeof message === "object") { data = message; }
        else { return; }
        if (typeof data === "string") {
            try { data = JSON.parse(data); }
            catch(e) { return; }
        }
        if (!data || typeof data.type !== "number") return;
        switch (data.type) {
            case QWebChannelMessageTypes.signal: channel.handleSignal(data); break;
            case QWebChannelMessageTypes.response: channel.handleResponse(data); break;
            case QWebChannelMessageTypes.propertyUpdate: channel.handlePropertyUpdate(data); break;
            default: break;
        }
    };
    this.execCallbacks = {};
    this.execId = 0;
    this.exec = function(data, callback) {
        if (!callback) { channel.send(data); return; }
        if (channel.execId === Number.MAX_VALUE) channel.execId = Number.MIN_VALUE;
        data.id = channel.execId++;
        channel.execCallbacks[data.id] = callback;
        channel.send(data);
    };
    this.objects = {};
    this.handleSignal = function(message) {
        var object = channel.objects[message.object];
        if (object) object.signalEmitted(message.signal, message.args);
    };
    this.handleResponse = function(message) {
        if (!message.hasOwnProperty("id")) return;
        channel.execCallbacks[message.id](message.data);
        delete channel.execCallbacks[message.id];
    };
    this.handlePropertyUpdate = function(message) {
        message.data.forEach(function(item) {
            var object = channel.objects[item.object];
            if (object) object.propertyUpdate(item.signals, item.properties);
        });
        channel.exec({type: QWebChannelMessageTypes.idle});
    };
    this.debug = function(message) {
        channel.send({type: QWebChannelMessageTypes.debug, data: message});
    };
    channel.exec({type: QWebChannelMessageTypes.init}, function(data) {
        for (var objectName of Object.keys(data)) {
            new QObject(objectName, data[objectName], channel);
        }
        for (var objectName of Object.keys(channel.objects)) {
            channel.objects[objectName].unwrapProperties();
        }
        if (initCallback) initCallback(channel);
        channel.exec({type: QWebChannelMessageTypes.idle});
    });
};
function QObject(name, data, webChannel) {
    this.__id__ = name;
    webChannel.objects[name] = this;
    this.__objectSignals__ = {};
    this.__propertyCache__ = {};
    var object = this;
    this.unwrapQObject = function(response) {
        if (response instanceof Array) return response.map(function(qobj) { return object.unwrapQObject(qobj); });
        if (!(response instanceof Object)) return response;
        if (!response["__QObject*__"] || response.id === undefined) {
            var jObj = {};
            for (var propName of Object.keys(response)) {
                jObj[propName] = object.unwrapQObject(response[propName]);
            }
            return jObj;
        }
        var objectId = response.id;
        if (webChannel.objects[objectId]) return webChannel.objects[objectId];
        if (!response.data) return;
        var qObject = new QObject(objectId, response.data, webChannel);
        qObject.destroyed.connect(function() {
            if (webChannel.objects[objectId] === qObject) {
                delete webChannel.objects[objectId];
                Object.keys(qObject).forEach(function(name) { delete qObject[name]; });
            }
        });
        qObject.unwrapProperties();
        return qObject;
    };
    this.unwrapProperties = function() {
        for (var propertyIdx of Object.keys(object.__propertyCache__)) {
            object.__propertyCache__[propertyIdx] = object.unwrapQObject(object.__propertyCache__[propertyIdx]);
        }
    };
    function addSignal(signalData, isPropertyNotifySignal) {
        var signalName = signalData[0];
        var signalIndex = signalData[1];
        object[signalName] = {
            connect: function(callback) {
                if (typeof(callback) !== "function") return;
                object.__objectSignals__[signalIndex] = object.__objectSignals__[signalIndex] || [];
                object.__objectSignals__[signalIndex].push(callback);
                if (isPropertyNotifySignal) return;
                if (signalName === "destroyed") return;
                if (object.__objectSignals__[signalIndex].length == 1) {
                    webChannel.exec({type: QWebChannelMessageTypes.connectToSignal, object: object.__id__, signal: signalIndex});
                }
            },
            disconnect: function(callback) {
                object.__objectSignals__[signalIndex] = (object.__objectSignals__[signalIndex] || []).filter(function(c) { return c != callback; });
                if (!isPropertyNotifySignal && object.__objectSignals__[signalIndex].length === 0) {
                    webChannel.exec({type: QWebChannelMessageTypes.disconnectFromSignal, object: object.__id__, signal: signalIndex});
                }
            }
        };
    }
    function invokeSignalCallbacks(signalName, signalArgs) {
        var connections = object.__objectSignals__[signalName];
        if (connections) connections.forEach(function(callback) { callback.apply(callback, signalArgs); });
    }
    this.propertyUpdate = function(signals, propertyMap) {
        for (var propertyIndex of Object.keys(propertyMap)) {
            object.__propertyCache__[propertyIndex] = this.unwrapQObject(propertyMap[propertyIndex]);
        }
        for (var signalName of Object.keys(signals)) {
            invokeSignalCallbacks(signalName, signals[signalName]);
        }
    };
    this.signalEmitted = function(signalName, signalArgs) {
        invokeSignalCallbacks(signalName, this.unwrapQObject(signalArgs));
    };
    function addMethod(methodData) {
        var methodName = methodData[0];
        var methodIdx = methodData[1];
        var invokedMethod = methodName[methodName.length - 1] === ')' ? methodIdx : methodName;
        object[methodName] = function() {
            var args = [];
            var callback, errCallback;
            for (var i = 0; i < arguments.length; ++i) {
                var argument = arguments[i];
                if (typeof argument === "function") callback = argument;
                else args.push(argument);
            }
            var result;
            if (!callback && typeof(Promise) === 'function') {
                result = new Promise(function(resolve, reject) { callback = resolve; errCallback = reject; });
            }
            webChannel.exec({type: QWebChannelMessageTypes.invokeMethod, object: object.__id__, method: invokedMethod, args: args}, function(response) {
                if (response !== undefined) {
                    var r = object.unwrapQObject(response);
                    if (callback) (callback)(r);
                } else if (errCallback) errCallback();
            });
            return result;
        };
    }
    function bindGetterSetter(propertyInfo) {
        var propertyIndex = propertyInfo[0];
        var propertyName = propertyInfo[1];
        var notifySignalData = propertyInfo[2];
        object.__propertyCache__[propertyIndex] = propertyInfo[3];
        if (notifySignalData) {
            if (notifySignalData[0] === 1) notifySignalData[0] = propertyName + "Changed";
            addSignal(notifySignalData, true);
        }
        Object.defineProperty(object, propertyName, {
            configurable: true,
            get: function() {
                var v = object.__propertyCache__[propertyIndex];
                return v;
            },
            set: function(value) {
                if (value === undefined) return;
                object.__propertyCache__[propertyIndex] = value;
                webChannel.exec({type: QWebChannelMessageTypes.setProperty, object: object.__id__, property: propertyIndex, value: value});
            }
        });
    }
    data.methods.forEach(addMethod);
    data.properties.forEach(bindGetterSetter);
    data.signals.forEach(function(signal) { addSignal(signal, false); });
    Object.assign(object, data.enums);
}
'''.strip()

            page = view.page()
            sci = QWebEngineScript()
            sci.setName("qwebchannel_shim")
            sci.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
            sci.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
            sci.setRunsOnSubFrames(False)
            sci.setSourceCode(qwc_js)
            page.scripts().insert(sci)
            print("[QWC] qwebchannel.js injected (embedded)")
        except Exception as e:
            print(f"[QWC] shim install failed: {e}")

    def show(self):
        self.window.show()


def _show_error_dialog(title: str, message: str):
    """Show an error dialog for unhandled exceptions."""
    try:
        from PyQt6.QtWidgets import QMessageBox, QApplication
        # Ensure QApplication exists
        app = QApplication.instance()
        if app is None:
            app = QApplication(sys.argv)
        msg = QMessageBox()
        msg.setIcon(QMessageBox.Icon.Critical)
        msg.setWindowTitle(title)
        msg.setText(message)
        msg.setStandardButtons(QMessageBox.StandardButton.Ok)
        msg.exec()
    except Exception:
        # Fallback: print to console
        print(f"[{title}] {message}", file=sys.stderr)


def _startup_log(msg):
    """Write a startup diagnostic line to _startup.log next to the project root."""
    try:
        log_path = Path(__file__).parent.parent.parent / "_startup.log"
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(msg + "\n")
    except Exception:
        pass


def main():
    """Application entry point."""
    # V3-3 便携目录：路径收敛必须最先做。
    # apply_portable_env 须在任何 torch/whisper 相关导入前；迁移为纯文件操作。
    from quill import paths
    paths.apply_portable_env()
    for _mig in paths.migrate_legacy_data():
        _mark(f"migrated {_mig}")

    setup_paths()

    # --- Startup diagnostic log (temporary, remove after stable) ---
    import time as _time
    log_path = Path(__file__).parent.parent.parent / "_startup.log"
    try:
        with open(log_path, "w", encoding="utf-8") as f:
            f.write(f"=== Quill startup {_time.strftime('%Y-%m-%d %H:%M:%S')} ===\n")
            f.write(f"Python: {sys.version}\n")
            f.write(f"Executable: {sys.executable}\n")
            f.write(f"sys.path[0]: {sys.path[0]}\n\n")
    except Exception:
        pass

    # Global exception handler - prevents silent crashes
    def exception_hook(exctype, value, tb):
        import traceback as tb_mod
        error_text = "".join(tb_mod.format_exception(exctype, value, tb))
        print(error_text, file=sys.stderr)
        _startup_log(f"[EXCEPTION] {error_text}")
        _show_error_dialog("Quill Error", f"An error occurred:\n\n{value}\n\nDetails:\n{error_text[:500]}")

    sys.excepthook = exception_hook

    _startup_log("[1/5] Importing PyQt6...")
    try:
        from PyQt6.QtCore import Qt, QTimer, QThread, pyqtSignal
        from PyQt6.QtWidgets import QApplication
        _startup_log("  OK: PyQt6 imported")
    except Exception as e:
        _startup_log(f"  FAIL: {e}")
        import traceback
        _startup_log(traceback.format_exc())
        raise

    # QtWebEngine requires AA_ShareOpenGLContexts before QApplication is created.
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)

    _startup_log("[2/5] Creating QApplication...")
    app = QApplication(sys.argv)
    app.setApplicationName("Quill")
    app.setQuitOnLastWindowClosed(False)
    _mark("qapplication_created")

    # V3-3 单实例锁（QLockFile 放 AppData/）：双开拦截并提示
    from PyQt6.QtCore import QLockFile
    from PyQt6.QtWidgets import QMessageBox
    from quill.paths import lock_file
    _lock = QLockFile(str(lock_file()))
    _lock.setStaleLockTime(0)  # 永不认为锁过期：按持有进程 PID 判定存活
    if not _lock.tryLock(0):
        _mark("single_instance: second instance blocked")
        QMessageBox.warning(None, "Quill", "Quill 已经在运行中。\n请勿重复启动。")
        sys.exit(0)
    app._lock = _lock  # 保持引用，防止锁被释放

    # V3-3 WebEngine 便携化：持久化数据显式指向 AppData/cache/webengine。
    # 必须在任何 QWebEngineView/Profile 页面创建之前设置。
    try:
        from PyQt6.QtWebEngineCore import QWebEngineProfile
        from quill.paths import webengine_dir
        # Qt6 无 setPersistentDataPath（Qt5 API），等价拆为两项：
        #   persistentStoragePath → 持久化存储（LocalStorage/IndexedDB）
        #   cachePath             → HTTP 缓存
        we = webengine_dir()
        storage_path = we / "storage"
        cache_path = we / "httpcache"
        storage_path.mkdir(parents=True, exist_ok=True)
        cache_path.mkdir(parents=True, exist_ok=True)
        profile = QWebEngineProfile.defaultProfile()
        profile.setCachePath(str(cache_path))
        profile.setPersistentStoragePath(str(storage_path))
        # 回读确认设置生效
        _mark(f"webengine_profile_paths={we}")
        _mark(f"webengine_actual_storage={profile.persistentStoragePath()}")
        _mark(f"webengine_actual_cache={profile.cachePath()}")
    except Exception as e:
        _mark(f"webengine_profile_setup_error {e}")

    dev = is_dev_mode()
    _startup_log(f"  dev_mode={dev}")

    _startup_log("[3/5] Creating main window...")
    try:
        if dev:
            main_window = MainWindow(dev_mode=True)
            main_window.show()
            app._window = main_window
            app.setQuitOnLastWindowClosed(True)
            _mark("mainwindow_visible (dev)")
        else:
            from quill.splash import SplashWindow

            splash = SplashWindow()
            splash.show()
            splash.start()
            app._splash = splash
            _mark("splash_shown")

            # ------------------------------------------------------------------
            # V3-2 S2：MainWindow 与 splash 动画并行创建，页面预加载。
            # 窗口显示条件 = 动画播完 && 页面 loadFinished（缺一不 show）。
            # ------------------------------------------------------------------
            _startup_log("[4/5] Creating MainWindow (parallel with splash)...")
            _mark("mainwindow_create_begin")
            main_window = MainWindow(dev_mode=False)

            state = {"anim_done": False, "page_ok": False, "shown": False}

            def _start_env_check_async():
                """V3-2 S3：窗口显示后异步跑环境检测。
                检测在工作线程执行（不做任何 UI），结果经 pyqtSignal 回主线程
                创建弹窗（兜底清单第 3 条：跨线程建 widget 会崩）。"""
                from quill.env_check import check_environment

                class _EnvCheckWorker(QThread):
                    done = pyqtSignal(object)

                    def run(self):
                        _mark("env_check_thread_begin")
                        try:
                            items = check_environment()
                        except Exception as e:
                            _mark(f"env_check_thread_error {e}")
                            items = None
                        self.done.emit(items)

                worker = _EnvCheckWorker(app)
                app._env_worker = worker  # 防 GC

                def _on_env_done(items):
                    worker.deleteLater()
                    app._env_worker = None
                    if items is None:
                        return
                    _mark("env_check_done (async)")
                    issues = [i for i in items if i.status in ("error", "warning")]
                    if issues:
                        _startup_log(f"  env issues: {len(issues)} items")
                        _mark(f"env_issues {len(issues)}")
                        try:
                            from quill.env_dialog import show_startup_env_dialog
                            # 兜底清单第 4 条：auto_fix 与用户操作并发写 config 有竞态，
                            # 改为仅提示，不再自动修复。
                            show_startup_env_dialog(items, auto_fix_func=None)
                            _mark("env_dialog_closed")
                        except Exception as e:
                            _startup_log(f"  env dialog error: {e}")
                            _mark(f"env_dialog_error {e}")

                worker.done.connect(_on_env_done)
                worker.start()

            def _show_window():
                if state["shown"]:
                    return
                if not (state["anim_done"] and state["page_ok"]):
                    return
                state["shown"] = True
                app._window = main_window
                main_window.show()
                app.setQuitOnLastWindowClosed(True)
                splash.deleteLater()
                _startup_log("  OK: MainWindow shown")
                _mark("mainwindow_visible")
                # S3：窗口显示后才开始环境检测（不再阻塞启动）
                _start_env_check_async()

            def _on_splash_finished():
                # 兜底清单第 2 条：点击跳过动画只提前 anim_done，
                # 窗口仍等待 loadFinished（防白屏）。
                state["anim_done"] = True
                _mark("splash_finished")
                _show_window()

            def _on_page_ready(ok: bool):
                state["page_ok"] = True
                _mark(f"page_ready ok={ok}")
                _show_window()

            # 注意：view 存储在内部 QWidget（window._view），MainWindow 是包装对象
            _view = main_window.window._view
            _view.loadFinished.connect(_on_page_ready)

            # 兜底清单第 1 条（loadFinished 竞态双保险）：
            # a) 连接信号后立即查询加载是否已完成（信号可能在连接前已发）；
            if getattr(main_window, "_load_finished", False):
                _mark("page_race_check: loadFinished already fired before connect")
                _on_page_ready(True)
            elif not _view.page().isLoading():
                _mark("page_race_check: not loading yet, wait for signal/timeout")

            # b) 4s 超时强制显示（防僵尸窗口）
            def _force_show():
                if state["shown"]:
                    return
                _mark("force_show_timeout (4s)")
                state["anim_done"] = True
                state["page_ok"] = True
                _show_window()

            QTimer.singleShot(4000, _force_show)

            splash.finished.connect(_on_splash_finished)

        _startup_log("[5/5] Entering event loop...")
        sys.exit(app.exec())
    except Exception as e:
        import traceback
        error_text = traceback.format_exc()
        _startup_log(f"[FATAL] {error_text}")
        _show_error_dialog("Quill Startup Error", f"Failed to start:\n\n{e}\n\n{error_text[:500]}")
        sys.exit(1)


if __name__ == "__main__":
    main()
