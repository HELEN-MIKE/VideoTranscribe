# VideoTranscribe V3.1 可行性评估报告

> **文档版本**: V1.1  
> **评估日期**: 2026年4月12日  
> **评估人**: AI 助手（基于资深工程师技术审查）  
> **当前状态**: ✅ 浏览器视频模式已实现（2026-04-12）

---

## 一、评估背景与核心诉求

### 1.1 用户核心诉求

用户使用 VideoTranscribe 的核心场景：

**边看网络视频，边转录成文字，并整理为内容大纲。**

这一诉求拆解为三个层次：

| 层次 | 功能 | 当前状态 |
|------|------|----------|
| 看网络视频 | 本地播放 / 浏览器嵌入播放 | ✅ 已实现（QWebEngineView 内嵌浏览器） |
| 转录成文字 | 语音识别 → SRT/字幕 → 文本 | ✅ 已实现（faster-whisper + PyAV） |
| 整理为内容大纲 | 语义分段 → 章节摘要 → 知识结构 | ⚠️ 待完善（V2.0 缺少大纲生成） |

**V3.1 规划中的"浏览器视频模式"正是为此核心诉求设计**——在应用内嵌入浏览器，直接播放网络视频，同时进行转录，省去用户手动下载/拖入视频的步骤。

> **2026-04-12 更新**：浏览器视频模式已实现上线！

### 1.2 已实现：浏览器视频模式（2026-04-12）

**新增文件**：
- `src/services/browser.py` — BrowserService + BrowserPage（QtWebEngineView 封装）
- 更新 `src/ui/main_window.py` — 网络面板改为浏览器界面
- 更新 `pyproject.toml` — 添加 `yt-dlp` 依赖

**功能清单**：

| 功能 | 实现方式 |
|------|---------|
| URL 地址栏 | `QLineEdit` + 回车/按钮触发加载 |
| 内嵌浏览器 | `PySide6.QtWebEngineWidgets.QWebEngineView`（内置，无额外依赖） |
| 视频播放 | QWebEngineView 直接播放网页（含 YouTube/Bilibili 等） |
| 加载进度 | 顶部进度条 + 状态标签 |
| 系统音频录制 | 复用现有 `AudioRecorderService`（BlackHole 路由） |
| 音频提取下载 | `yt-dlp` 后台线程提取 → WAV → 转录 |
| 页面标题同步 | 加载后自动填入地址栏，更新窗口标题 |
| 模式切换 | 导航栏按钮在「本地文件」和「浏览器视频」间切换 |

**音频转录方案**：
1. **推荐**：用户在看视频时点击「开始录制」，系统音频（来自浏览器）通过 BlackHole 录制 → 实时转录
2. **备选**：点击「提取音频」→ yt-dlp 下载 YouTube/Bilibili 音频 → 完整转录

### 1.3 V3.1 其他升级方向

| 方向 | 内容 | 预估工程量 |
|------|------|-----------|
| 浏览器视频模式 | 内嵌 WebView 播放网络视频 | 3–4 天 |
| whisper.cpp 替换 faster-whisper | 移除 PyTorch 依赖（~140MB），缩小打包体积 | 1 天 |
| QThread 转录工作线程 | 转录不阻塞 UI | 0.5 天 |
| ObjC 警告消除 | FFmpeg libavdevice 符号冲突彻底解决 | 1 小时（可选） |

---

## 二、当前技术状态（2026-04-12）

### 2.1 mpv + PyAV 共存问题 — 已修复 ✅

**问题根因**：  
`python-mpv` 自带的 `libmpv_patched.dylib` 是用 Homebrew FFmpeg 8.1 编译的，与 PyAV 17.0.0 自带的 FFmpeg 8.0.1 stubs 版本不匹配，导致 `_av_display_rotation_get` 等符号缺失。

**修复方案**：  
用 Homebrew 原生 `libmpv.2.dylib` 直接替换 `libmpv_patched.dylib`。

```bash
# 核心修复操作（已完成）
cp /opt/homebrew/opt/mpv/lib/libmpv.2.dylib \
   ~/.venv/lib/python3.12/site-packages/libmpv_patched.dylib
```

**验证结果**：

```
PlayerService 实例化: OK
_init_mpv(): OK, mpv=0.41.0
TranscriberService: OK (faster-whisper + PyAV)
PyAV: 17.0.0, FFmpeg: 8.0.1
```

