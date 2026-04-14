"""
转录服务单元测试
"""

import pytest
from unittest.mock import Mock, MagicMock

from src.services.transcriber import TranscriberService
from src.core.config import AppConfig
from src.plugins.base import SubtitleSegment, TranscriptionResult


class TestTranscriberService:
    """TranscriberService 单元测试"""

    @pytest.fixture
    def config(self, tmp_path):
        """创建测试配置"""
        cfg = AppConfig()
        cfg.model_dir = str(tmp_path / "models")
        cfg.whisper_model = "tiny"
        cfg.use_gpu = "cpu"
        cfg.stream_chunk_seconds = 1.0
        return cfg

    @pytest.fixture
    def service(self, config):
        """创建 TranscriberService 实例（不加载插件）"""
        return TranscriberService(config)

    def test_init(self, service):
        """测试服务初始化"""
        assert service._plugin is None
        assert service._is_transcribing is False
        assert service._is_streaming is False
        assert service.segments == []

    def test_stop_when_idle(self, service):
        """测试空闲状态下 stop 不报错"""
        service.stop()  # 不应抛出异常
        assert service._is_transcribing is False
        assert service._is_streaming is False

    def test_is_transcribing_property(self, service):
        """测试 is_transcribing 属性"""
        assert service.is_transcribing is False
        service._is_transcribing = True
        assert service.is_transcribing is True
        service.stop()
        assert service.is_transcribing is False

    def test_segments_property(self, service):
        """测试 segments 属性返回副本"""
        service._segments = [
            SubtitleSegment(index=1, start=0.0, end=1.0, text="Hello"),
        ]
        segments = service.segments
        assert len(segments) == 1
        assert segments[0].text == "Hello"


class TestSubtitleSegment:
    """SubtitleSegment 数据类测试"""

    def test_create_segment(self):
        """测试字幕片段创建"""
        seg = SubtitleSegment(
            index=1,
            start=0.0,
            end=1.5,
            text="测试文本",
            speaker="说话人A",
        )
        assert seg.index == 1
        assert seg.start == 0.0
        assert seg.end == 1.5
        assert seg.text == "测试文本"
        assert seg.speaker == "说话人A"

    def test_segment_without_speaker(self):
        """测试无发言人的字幕片段"""
        seg = SubtitleSegment(index=1, start=0.0, end=1.0, text="文本")
        assert seg.speaker is None


class TestTranscriptionResult:
    """TranscriptionResult 数据类测试"""

    def test_create_result(self):
        """测试转录结果创建"""
        segments = [
            SubtitleSegment(index=1, start=0.0, end=1.0, text="Hello"),
            SubtitleSegment(index=2, start=1.0, end=2.0, text="World"),
        ]
        result = TranscriptionResult(
            text="Hello World",
            segments=segments,
            language="en",
            duration=2.0,
        )
        assert len(result.segments) == 2
        assert result.language == "en"
        assert result.duration == 2.0
        assert result.text == "Hello World"
