"""
Quill v0.3 便携版 —— 唯一路径中枢。

所有运行期写入必须经由本模块获取路径，禁止直接散落使用
`~/.`、`%APPDATA%`、`%TEMP%` 等系统位置。

三分原则（cache 与 data 分层，避免"清缓存误删数据"）：
  AppData/cache/  可随时删除：webengine / 模型 / hf / 下载残留（启动自动重建）
  AppData/logs/   运行日志（startup.log 等）
  AppData/data/   不可删除：quill_history.json、更新缓存
config.json 留在 app_root()（包根目录，用户可见可手改）。

frozen（PyInstaller onedir）时 app_root = Quill.exe 所在目录；
源码模式 app_root = 项目根。
"""
import json
import os
import shutil
import sys
from pathlib import Path

_APPDATA_SUBDIR = "AppData"


def app_root() -> Path:
    """应用根目录：frozen 时为 exe 所在目录（便携），源码模式为项目根。"""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent.parent


def _ensure(p: Path) -> Path:
    """确保目录存在（失败静默，由调用方处理写入异常）。"""
    try:
        p.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass
    return p


def cache_dir() -> Path:
    """AppData/cache —— 可随时删除，重启自动重建。"""
    return _ensure(app_root() / _APPDATA_SUBDIR / "cache")


def logs_dir() -> Path:
    """AppData/logs —— 运行日志。"""
    return _ensure(app_root() / _APPDATA_SUBDIR / "logs")


def data_dir() -> Path:
    """AppData/data —— 不可删除（历史记录、更新缓存）。"""
    return _ensure(app_root() / _APPDATA_SUBDIR / "data")


def models_cache_dir() -> Path:
    """whisper / faster-whisper 模型存放目录（cache/models）。"""
    return _ensure(cache_dir() / "models")


def webengine_dir() -> Path:
    """QtWebEngine persistentDataPath（cache/webengine）。"""
    return _ensure(cache_dir() / "webengine")


def update_cache_file() -> Path:
    """更新检查缓存文件（data/update_cache.json）。"""
    return data_dir() / "update_cache.json"


def lock_file() -> Path:
    """单实例锁文件（AppData/quill.lock）。"""
    return _ensure(app_root() / _APPDATA_SUBDIR) / "quill.lock"


# ---------------------------------------------------------------------------
# 环境变量收敛：防生态库（torch/transformers/whisper 生态）偷写 C 盘
# ---------------------------------------------------------------------------

def apply_portable_env() -> None:
    """设置 HF_HOME / TORCH_HOME 到 AppData/cache。
    必须在任何 torch / transformers / whisper 相关导入之前调用。"""
    os.environ.setdefault("HF_HOME", str(_ensure(cache_dir() / "hf")))
    os.environ.setdefault("TORCH_HOME", str(_ensure(cache_dir() / "torch")))
    os.environ.setdefault("XDG_CACHE_HOME", str(cache_dir()))


# ---------------------------------------------------------------------------
# 旧位置数据静默迁移（v0.2 → v0.3）
# 原则：只复制到新位置，绝不删除旧文件（不做破坏性迁移）。
# ---------------------------------------------------------------------------

def _copy_if_missing(src: Path, dst: Path) -> bool:
    """src 存在且 dst 不存在时复制，返回是否发生复制。"""
    try:
        if src.is_file() and not dst.exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            return True
    except Exception:
        pass
    return False


def migrate_legacy_data() -> list[str]:
    """检测旧位置数据并静默迁移到便携目录。返回迁移日志（供打点）。

    迁移项：
      ~/.quill_update_cache.json          → AppData/data/update_cache.json
      quill_history.json（旧位置）         → AppData/data/quill_history.json
      ~/.cache/whisper/*.pt（whisper 兜底）→ AppData/cache/models/
    """
    migrated: list[str] = []
    home = Path.home()

    # 1. 更新缓存
    legacy_update = home / ".quill_update_cache.json"
    if _copy_if_missing(legacy_update, update_cache_file()):
        migrated.append(f"update_cache: {legacy_update} -> {update_cache_file()}")

    # 2. 历史记录（v0.2 存在 exe/项目根目录下）
    legacy_history_candidates = [
        app_root() / "quill_history.json",
        Path(__file__).resolve().parent.parent.parent / "quill_history.json",
    ]
    for cand in legacy_history_candidates:
        if _copy_if_missing(cand, data_dir() / "quill_history.json"):
            migrated.append(f"history: {cand} -> {data_dir() / 'quill_history.json'}")
            break

    # 3. whisper 旧模型缓存（~/.cache/whisper/*.pt）
    legacy_whisper = home / ".cache" / "whisper"
    if legacy_whisper.is_dir():
        for pt in legacy_whisper.glob("*.pt"):
            if _copy_if_missing(pt, models_cache_dir() / pt.name):
                migrated.append(f"whisper model: {pt} -> {models_cache_dir() / pt.name}")

    return migrated
