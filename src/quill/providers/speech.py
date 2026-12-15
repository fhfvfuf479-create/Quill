"""
Speech Recognition Provider Abstraction
Supports multiple backends: SiliconFlow API, faster-whisper (CTranslate2), Local Whisper

v0.3 全内置：默认后端为 faster-whisper（small int8，随包内置，中文可用）；
原 openai-whisper (tiny.pt) 保留为可选回退。
"""

import os
import sys
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Optional

import requests


class BaseSpeechProvider(ABC):
    """Abstract base class for speech recognition providers"""

    @abstractmethod
    def transcribe(self, audio_path: Path) -> str:
        pass

    @abstractmethod
    def get_info(self) -> dict:
        pass


class SiliconFlowProvider(BaseSpeechProvider):
    """SiliconFlow Speech Recognition Provider"""

    API_URL = "https://api.siliconflow.cn/v1/audio/transcriptions"
    MODEL = "FunAudioLLM/SenseVoiceSmall"

    def __init__(self, api_key: str):
        self.api_key = api_key

    def transcribe(self, audio_path: Path) -> str:
        with open(audio_path, "rb") as audio_file:
            files = {
                "file": (audio_path.name, audio_file, "audio/mpeg"),
                "model": (None, self.MODEL),
            }
            headers = {"Authorization": f"Bearer {self.api_key}"}
            response = requests.post(self.API_URL, files=files, headers=headers, timeout=300)
            response.raise_for_status()
            return response.json().get("text", "")

    def get_info(self) -> dict:
        return {"name": "SiliconFlow", "model": self.MODEL, "type": "cloud", "cost": "free quota"}


