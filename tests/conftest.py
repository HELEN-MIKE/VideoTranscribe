"""
共享 pytest fixtures
"""

import os
import sys
import pytest

# 确保 src/ 在路径中
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

# 设置 Qt 为 offscreen 模式（无 GUI）
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture
def app_config(tmp_path):
    """创建测试用 AppConfig（使用临时目录）"""
    from src.core.config import AppConfig

    cfg = AppConfig()
    cfg.model_dir = str(tmp_path / "models")
    cfg.temp_dir = str(tmp_path / "temp")
    cfg.whisper_model = "tiny"
    cfg.use_gpu = "cpu"
    cfg.stream_chunk_seconds = 1.0
    return cfg


@pytest.fixture
def plugin_registry():
    """创建 PluginRegistry 实例"""
    from src.plugins.base import PluginRegistry

    return PluginRegistry()


@pytest.fixture
def qt_app():
    """创建共享 QApplication 实例（offscreen）"""
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app
    # 不退出 QApplication（多测试共享）


@pytest.fixture
def sample_segments():
    """标准测试用字幕片段"""
    from src.plugins.base import SubtitleSegment

    return [
        SubtitleSegment(index=1, start=0.0, end=1.5, text="Hello World"),
        SubtitleSegment(index=2, start=1.5, end=3.0, text="Second line here"),
        SubtitleSegment(index=3, start=3.0, end=5.0, text="Third segment of text"),
    ]