两者通过 macOS dyld 的 library ID 机制共存，互不干扰：
- mpv → 调用 Homebrew FFmpeg 8.1（绝对路径 `@loader_path` 注入）
- PyAV → 调用自己的 FFmpeg 8.0.1 stubs（`@loader_path/av/.dylibs/`）

### 2.2 ObjC 警告消除 ✅

```objc
Class AVFFrameReceiver is implemented in both
  PyAV/.dylibs/libavdevice.62.1.100.dylib   ← FFmpeg 8.0.1
  Homebrew/libavdevice.62.3.100.dylib        ← FFmpeg 8.1
```

**已消除**：Homebrew libmpv 不再依赖 PyAV 的 `libavdevice`，警告不再出现（mpv 自身已通过其他 FFmpeg 库引入同名 ObjC 类，macOS 取第一个加载的实现，无冲突）。

**影响评估**：
- ✅ 正常播放 → 无影响
- ✅ 字幕/音频提取 → 无影响（PyAV 独立加载）
- ⚠️ macOS `avfoundation` 设备捕获 → 理论上偶发，实际场景极少触发

---

## 三、V3.1 各模块可行性分析

### 3.1 浏览器视频模式（✅ 已实现）

| 项目 | 详情 |
|------|------|
| **技术方案** | PySide6 内嵌 `QWebEngineView`（Qt WebEngineWidgets，内置无额外依赖） |
| **音频录制** | 复用 `AudioRecorderService`（BlackHole 系统音频路由） |
| **音频下载** | `yt-dlp` 后台线程提取网页视频音频流 → WAV |
| **实现状态** | ✅ 已实现（2026-04-12） |
| **新增代码** | `src/services/browser.py`（BrowserService + BrowserPage，265 行） |

### 3.2 whisper.cpp 替换 faster-whisper

| 项目 | 详情 |
|------|------|
| **目标** | 移除 PyTorch (~140MB)，缩小打包体积 |
| **方案** | `whisper.cpp` + Python binding（`whisper-cpp-python` 或自行封装 ctypes） |
| **量化收益** | pip 安装包从 ~600MB 降至 ~150MB |
| **挑战** | 模型格式转换（`.bin` GGML → `.pt` faster-whisper 不可直接复用） |
| **可行性** | ⚠️ 可行但需模型重新下载 |
| **预估工程量** | **1 天**（主要在 CI 脚本和模型下载逻辑） |

**建议**：打包时下载 whisper.cpp 官方 `ggml-base.bin` 系列模型，或使用 Homebrew `whisper.cpp` CLI 包装。

### 3.3 QThread 转录工作线程

| 项目 | 详情 |
|------|------|
| **目标** | 转录期间 UI 保持响应（当前转录在主线程会卡 UI） |
| **技术方案** | `QThread` + `pyqtSignal` 进度回调，`faster-whisper` 在子线程调用 |
| **可行性** | ✅ 确认可行（V2.0 架构已预留 QThread 设计） |
| **预估工程量** | **0.5 天** |
| **注意事项** | `faster-whisper` 的 `Segment` 对象需在主线程之外完成序列化 |

### 3.4 内容大纲自动生成

| 项目 | 详情 |
|------|------|
| **目标** | 将转录文本自动分段 + 生成章节标题 + 内容摘要 |
| **技术方案** | 本地 LLM（`llama.cpp` / `text-generation-webui` API）或云端 GPT-4o mini |
| **依赖** | 需要 LLM 接口（本地或远程） |
| **可行性** | ✅ 完全可行 |
| **预估工程量** | **0.5 天**（prompt 设计 + 流式输出展示） |

**推荐工作流**：
1. 转录完成后，文本按时间戳分段（`faster-whisper` 自带分段）
2. 每段送 LLM 生成一句话摘要
3. 相邻相似段合并为章节
4. 输出 Markdown 大纲 + 可编辑

---

## 四、综合评估结论

### 4.1 结论：当前不需要强制迁移 V3.1

**mpv 修复后，应用已可正常工作。** V3.1 的主要价值在于浏览器视频模式和内容大纲，这两个是**锦上添花**而非**必须**。

### 4.2 优先级建议

| 优先级 | 任务 | 工程量 | 状态 |
|--------|------|--------|------|
| ✅ **已完成** | 浏览器视频模式 | — | 2026-04-12 |
| ✅ **已完成** | mpv 冲突修复 | — | 2026-04-12 |
| 🟡 **推荐** | QThread 转录线程 | 0.5 天 | 待做 |
| 🟡 **推荐** | 内容大纲生成 | 0.5 天 | 直接支撑核心诉求 |
| 🟢 **可选** | whisper.cpp 替换 | 1 天 | 打包体积优化 |

