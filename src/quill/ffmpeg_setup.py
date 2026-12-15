"""
Auto-download a working ffmpeg binary to the project's tools/ directory.
This runs on first launch and ensures a full ffmpeg (with audio support) is available,
without requiring users to install anything manually.

For frozen (PyInstaller) builds, ffmpeg is stored in a user-writable
persistent directory (%APPDATA%\\Quill\\tools\\) so that downloads survive
app restarts and don't get blocked by the read-only sys._MEIPASS.
"""

import os
import sys
import shutil
import subprocess
import urllib.request
import zipfile
from pathlib import Path


def _is_frozen() -> bool:
    return getattr(sys, "frozen", False)


def _get_bundle_dir() -> Path:
    """Return the root directory that contains bundled resources.

    In a PyInstaller one-dir build, sys._MEIPASS points to the _internal
    folder next to the executable. We also tolerate the executable's parent
    directory for robustness.
    """
    if _is_frozen():
        meipass = Path(getattr(sys, "_MEIPASS", sys.executable)).resolve()
        # In PyInstaller 6 one-dir, _MEIPASS is already _internal.
        # Also consider the folder that contains the .exe itself.
        candidates = [meipass, meipass.parent, Path(sys.executable).resolve().parent]
        for cand in candidates:
            if (cand / "tools" / "ffmpeg" / "ffmpeg.exe").is_file():
                return cand
            if (cand / "_internal" / "tools" / "ffmpeg" / "ffmpeg.exe").is_file():
                return cand / "_internal"
        # Fall back to MEIPASS even if no ffmpeg was found there.
        return meipass
    return Path(__file__).resolve().parent.parent.parent


def _get_user_data_dir() -> Path:
    """Get persistent, user-writable data directory.

    V3-3 便携化：统一收敛到便携 cache 目录（AppData/cache/tools），
    不再写 %APPDATA%\\Quill 或项目根 .quill_data。
    """
    try:
        from quill.paths import cache_dir
        return cache_dir() / "tools"
    except Exception:
        if _is_frozen():
            base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
            return base / "Quill"
        return Path(__file__).parent.parent.parent / ".quill_data"


def get_ffmpeg_dir() -> Path:
    """Get the directory where ffmpeg should be stored.

    Priority:
    1. bundled tools/ffmpeg (inside PyInstaller bundle or project root)
    2. %APPDATA%/Quill/tools/ffmpeg (downloaded cache, source-mode dev)
    """
    bundle_dir = _get_bundle_dir()
    bundled = bundle_dir / "tools" / "ffmpeg"
    if bundled.exists():
        return bundled
    # Fallback: persistent / dev dir
    return _get_user_data_dir() / "tools" / "ffmpeg"


def get_ffmpeg_exe() -> str:
    """Find a working ffmpeg executable.

    Priority:
    1. Bundled tools/ffmpeg/ffmpeg.exe (frozen or source dev)
    2. Persistent user-data dir (downloaded / cached)
    3. imageio-ffmpeg (if installed)
    4. System PATH
    """
    # 1. Check bundled ffmpeg first
    bundle_dir = _get_bundle_dir()
    bundled = bundle_dir / "tools" / "ffmpeg" / "ffmpeg.exe"
    if bundled.exists():
        return str(bundled)

    # 2. Check persistent user-data dir
    user_ffmpeg = get_ffmpeg_dir() / "ffmpeg.exe"
    if user_ffmpeg.exists():
        return str(user_ffmpeg)

    # 3. Check imageio-ffmpeg (bundled in frozen mode)
    try:
        import imageio_ffmpeg
        candidate = imageio_ffmpeg.get_ffmpeg_exe()
        if os.path.isfile(candidate):
            # Ensure "ffmpeg.exe" exists in same directory (for whisper compat)
            ffmpeg_dir = os.path.dirname(candidate)
            ffmpeg_exe = os.path.join(ffmpeg_dir, "ffmpeg.exe")
            if not os.path.exists(ffmpeg_exe):
                import shutil as _shutil
                _shutil.copy2(candidate, ffmpeg_exe)
            return candidate
    except Exception:
        pass

    # 4. Check system PATH
    system_ffmpeg = shutil.which("ffmpeg")
    if system_ffmpeg:
        try:
            kwargs = {
                "capture_output": True,
                "text": True,
                "errors": "replace",
                "timeout": 10,
                "cwd": os.path.dirname(system_ffmpeg),
            }
            if sys.platform == "win32":
                kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
            result = subprocess.run(
                [system_ffmpeg, "-formats"], **kwargs
            )
            output = (result.stdout or "") + (result.stderr or "")
            if "wav" in output.lower():
                return system_ffmpeg
        except Exception:
            pass

    return ""