class WhisperProvider(BaseSpeechProvider):
    """Local Whisper Speech Recognition Provider - uses bundled tiny model for speed."""

    BUNDLED_MODEL_SIZE = "tiny"

    def __init__(self, model_size: str = "", cache_dir: str = ""):
        self._model = None
        self._available = None  # None = unknown, True = available, False = not installed
        self.cache_dir = cache_dir
        # Always use tiny model - fastest startup, good enough for Chinese
        self.model_size = self.BUNDLED_MODEL_SIZE

    def is_available(self) -> bool:
        if self._available is None:
            try:
                import whisper  # noqa: F401
                self._available = True
            except ImportError:
                self._available = False
        return self._available

    @classmethod
    def get_bundled_model_path(cls) -> Optional[Path]:
        """Find the bundled tiny model file."""
        # Development layout: src/quill/models/tiny.pt
        bundled = Path(__file__).resolve().parent.parent / "models" / f"{cls.BUNDLED_MODEL_SIZE}.pt"
        if bundled.exists():
            return bundled

        # PyInstaller one-dir layouts: model is shipped under tools/models/
        if getattr(sys, "frozen", False):
            meipass = Path(getattr(sys, "_MEIPASS", sys.executable)).resolve()
            candidates = [
                meipass / "tools" / "models" / f"{cls.BUNDLED_MODEL_SIZE}.pt",
                meipass / "quill" / "models" / f"{cls.BUNDLED_MODEL_SIZE}.pt",
                meipass.parent / "tools" / "models" / f"{cls.BUNDLED_MODEL_SIZE}.pt",
                meipass.parent / "_internal" / "tools" / "models" / f"{cls.BUNDLED_MODEL_SIZE}.pt",
                Path(sys.executable).resolve().parent / "_internal" / "tools" / "models" / f"{cls.BUNDLED_MODEL_SIZE}.pt",
            ]
            for cand in candidates:
                if cand.is_file():
                    return cand
        return None

    def _get_model(self):
        if self._model is None:
            try:
                import whisper
            except ImportError:
                self._available = False
                raise ImportError("Whisper not installed. Run: pip install openai-whisper")

            # Priority: bundled model > custom cache > system cache
            bundled = self.get_bundled_model_path()
            if bundled:
                print(f"  [Whisper] 使用内置模型: {bundled}")
                self._model = whisper.load_model(str(bundled))
            else:
                # Fallback: download/load from cache
                # V3-3 便携化：默认缓存目录改为 AppData/cache/models
                # （原 ~/.cache/whisper，旧模型文件由 paths.migrate_legacy_data 静默迁移）
                if self.cache_dir:
                    cache = Path(self.cache_dir)
                else:
                    from quill.paths import models_cache_dir
                    cache = models_cache_dir()
                model_file = cache / f"{self.model_size}.pt"
                if model_file.exists():
                    print(f"  [Whisper] 加载缓存模型: {model_file}")
                else:
                    print(f"  [Whisper] 首次下载模型到: {cache}")
                self._model = whisper.load_model(self.model_size, download_root=str(cache))

            self._available = True
        return self._model

    def _ensure_ffmpeg_in_path(self):
        """Make sure ffmpeg is available in PATH for whisper's subprocess calls."""
        import shutil
        import subprocess

        existing = shutil.which("ffmpeg")
        if existing:
            try:
                result = subprocess.run([existing, "-formats"], capture_output=True, text=True, timeout=5)
                if "wav" in result.stdout.lower():
                    return
            except Exception:
                pass

        # Try imageio-ffmpeg
        try:
            import imageio_ffmpeg
            ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
            ffmpeg_dir = os.path.dirname(ffmpeg_exe)
            target = os.path.join(ffmpeg_dir, "ffmpeg.exe")
            if not os.path.exists(target) and os.path.isfile(ffmpeg_exe):
                import shutil as _shutil
                _shutil.copy2(ffmpeg_exe, target)
            current_path = os.environ.get("PATH", "")
            cleaned = [p for p in current_path.split(os.pathsep)
                      if "Trae" not in p and "trae" not in p.lower()]
            os.environ["PATH"] = ffmpeg_dir + os.pathsep + os.pathsep.join(cleaned)
            return
        except Exception:
            pass

        # Try our bundled ffmpeg
        try:
            from quill.ffmpeg_setup import get_ffmpeg_exe
            ffmpeg_exe = get_ffmpeg_exe()
            if ffmpeg_exe:
                ffmpeg_dir = os.path.dirname(ffmpeg_exe)
                current_path = os.environ.get("PATH", "")
                cleaned = [p for p in current_path.split(os.pathsep)
                          if "Trae" not in p and "trae" not in p.lower()]
                os.environ["PATH"] = ffmpeg_dir + os.pathsep + os.pathsep.join(cleaned)
        except Exception:
            pass

    def transcribe(self, audio_path: Path) -> str:
        if not self.is_available():
            print("  Whisper 未安装，跳过语音识别")
            return ""
        try:
            self._ensure_ffmpeg_in_path()
            audio_path = Path(audio_path) if isinstance(audio_path, str) else audio_path
            audio_size = audio_path.stat().st_size if audio_path.exists() else 0
            print(f"  Whisper 转录: 文件={audio_path.name} 大小={audio_size}字节")
            model = self._get_model()
            result = model.transcribe(
                str(audio_path),
                language="zh",
                beam_size=1,
                best_of=1,
                fp16=False,
                verbose=False
            )
            text = result.get("text", "")
            print(f"  Whisper 转录完成: {len(text)} 字符")
            if len(text) > 0:
                print(f"  预览: {text[:100]}...")
            return text
        except Exception as e:
            print(f"  Whisper 识别失败: {e}")
            import traceback
            traceback.print_exc()
            return ""

    def get_info(self) -> dict:
        return {
            "name": "Whisper (Local)",
            "model": f"whisper-{self.model_size}",
            "type": "local",
            "cost": "free",
            "bundled": self.get_bundled_model_path() is not None,
        }


