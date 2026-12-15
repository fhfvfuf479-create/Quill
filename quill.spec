# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller spec for Quill v0.3.0 (portable, all-bundled).

- onedir 布局（禁用 onefile，消除 %TEMP% 解压）
- datas: frontend/dist + tools/ffmpeg + tools/ytdlp + tools/models/faster-whisper-small-int8
- excludes: torch / openai-whisper / transformers 等重型依赖
  （语音识别运行时 = faster-whisper/CTranslate2，随包内置）

Build with:
  pyinstaller quill.spec --clean --noconfirm
"""

import os
from pathlib import Path

from PyInstaller.utils.hooks import collect_all

PROJECT_ROOT = Path(os.getcwd())
SRC_DIR = PROJECT_ROOT / 'src'
FRONTEND_DIST = PROJECT_ROOT / 'frontend' / 'dist'
TOOLS_DIR = PROJECT_ROOT / 'tools'

block_cipher = None

# ---------------------------------------------------------------- datas ----
_datas = [
    # --- 前端构建产物 ---
    (str(FRONTEND_DIST / 'index.html'), 'frontend/dist'),
    (str(FRONTEND_DIST / 'qwebchannel.js'), 'frontend/dist'),
    (str(FRONTEND_DIST / 'assets'), 'frontend/dist/assets'),
]

# --- 外部工具（FFmpeg / yt-dlp 独立 exe）---
if (TOOLS_DIR / 'ffmpeg' / 'ffmpeg.exe').exists():
    _datas.append((str(TOOLS_DIR / 'ffmpeg' / 'ffmpeg.exe'), 'tools/ffmpeg'))
    ffprobe = TOOLS_DIR / 'ffmpeg' / 'ffprobe.exe'
    if ffprobe.exists():
        _datas.append((str(ffprobe), 'tools/ffmpeg'))
else:
    raise SystemExit('tools/ffmpeg/ffmpeg.exe 不存在：请先运行 build-v3.bat 的 tools 准备步骤')

if (TOOLS_DIR / 'ytdlp' / 'yt-dlp.exe').exists():
    _datas.append((str(TOOLS_DIR / 'ytdlp' / 'yt-dlp.exe'), 'tools/ytdlp'))
else:
    raise SystemExit('tools/ytdlp/yt-dlp.exe 不存在：请先运行 build-v3.bat 的 tools 准备步骤')

# --- 内置 faster-whisper small int8 模型（整目录）---
FW_MODEL_DIR = TOOLS_DIR / 'models' / 'faster-whisper-small-int8'
if (FW_MODEL_DIR / 'model.bin').exists():
    for f in FW_MODEL_DIR.iterdir():
        if f.is_file():
            _datas.append((str(f), 'tools/models/faster-whisper-small-int8'))
else:
    raise SystemExit('tools/models/faster-whisper-small-int8/model.bin 不存在：请先转换模型')

# --- faster-whisper / ctranslate2 / av(PyAV) / onnxruntime 运行时资源 ---
for pkg in ('faster_whisper', 'ctranslate2', 'av', 'onnxruntime'):
    d, b, h = collect_all(pkg)
    _datas += d

a = Analysis(
    [str(SRC_DIR / 'quill' / 'app.py')],
    pathex=[str(SRC_DIR), str(PROJECT_ROOT)],
    binaries=[],
    datas=_datas,
    hiddenimports=[
        # --- Qt ---
        'PyQt6.QtWebEngineWidgets',
        'PyQt6.QtWebEngineCore',
        'PyQt6.QtWebChannel',
        'PyQt6.QtWidgets',
        'PyQt6.QtCore',
        'PyQt6.QtGui',
        # --- quill 实际模块（v0.2 spec 中的 quill.storage 等已不存在，已修正）---
        'quill.app',
        'quill.paths',
        'quill.bridge',
        'quill.splash',
        'quill.env_check',
        'quill.env_dialog',
        'quill.config',
        'quill.models',
        'quill.store',
        'quill.extractor',
        'quill.batch',
        'quill.utils',
        'quill.adapters',
        'quill.adapters.base',
        'quill.adapters.article',
        'quill.adapters.bilibili',
        'quill.adapters.douyin',
        'quill.adapters.registry',
        'quill.knowledge',
        'quill.knowledge.graph',
        'quill.knowledge.notes',
        'quill.knowledge.search',
        'quill.knowledge.tags',
        'quill.templates',
        'quill.templates.renderer',
        'quill.providers',
        'quill.providers.base',
        'quill.providers.deepseek',
        'quill.providers.factory',
        'quill.providers.speech',
        # --- 本地语音识别（v0.3 默认后端）---
        'faster_whisper',
        'faster_whisper.audio',
        'faster_whisper.core',
        'faster_whisper.feature_extractor',
        'faster_whisper.tokenizer',
        'faster_whisper.transcribe',
        'faster_whisper.vad',
        'faster_whisper.utils',
        'ctranslate2',
        'av',
        'onnxruntime',
        # 知识图谱（knowledge/graph.py 函数内 import，显式声明确保进包）
        'sklearn.feature_extraction.text',
        'sklearn.metrics.pairwise',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # v0.3 全内置：openai-whisper/torch 不进包（语音运行时为 faster-whisper）
        # 注意：sklearn(scipy) 被知识图谱功能使用，必须保留
        'torch', 'torchvision', 'torchaudio',
        'whisper', 'transformers', 'tiktoken',
        'imageio_ffmpeg',   # wheel 内含重复 ffmpeg.exe（83MB），frozen 用 tools/ffmpeg
        'hf_xet',           # HF xet 下载加速器，离线加载用不到
        'matplotlib', 'PIL._tkinter_finder',
        'IPython', 'jupyter', 'notebook',
        'pandas', 'tensorflow', 'tensorboard', 'keras',
        'sympy', 'plotly', 'bokeh',
        'tornado', 'nose', 'pytest',
        'black', 'mypy', 'pylint',
        'sphinx', 'docutils',
        'numba', 'llvmlite',
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,   # onedir：依赖放 _internal，禁用 onefile
    name='Quill',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,        # 无黑色命令行窗口
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='Quill',
)