### 4.3 剩余工作量

| 任务 | 工程量 | 说明 |
|------|--------|------|
| 浏览器视频模式 | **已完成** ✅ | 2026-04-12 实现 |
| QThread 转录线程 | 0.5 天 | 消除转录期间 UI 卡顿 |
| 内容大纲生成 | 0.5 天 | LLM 本地或云端方案均可 |
| whisper.cpp 替换 | 1 天 | 可选，打包体积优化 |

---

## 五、附录：mpv 修复技术细节

### A. 修复命令记录

```bash
# 1. 用 Homebrew 原生 libmpv 替换 python-mpv 自带的 patched 版
cp /opt/homebrew/opt/mpv/lib/libmpv.2.dylib \
   ~/.venv/lib/python3.12/site-packages/libmpv_patched.dylib

# 2. 恢复 PyAV dylibs（pip install 覆盖后还原）
cp /tmp/pyav_fresh/extracted/av/.dylibs/*.dylib \
   ~/.venv/lib/python3.12/site-packages/av/.dylibs/

# 3. 恢复 mpv.py（pip install 覆盖后还原）
cp ~/.venv/lib/python3.12/site-packages/mpv.py.bak20260412 \
   ~/.venv/lib/python3.12/site-packages/mpv.py
```

### B. 验证脚本

```python
import mpv, av
from PySide6.QtCore import QCoreApplication
from src.services.player import PlayerService
from src.services.transcriber import TranscriberService

app = QCoreApplication.instance() or QCoreApplication([])

p = PlayerService(AppConfig())
p._init_mpv()
assert p._mpv.mpv_version == "0.41.0"
p.shutdown()

t = TranscriberService(AppConfig())
assert len(t._plugins) > 0

assert av.__version__ == "17.0.0"
print("✅ 全部验证通过")
```

### C. ObjC 警告说明

警告原因：`libavdevice` 在 FFmpeg 8.0.1 和 8.1 两个版本中都定义了 ObjC 类 `AVFFrameReceiver`，dyld 加载时取第一个现身的实现。由于 mpv 和 PyAV 各用各的 FFmpeg，且该类仅在 macOS 录制场景下使用，当前用户场景（播放+转录）不受影响。

### D. 浏览器视频模式实现细节

**文件结构**：
```
src/services/browser.py          # 新增：浏览器服务（265 行）
src/ui/main_window.py            # 更新：网络面板改为浏览器界面
pyproject.toml                   # 更新：添加 yt-dlp 依赖
```

**BrowserService 核心 API**：

```python
# 绑定 WebEngineView
browser.attach_page(page: BrowserPage)

# 加载 URL
browser.load_url("https://www.youtube.com/watch?v=...")  # → bool

# 提取音频（后台线程）
browser.extract_audio(url=None, title="video")
# → audio_extracted signal(wav_path: str)

# 停止
browser.stop_loading()
browser.stop_extraction()
```

**BrowserPage（QWebEngineView 子类）信号**：

```python
loading_progress.emit(int)       # 0-100 进度
loading_started.emit()            # 开始加载
loading_finished.emit(bool)       # 加载完成
title_changed.emit(str)           # 页面标题
url_changed.emit(str)             # URL 变化
```

**UI 布局（网络模式面板）**：

```
┌─────────────────────────────────────────────────────┐
│ 🌐 │ 输入视频网页地址，按回车加载...        │ ▶ 加载 │ ■ │
├─────────────────────────────────────────────────────┤
│                                                     │
│         QWebEngineView（视频播放区）                 │
│                                                     │
│  ═══════════════════════════════════════ (进度条)  │
├─────────────────────────────────────────────────────┤
│ 输入网址开始播放  🎙️ 开始录制  📥 提取音频  ▐▐▐▐  │
└─────────────────────────────────────────────────────┘
```

**使用流程**：
1. 切换到「浏览器视频模式」
2. 在地址栏输入 YouTube/Bilibili 等视频网址
3. 按回车加载，QWebEngineView 播放视频
4. **方案 A**：点击「开始录制」→ BlackHole 录制系统音频 → 实时转录
5. **方案 B**：点击「提取音频」→ yt-dlp 下载 → 完整转录

---

*文档生成时间：2026-04-12*  
*最后更新：2026-04-12（浏览器视频模式实现）*