class FasterWhisperProvider(BaseSpeechProvider):
    """Local faster-whisper (CTranslate2) provider — v0.3 全内置默认后端。

    模型：whisper-small int8（CTranslate2 格式目录，随发布包内置于
    tools/models/faster-whisper-small-int8/）。音频解码使用 PyAV（内置 libav），
    无需 ffmpeg 子进程，天然支持中文路径。medium/large 模型用户可自行放入
    AppData/cache/models/。
    """

    MODEL_NAME = "faster-whisper-small-int8"

    def __init__(self, model_size: str = "", cache_dir: str = ""):
        self._model = None
        self._available = None
        self.cache_dir = cache_dir
        self.model_size = self.MODEL_NAME  # 供 get_info / bridge 日志使用

    @classmethod
    def get_bundled_model_path(cls) -> Optional[Path]:
        """查找内置 int8 模型目录（以 model.bin 存在为准）。"""
        name = cls.MODEL_NAME
        candidates: list[Path] = []

        # 开发布局：项目根 tools/models/faster-whisper-small-int8
        project_root = Path(__file__).resolve().parent.parent.parent.parent
        candidates.append(project_root / "tools" / "models" / name)

        # PyInstaller onedir 布局
        if getattr(sys, "frozen", False):
            meipass = Path(getattr(sys, "_MEIPASS", sys.executable)).resolve()
            exe_dir = Path(sys.executable).resolve().parent
            candidates += [
                exe_dir / "_internal" / "tools" / "models" / name,
                exe_dir / "tools" / "models" / name,
                meipass / "tools" / "models" / name,
                meipass.parent / "tools" / "models" / name,
            ]

        for cand in candidates:
            if (cand / "model.bin").is_file():
                return cand
        return None

    def is_available(self) -> bool:
        if self._available is None:
            try:
                import faster_whisper  # noqa: F401
                self._available = True
            except ImportError:
                self._available = False
        return self._available

    def _get_model(self):
        if self._model is None:
            from faster_whisper import WhisperModel

            path = self.get_bundled_model_path()
            if path:
                print(f"  [faster-whisper] 使用内置模型: {path}")
                self._model = WhisperModel(str(path), device="cpu", compute_type="int8")
            else:
                # 用户自行放置的模型目录（AppData/cache/models/faster-whisper-small-int8）
                from quill.paths import models_cache_dir
                local = models_cache_dir() / self.MODEL_NAME
                if (local / "model.bin").is_file():
                    print(f"  [faster-whisper] 使用本地模型: {local}")
                    self._model = WhisperModel(str(local), device="cpu", compute_type="int8")
                else:
                    # 仅开发者场景：按名称从 HuggingFace 加载（会联网下载）
                    print("  [faster-whisper] 内置模型缺失，尝试从 HuggingFace 加载 small（需联网）")
                    self._model = WhisperModel("small", device="cpu", compute_type="int8")
        return self._model

    def transcribe(self, audio_path: Path) -> str:
        if not self.is_available():
            print("  faster-whisper 未安装，跳过语音识别")
            return ""
        try:
            audio_path = Path(audio_path) if isinstance(audio_path, str) else audio_path
            audio_size = audio_path.stat().st_size if audio_path.exists() else 0
            print(f"  faster-whisper 转录: 文件={audio_path.name} 大小={audio_size}字节")
            model = self._get_model()
            segments, info = model.transcribe(
                str(audio_path),
                language="zh",
                beam_size=1,
                vad_filter=True,
            )
            text = "".join(seg.text for seg in segments).strip()
            print(f"  faster-whisper 转录完成: {len(text)} 字符 (lang={info.language})")
            if len(text) > 0:
                print(f"  预览: {text[:100]}...")
            return text
        except Exception as e:
            print(f"  faster-whisper 识别失败: {e}")
            import traceback
            traceback.print_exc()
            return ""

    def get_info(self) -> dict:
        return {
            "name": "faster-whisper (Local)",
            "model": "whisper-small int8 (CTranslate2)",
            "type": "local",
            "cost": "free",
            "bundled": self.get_bundled_model_path() is not None,
        }


class SpeechProviderFactory:
    """Factory for creating speech recognition providers"""

    @staticmethod
    def create(provider_type: str, **kwargs) -> BaseSpeechProvider:
        ptype = provider_type.lower()
        if ptype == "siliconflow":
            api_key = kwargs.get("api_key") or os.getenv("SILICONFLOW_API_KEY")
            if not api_key:
                raise ValueError("SiliconFlow API key required")
            return SiliconFlowProvider(api_key)
        elif ptype in ("whisper", "faster-whisper"):
            # v0.3 全内置：本地语音识别优先 faster-whisper（随包内置），
            # 不可用时回退原 openai-whisper（旧配置 speech_provider="whisper" 无需改动）。
            fw = FasterWhisperProvider()
            if fw.is_available():
                return fw
            return WhisperProvider()
        else:
            raise ValueError(f"Unknown provider: {provider_type}")