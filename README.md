# Quill v0.3.0 便携版

> 从视频和文章中提取知识，生成结构化笔记并导出到 Obsidian

**开箱即用**：FFmpeg、yt-dlp、Whisper 语音识别模型已全部内置，解压即用，运行全程零下载、零联网依赖（AI 摘要需自配 LLM API，为可选功能）。

---

## 快速开始

1. 将 `Quill-v0.3.0-portable.zip` 解压到**任意目录**（支持中文路径，如 `D:\软件\Quill\`）
2. 双击 `Quill.exe` 运行
3. （可选）编辑同目录的 `config.json`，填入 DeepSeek API Key 以启用 AI 摘要

> 无需安装 Python，无需联网下载任何组件。卸载 = 直接删除解压出的文件夹。

### SmartScreen 安全提示（重要）

本程序的 exe **未做代码签名**，首次运行时 Windows SmartScreen 可能弹出蓝色拦截框：

```
Windows 已保护你的电脑
Microsoft Defender SmartScreen 阻止了无法识别的应用启动...
```

**处理方式**：

1. 点击提示框中的 **`更多信息`**
2. 出现 **`仍要运行`** 按钮后点击它即可正常启动

> 这是无签名 exe 的正常现象，与程序本身是否安全无关。若你的杀毒软件误报，可将 Quill 所在目录加入白名单。

---

## 便携目录说明

所有数据都写入 exe 所在目录，**放在 D 盘、E 盘或 U 盘行为完全一致**，不会向 `%APPDATA%`、`C:\Users\...` 等系统位置写入任何文件。

```
Quill/                        ← 解压后的整个文件夹
├── Quill.exe                 ← 双击运行
├── config.json               ← 用户配置（可手改：API Key、导出路径等）
├── README.md / LICENSE
├── AppData/                  ← 应用运行数据
│   ├── cache/                ← 【可随时删】缓存：webengine / 语音模型 / hf / 下载残留
│   ├── logs/                 ← 运行日志（startup.log 等，排查问题用）
│   └── data/                 ← 【不可删】用户数据：quill_history.json（历史记录）、更新缓存
└── _internal/                ← 程序依赖（勿动）：Python 运行时、Qt、ffmpeg、yt-dlp、模型
```

### cache 与 data 的分层原则

| 目录 | 性质 | 说明 |
|------|------|------|
| `AppData/cache/` | **可随时删除** | 删除后重启自动重建（内置模型位于 `_internal`，不受影响） |
| `AppData/logs/` | 可删除 | 仅日志 |
| `AppData/data/` | **不可删除** | 删除会**丢失全部历史记录**（暂无云端备份） |

**卸载**：删除整个 Quill 文件夹即可，不留注册表残留、不留系统垃圾。

**单实例**：程序使用文件锁防止双开，重复启动会提示"Quill 已在运行"。

---

## 体积表

全内置的代价是体积，实测数据如下（Win x64）：

| 项目 | 体积 | 说明 |
|------|------|------|
| 发布 zip | ~535 MB | 下载体积 |
| 解压后总占用 | ~1.05 GB | 硬盘占用 |
| └ PyQt6 / QtWebEngine | ~362 MB | 桌面壳 + 内嵌浏览器内核 |
| └ Whisper small int8 模型 | ~248 MB | 语音识别（faster-whisper / CTranslate2 int8 量化，中英文可用） |
| └ FFmpeg | ~87 MB | 音频提取 |
| └ yt-dlp | ~17 MB | 多平台视频下载 |
| └ CTranslate2 + onnxruntime | ~98 MB | 本地推理运行时 |
| └ SciPy / scikit-learn | ~78 MB | 知识图谱功能依赖 |
| └ Python 运行时及其他依赖 | ~其余 | Python 3.14 + 各类库 |

> 语音模型默认内置 **small int8**（体积/精度平衡，中文可用）。如需更高精度，可自行下载
> faster-whisper 的 medium/large 模型放入 `AppData/cache/models/` 后在设置中切换。

---

## 配置说明

编辑解压目录下的 `config.json`（也可在应用"设置"页修改）：

| 配置项 | 说明 |
|--------|------|
| `providers` / `active_provider_id` | LLM 供应商（DeepSeek / 任意 OpenAI 兼容接口），填入 `api_key` 后即可用 AI 摘要 |
| `speech_provider` | `whisper` = 本地离线识别（默认，零联网）；也可切换在线语音接口 |
| `whisper_model` | 默认 `small`（对应内置模型） |
| `notes_save_path` | 笔记导出目录（如 Obsidian Vault 路径） |
| `bilibili_sessdata` | 可选，B站高清视频提取用 |

> AI 摘要功能需要调用 LLM API（联网），这是唯一的可选联网依赖；不配置时提取的原文转录仍完整可用。

---

## v0.3 相比 v0.2 的主要变化

- **启动提速**：splash 动画与主窗口/页面加载并行，消除动画结束后的空窗；环境检测移到窗口显示后异步执行
- **便携目录**：全部写入收敛到 exe 同目录的 `AppData/`（cache / logs / data 三分），不再污染 `%APPDATA%` 与用户主目录
- **全内置零下载**：ffmpeg / yt-dlp / faster-whisper small int8 全部打进包，断网首启零下载零报错
- **onedir 取代 onefile**：不再向 `%TEMP%` 解压，启动更快、更符合便携定位
- **单实例锁**：防止双开导致的数据竞争
- **旧数据静默迁移**：首次启动自动将 v0.2 的历史记录 / 更新缓存 / whisper 旧模型迁移到新位置（只复制、不删除旧文件）

---

## 常见问题

**Q：首次启动比后续启动慢？**
A：首次启动 QtWebEngine 需要初始化 `AppData/cache/webengine`，属正常现象。

**Q：双击后没有反应？**
A：检查是否被杀毒软件拦截；查看 `AppData/logs/` 下日志；确认解压路径有写权限（避免 `C:\Program Files\` 等受保护目录）。

**Q：放在中文路径下有问题吗？**
A：没有，已全流程实测支持中文与空格路径。

**Q：断网能用吗？**
A：能。视频下载、音频转录全部本地完成，零联网依赖；仅 AI 摘要需要联网调用 API。

**Q：误删了 `AppData/data/`？**
A：历史记录会丢失，暂无恢复手段。`cache/` 可放心删，`data/` 请勿删。

---

## 许可

[MIT License](LICENSE)
