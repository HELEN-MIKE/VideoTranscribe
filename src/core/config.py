"""
配置模块

管理应用全局配置，支持 JSON 文件持久化。
配置项包括：主题、语言、Whisper 模型路径、转录参数等。
"""

import json
import os
import shutil
import platform
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import List, Optional

from src.core.logger import get_logger

logger = get_logger(__name__)


@dataclass
class AppConfig:
    """
    应用全局配置数据类。

    各字段均有合理的默认值，首次启动时自动创建配置文件。
    """

    # ─── 应用外观 ───
    theme: str = "light"          # "light" | "dark"
    language: str = "zh-CN"       # "zh-CN" | "en-US"

    # ─── 窗口状态 ───
    window_width: int = 1280
    window_height: int = 720
    window_maximized: bool = False

    # ─── 路径配置 ───
    # 模型存放目录（首次下载时使用）
    model_dir: str = str(Path.home() / ".videotranscribe" / "models")
    # 临时文件目录
    temp_dir: str = str(Path.home() / ".videotranscribe" / "temp")
    # 导出默认目录
    export_dir: str = str(Path.home() / "Documents")

    # ─── 转录配置 ───
    whisper_model: str = "base"   # "tiny" | "base" | "small" | "medium" | "large"
    transcription_language: str = "auto"  # "auto" 或 ISO 语言码如 "zh", "en"
    transcription_beam_size: int = 5
    transcription_word_timestamps: bool = True
    # 实时转录分片时长（秒），越小延迟越低但准确率略降
    stream_chunk_seconds: float = 2.0

    # ─── 音频录制配置 ───
    audio_sample_rate: int = 16000
    audio_channels: int = 1

    # ─── 摘要配置 ───
    summary_top_keywords: int = 10
    summary_top_sentences: int = 5

    # ─── 导出配置 ───
    default_export_format: str = "srt"  # "srt" | "vtt" | "txt" | "docx"
    auto_save_edits: bool = True

    # ─── 性能配置 ───
    # GPU 加速（CUDA），auto 表示自动检测
    use_gpu: str = "auto"  # "auto" | "cuda" | "cpu"
    max_memory_mb: int = 150  # 转录时最大内存占用

    # ─── 快捷键配置 ───
    shortcuts: dict = field(default_factory=lambda: {
        "open_file": "Ctrl+O",
        "start_transcribe": "Ctrl+Enter",
        "stop_transcribe": "Ctrl+.",
        "export": "Ctrl+E",
        "toggle_mode": "Ctrl+M",
        "edit_subtitle": "F2",
        "jump_to_time": "Enter",
    })

    # ─── 最近文件 ───
    recent_files: List[str] = field(default_factory=list)
    max_recent_files: int = 10

    # ─── 内部字段 ───
    _config_file: str = ""

    def __post_init__(self) -> None:
        """初始化后：确定配置文件路径并加载"""
        self._config_file = str(
            Path.home() / ".videotranscribe" / "config.json"
        )
        self._ensure_directories()
        self.load()

    def _ensure_directories(self) -> None:
        """确保必要的目录存在"""
        for path_key in ("model_dir", "temp_dir"):
            dir_path = Path(getattr(self, path_key))
            dir_path.mkdir(parents=True, exist_ok=True)
            logger.debug(f"目录已确认: {dir_path}")

    def load(self) -> None:
        """从配置文件加载配置（不存在则使用默认值）"""
        config_path = Path(self._config_file)
        if not config_path.exists():
            logger.info("配置文件不存在，使用默认配置")
            return

        try:
            with open(config_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            # 只更新已存在于 data 中的字段
            for key, value in data.items():
                if hasattr(self, key) and not key.startswith("_"):
                    setattr(self, key, value)

            logger.info(f"配置已从 {config_path} 加载")
        except Exception as e:
            logger.error(f"配置加载失败: {e}，使用默认配置")

    def save(self) -> None:
        """将当前配置持久化到文件"""
        config_path = Path(self._config_file)
        config_path.parent.mkdir(parents=True, exist_ok=True)

        # 排除内部字段
        data = {
            k: v for k, v in asdict(self).items()
            if not k.startswith("_")
        }

        try:
            with open(config_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=4)
            logger.debug(f"配置已保存至 {config_path}")
        except Exception as e:
            logger.error(f"配置保存失败: {e}")

    def add_recent_file(self, file_path: str) -> None:
        """添加最近文件，保持 max_recent_files 限制"""
        if file_path in self.recent_files:
            self.recent_files.remove(file_path)
        self.recent_files.insert(0, file_path)
        if len(self.recent_files) > self.max_recent_files:
            self.recent_files = self.recent_files[: self.max_recent_files]
        self.save()

    @property
    def config_dir(self) -> str:
        """配置目录路径"""
        return str(Path(self._config_file).parent)

    @property
    def platform(self) -> str:
        """当前操作系统"""
        return platform.system().lower()

    def is_mac(self) -> bool:
        return self.platform == "darwin"

    def is_windows(self) -> bool:
        return self.platform == "windows"

    def is_linux(self) -> bool:
        return self.platform == "linux"
