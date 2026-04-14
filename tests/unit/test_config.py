"""
配置模块单元测试
"""

import json
import pytest
from pathlib import Path
from unittest.mock import patch, MagicMock

from src.core.config import AppConfig


class TestAppConfigDefaults:
    """AppConfig 默认值测试"""

    def test_defaults_via_dataclass_fields(self):
        """通过 dataclass fields 验证默认值"""
        import dataclasses

        # 获取 dataclass 字段的默认值
        fields = {f.name: f.default for f in dataclasses.fields(AppConfig)}
        assert fields.get("theme") == "light"
        assert fields.get("language") == "zh-CN"
        assert fields.get("window_width") == 1280
        assert fields.get("window_height") == 720
        assert fields.get("whisper_model") == "base"
        assert fields.get("transcription_language") == "auto"
        assert fields.get("stream_chunk_seconds") == 2.0
        assert fields.get("audio_sample_rate") == 16000
        assert fields.get("audio_channels") == 1
        assert fields.get("summary_top_keywords") == 10
        assert fields.get("summary_top_sentences") == 5
        assert fields.get("default_export_format") == "srt"
        assert fields.get("use_gpu") == "auto"
        assert fields.get("max_memory_mb") == 150
        assert fields.get("max_recent_files") == 10

    def test_defaults_shortcuts(self):
        """测试快捷键默认值（通过 default_factory 检查）"""
        import dataclasses

        shortcuts_field = next(
            f for f in dataclasses.fields(AppConfig) if f.name == "shortcuts"
        )
        # default_factory 是一个返回 dict 的 lambda
        assert callable(shortcuts_field.default_factory)
        shortcuts = shortcuts_field.default_factory()
        assert isinstance(shortcuts, dict)
        assert "open_file" in shortcuts
        assert "start_transcribe" in shortcuts


class TestAppConfigSaveLoad:
    """AppConfig 保存和加载测试（使用临时目录）"""

    @pytest.fixture
    def config_file(self, tmp_path):
        return tmp_path / "config.json"

    @pytest.fixture
    def fresh_config(self, config_file, tmp_path):
        """创建干净配置（无持久化）"""
        cfg = AppConfig()
        cfg._config_file = str(config_file)
        cfg._ensure_directories = lambda: None
        cfg.model_dir = str(tmp_path / "models")
        cfg.temp_dir = str(tmp_path / "temp")
        return cfg

    def test_save_creates_json(self, fresh_config, config_file):
        """测试保存配置到 JSON 文件"""
        fresh_config.theme = "dark"
        fresh_config.whisper_model = "small"
        fresh_config.recent_files = ["/path/to/video.mp4"]

        fresh_config.save()

        assert config_file.exists()
        with open(config_file, encoding="utf-8") as f:
            data = json.load(f)

        assert data["theme"] == "dark"
        assert data["whisper_model"] == "small"
        assert "/path/to/video.mp4" in data["recent_files"]

    def test_load_from_json(self, config_file):
        """测试从 JSON 文件加载配置"""
        config_file.write_text(
            json.dumps(
                {
                    "theme": "dark",
                    "whisper_model": "large",
                    "window_width": 1920,
                    "window_height": 1080,
                    "language": "en-US",
                }
            ),
            encoding="utf-8",
        )

        cfg = AppConfig()
        cfg._config_file = str(config_file)
        cfg._ensure_directories = lambda: None
        cfg.load()

        assert cfg.theme == "dark"
        assert cfg.whisper_model == "large"
        assert cfg.window_width == 1920
        assert cfg.window_height == 1080
        assert cfg.language == "en-US"

    def test_load_missing_file_creates_default(self, config_file):
        """测试配置文件不存在时使用默认值（不报错）"""
        cfg = AppConfig()
        cfg._config_file = str(config_file)
        cfg._ensure_directories = lambda: None
        cfg.load()  # 不应抛出异常
        assert cfg.theme in ("light", "dark")

    def test_load_unknown_fields_ignored(self, config_file):
        """测试加载时忽略未知字段"""
        config_file.write_text(
            json.dumps({"theme": "dark", "unknown_field": 12345}),
            encoding="utf-8",
        )

        cfg = AppConfig()
        cfg._config_file = str(config_file)
        cfg._ensure_directories = lambda: None
        cfg.load()

        assert cfg.theme == "dark"


class TestAppConfigMethods:
    """AppConfig 方法测试"""

    @pytest.fixture
    def cfg(self, tmp_path):
        """创建测试用 AppConfig"""
        cfg = AppConfig()
        cfg._config_file = str(tmp_path / "c.json")
        cfg._ensure_directories = lambda: None
        cfg.max_recent_files = 3
        cfg.recent_files = ["/file1.mp4"]
        return cfg

    def test_add_recent_file(self, cfg, tmp_path):
        """测试添加最近文件"""
        cfg.save = MagicMock()  # 阻止真实文件写入
        cfg.add_recent_file("/file2.mp4")
        assert "/file2.mp4" in cfg.recent_files
        assert cfg.recent_files[0] == "/file2.mp4"

    def test_add_recent_file_deduplicates(self, cfg, tmp_path):
        """测试添加最近文件去重"""
        cfg.save = MagicMock()
        cfg.recent_files = ["/file1.mp4", "/file2.mp4"]
        cfg.add_recent_file("/file1.mp4")  # 已存在，移到最前
        assert cfg.recent_files[0] == "/file1.mp4"
        assert len(cfg.recent_files) == 2

    def test_add_recent_file_respects_max(self, cfg, tmp_path):
        """测试添加最近文件不超过上限"""
        cfg.save = MagicMock()
        cfg.recent_files = ["/file1.mp4", "/file2.mp4", "/file3.mp4"]
        cfg.add_recent_file("/file4.mp4")
        assert len(cfg.recent_files) == 3
        assert "/file4.mp4" in cfg.recent_files
        assert cfg.recent_files[0] == "/file4.mp4"  # 最新文件在第一位
        # 最老的文件（/file3.mp4）被移除
        assert "/file3.mp4" not in cfg.recent_files


class TestAppConfigValidation:
    """AppConfig 验证测试"""

    def test_whisper_model_choices(self):
        """测试 Whisper 模型字段存在并有默认值"""
        cfg = AppConfig()
        cfg._ensure_directories = lambda: None
        assert hasattr(cfg, "whisper_model")
        # 默认值由 dataclass 定义，不依赖 fixture 覆盖
        assert cfg.whisper_model in ("base", "tiny", "small", "medium", "large")

    def test_theme_choices(self):
        """测试主题字段"""
        cfg = AppConfig()
        cfg._ensure_directories = lambda: None
        cfg.theme = "dark"
        assert cfg.theme == "dark"
        cfg.theme = "light"
        assert cfg.theme == "light"

    def test_gpu_setting_choices(self):
        """测试 GPU 设置选项"""
        cfg = AppConfig()
        cfg._ensure_directories = lambda: None
        for val in ("auto", "cuda", "cpu"):
            cfg.use_gpu = val
            assert cfg.use_gpu == val