def download_ffmpeg() -> str:
    """Download a static ffmpeg build to the persistent tools/ffmpeg/ dir."""
    ffmpeg_dir = get_ffmpeg_dir()
    ffmpeg_exe = ffmpeg_dir / "ffmpeg.exe"

    if ffmpeg_exe.exists():
        return str(ffmpeg_exe)

    ffmpeg_dir.mkdir(parents=True, exist_ok=True)

    # URL for static ffmpeg build (gyan.dev essentials build)
    url = "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"
    zip_path = ffmpeg_dir / "ffmpeg.zip"

    try:
        print("  [SETUP] Downloading ffmpeg (one-time, ~30MB)...")
        urllib.request.urlretrieve(url, str(zip_path))
        print("  [SETUP] Download complete. Extracting...")

        with zipfile.ZipFile(str(zip_path), "r") as zf:
            zf.extractall(str(ffmpeg_dir))

        # Find ffmpeg.exe in extracted files
        zip_name = "ffmpeg-release-essentials"
        extracted_exe = ffmpeg_dir / zip_name / "bin" / "ffmpeg.exe"

        if extracted_exe.exists():
            shutil.move(str(extracted_exe), str(ffmpeg_exe))

            extracted_probe = ffmpeg_dir / zip_name / "bin" / "ffprobe.exe"
            if extracted_probe.exists():
                shutil.move(str(extracted_probe), str(ffmpeg_dir / "ffprobe.exe"))

            shutil.rmtree(str(ffmpeg_dir / zip_name), ignore_errors=True)
            zip_path.unlink()

            print("  [SETUP] ffmpeg installed successfully!")
            return str(ffmpeg_exe)
        else:
            for root, dirs, files in os.walk(str(ffmpeg_dir)):
                for f in files:
                    if f.lower() == "ffmpeg.exe":
                        found = Path(root) / f
                        shutil.move(str(found), str(ffmpeg_exe))
                        zip_path.unlink(missing_ok=True)
                        print("  [SETUP] ffmpeg installed successfully!")
                        return str(ffmpeg_exe)

            raise RuntimeError("ffmpeg.exe not found in downloaded archive")

    except Exception as e:
        print(f"  [SETUP] Failed to download ffmpeg: {e}")
        try:
            zip_path.unlink(missing_ok=True)
        except Exception:
            pass

        # Fallback: try imageio-ffmpeg (already bundled in frozen mode)
        try:
            import imageio_ffmpeg
            candidate = imageio_ffmpeg.get_ffmpeg_exe()
            if os.path.isfile(candidate):
                return candidate
        except Exception:
            pass

        return ""


def ensure_ffmpeg() -> str:
    """Ensure a working ffmpeg is available. Download if needed."""
    exe = get_ffmpeg_exe()
    if exe:
        return exe
    return download_ffmpeg()


# ---------------------------------------------------------------------------
# yt-dlp standalone exe download (for frozen users without system Python)
# ---------------------------------------------------------------------------

YT_DLP_DOWNLOAD_URL = (
    "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp.exe"
)


def get_ytdlp_dir() -> Path:
    """Get the directory where yt-dlp should be stored.

    Priority:
    1. bundled tools/ytdlp (inside PyInstaller bundle or project root)
    2. %APPDATA%/Quill/tools/ytdlp (downloaded cache)
    """
    bundle_dir = _get_bundle_dir()
    bundled = bundle_dir / "tools" / "ytdlp"
    if bundled.exists():
        return bundled
    return _get_user_data_dir() / "tools" / "ytdlp"


def get_ytdlp_exe() -> str:
    """Find a working yt-dlp executable.

    Priority:
    1. Bundled tools/ytdlp/yt-dlp.exe (frozen or source dev)
    2. Persistent user-data dir (downloaded / cached)
    3. System PATH
    """
    # 1. Check bundled yt-dlp first
    bundle_dir = _get_bundle_dir()
    bundled = bundle_dir / "tools" / "ytdlp" / "yt-dlp.exe"
    if bundled.exists():
        return str(bundled)

    # 2. Check persistent user-data dir
    user_ytdlp = get_ytdlp_dir() / "yt-dlp.exe"
    if user_ytdlp.exists():
        return str(user_ytdlp)

    # 3. Check system PATH
    system_ytdlp = shutil.which("yt-dlp")
    if system_ytdlp and os.path.isfile(system_ytdlp):
        return system_ytdlp

    return ""


def download_ytdlp() -> str:
    """Download yt-dlp standalone exe to persistent tools/ytdlp/ dir."""
    ytdlp_dir = get_ytdlp_dir()
    ytdlp_exe = ytdlp_dir / "yt-dlp.exe"

    if ytdlp_exe.exists():
        return str(ytdlp_exe)

    ytdlp_dir.mkdir(parents=True, exist_ok=True)

    try:
        print("  [SETUP] Downloading yt-dlp (one-time)...")
        urllib.request.urlretrieve(YT_DLP_DOWNLOAD_URL, str(ytdlp_exe))
        print("  [SETUP] yt-dlp downloaded successfully!")
        return str(ytdlp_exe)
    except Exception as e:
        print(f"  [SETUP] Failed to download yt-dlp: {e}")
        try:
            ytdlp_exe.unlink(missing_ok=True)
        except Exception:
            pass
        return ""


def ensure_ytdlp() -> str:
    """Ensure a working yt-dlp is available. Download if needed."""
    exe = get_ytdlp_exe()
    if exe:
        return exe
    return download_ytdlp()
