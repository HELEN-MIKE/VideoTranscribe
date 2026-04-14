# VideoTranscribe

**开源、轻量级、隐私优先的视频语音转录工具**

> "把1小时的视频，变成5分钟的精彩"

[![MIT License](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.9+-green.svg)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey.svg)](#)

## 核心特性

- **双模式边看边转** — 支持本地文件和系统音频两种转录模式
- **实时字幕** — 边播边转，延迟 < 3 秒
- **100% 本地处理** — 数据永不离开你的电脑
- **智能摘要** — 自动提取关键词和大纲
- **多格式导出** — SRT / VTT / TXT / Word
- **开源透明** — 100% 开源代码，许可证清晰可审计
- **极致轻量** — 安装包 < 80MB，内存占用 < 150MB

## 快速开始

### 安装依赖

```bash
# 克隆项目
git clone https://github.com/yourname/videotranscribe.git
cd videotranscribe

# 创建虚拟环境（推荐）
python -m venv .venv
source .venv/bin/activate  # macOS/Linux
# .venv\Scripts\activate   # Windows

# 安装依赖
pip install -e .
```

### 运行

```bash
videotranscribe
# 或者
python -m src.main
```

## 系统要求

| 要求 | 最低规格 |
|------|---------|
| 操作系统 | Windows 10+ / macOS 11+ / Ubuntu 20.04+ |
| 内存 | ≥ 8GB RAM |
| 磁盘空间 | ≥ 2GB 可用空间 |
| Python | 3.9 或更高版本 |

## 项目结构

```
VideoTranscribe/
├── src/                      # 源代码
│   ├── main.py               # 程序入口
│   ├── main_window.py        # 主窗口
│   ├── ui/                   # UI 模块（PySide6）
│   ├── services/             # 业务服务层
│   ├── plugins/              # 插件系统
│   └── core/                 # 基础设施（日志/配置/异常）
├── tests/                    # 测试
├── docs/                     # 文档
├── resources/                # 资源文件（模型按需下载）
└── pyproject.toml            # 项目配置
```

## 开发指南

### 运行测试

```bash
pytest tests/ -v
```

### 代码规范

```bash
# 格式化
black src/

# 类型检查
mypy src/
```

## 技术栈

| 模块 | 技术选型 |
|------|---------|
| GUI 框架 | PySide6 |
| 视频播放 | python-mpv |
| 音视频处理 | FFmpeg |
| 语音识别 | faster-whisper |
| 文本处理 | scikit-learn |
| 打包工具 | PyInstaller |

## License

MIT License - 详见 [LICENSE](LICENSE) 文件。
