# Changelog

本文件记录 Quill 项目的版本变更历史。

格式基于 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，版本号遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

## [0.3.0] - 2026-09-07

### 新增

- **便携版定位**：发布包解压即用，FFmpeg / yt-dlp / faster-whisper small int8 模型全部内置，运行全程零下载、零联网依赖（LLM API 调用除外，为用户自配的可选项）
- **路径中枢 `paths.py`**：统一提供 `app_root()` / `cache_dir()` / `data_dir()` / `logs_dir()` 等，frozen 模式基于 exe 所在目录；旧位置数据（`~/.quill_update_cache.json`、`~/.cache/whisper` 等）静默迁移，不做破坏性删除
- **便携目录**：所有写入收敛到 exe 同目录 `AppData/`（cache / logs / data 三分），不再污染 `%APPDATA%`、用户主目录与 `%TEMP%`；WebEngine `persistentDataPath` 指向 `AppData/cache/webengine`；`HF_HOME` / `TORCH_HOME` 重定向
- **单实例锁**：QLockFile（`AppData/quill.lock`），双开拦截并提示
- **启动打点**：splash 出现 / 主窗口创建 / 页面加载完成 / 窗口可见的毫秒级时间戳写入 `AppData/logs/startup.log`
- **faster-whisper 语音引擎**：`providers/speech.py` 新增 `FasterWhisperProvider`（CTranslate2，PyAV 解码音频），内置 small int8 模型，中文可用；原 openai-whisper 保留为可选回退
- **`build-v3.bat`**：v0.3 便携版一键打包脚本（onedir + QtWebEngine locales/devtools 资源裁剪 + 产出发布 zip）

### 变更

- **启动提速（时序重排）**：ffmpeg 探测移至后台线程（提取前带超时等待兜底）；MainWindow 与 splash 并行创建、前端预加载；env_check 移到窗口显示后异步执行，消除"动画结束 → 主窗口出现"的数秒空窗
- **onedir 取代 onefile**：不再向 `%TEMP%` 解压，启动更快、更符合便携定位
- **env_check 精简**：删除系统 Python / 本机依赖检测，改为纯本地完整性自检（ffmpeg / yt-dlp / 模型文件存在且可执行），异常时启动后提示而非启动前拦截
- **quill.spec 重写**：onedir 布局；datas 收录 frontend/dist + tools/ffmpeg + tools/ytdlp + faster-whisper 模型；excludes torch / openai-whisper / transformers 等重型依赖；hiddenimports 修正为实际模块
- **缓存与临时目录便携化**：抖音适配器临时目录 → `AppData/cache/tmp`；ffmpeg / yt-dlp 工具缓存 → `AppData/cache/tools`；whisper 模型缓存 → `AppData/cache/models`；CLI 历史文件 → `AppData/data/`
- **配置并发安全**：auto_fix 不再与用户操作并发写 config，改为提示而非自动修复
- pyproject 版本号升至 0.3.0，依赖新增 `faster-whisper>=1.0.0`

### 修复

- **loadFinished 竞态双保险**：连接信号后立即检查 `isLoading()` + 4 秒超时强制显示，防僵尸窗口
- **跳过动画不白屏**：点击跳过只结束动画，窗口仍等待页面加载完成
- **跨线程 UI 崩溃**：工作线程的 env_check 弹窗一律经信号回主线程创建

### 已知问题

- 全内置带来体积代价：发布 zip ~535 MB（体积表见 README）
- exe 未做代码签名，SmartScreen 首次运行需"更多信息 → 仍要运行"
- B站字幕获取需要用户手动配置 SESSDATA cookie
- 测试覆盖率不足

## [0.2.0] - 2026-08-11

### 新增

- **知识图谱**：可视化笔记关联和标签网络
- **批量提取**：支持多个 URL 批量处理
- **笔记回收站**：删除的笔记可恢复
- **环境检测对话框**：启动时自动检测依赖，原生 Qt 弹窗显示结果
- **启动画面**：带进度条的 Splash 窗口
- **系统托盘**：最小化到托盘，后台运行
- **路径查找统一**：新增 `_get_bundle_dir()` 函数，统一管理 bundle 资源路径查找逻辑
- **Whisper 模型内置**：将 tiny.pt（72MB）打包到应用中，无需联网下载
- **FFmpeg / yt-dlp 内置**：打包时自动包含静态二进制，开箱即用

### 变更

- **项目结构重构**：从 `src/` 扁平结构迁移到 `src/quill/` 包结构
- **前端升级**：React 18 + TypeScript + Tailwind CSS + Framer Motion
- **前后端通信**：统一使用 QWebChannel Bridge 模式
- **配置管理**：新增 `display`、`export`、`extraction` 配置分区
- **PyInstaller 配置**：quill.spec 增加 Whisper hiddenimports 和模型文件 datas

### 修复

- **FFmpeg 检测失败**：修复 GUI 进程中 subprocess 调用 ffmpeg 时缺少 `CREATE_NO_WINDOW` 和 `cwd` 导致检测失败的问题（涉及 `env_check.py`、`app.py`、`ffmpeg_setup.py`）
- **Whisper 模型找不到**：frozen 模式下从 5 个候选路径查找 `tiny.pt`，确保打包后能正确定位
- **环境检测异常信息缺失**：FFmpeg 检测失败时显示具体异常类型

### 已知问题

- Whisper `tiny` 模型中文识别准确率有限，可升级为 `base` 或 `small`（体积增大）
- B站字幕获取需要用户手动配置 SESSDATA cookie
- 测试覆盖率不足（估计 < 30%）

## [0.1.0] - 2026-07-20

### 初始发布

- **多平台内容提取**：支持抖音、B站、网页文章
- **AI 摘要生成**：DeepSeek API 提取关键观点、金句、标签、待办事项
- **语音识别**：本地 Whisper 模型，免费识别视频语音
- **Obsidian 集成**：自动保存为 Markdown 笔记
- **基础笔记管理**：创建、编辑、删除、搜索
- **配置管理**：GUI 设置页面
- **PyQt6 桌面应用**：无边框窗口、自定义标题栏
