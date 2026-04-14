"""
格式插件单元测试
"""

import pytest
from pathlib import Path

from src.plugins.formats.srt import SRTPlugin
from src.plugins.formats.vtt import VTTPlugin
from src.plugins.formats.txt import TXTPlugin
from src.plugins.base import SubtitleSegment


class TestSRTPlugin:
    """SRT 格式插件测试"""

    @pytest.fixture
    def plugin(self):
        return SRTPlugin()

    @pytest.fixture
    def segments(self):
        return [
            SubtitleSegment(index=1, start=0.0, end=1.5, text="Hello World"),
            SubtitleSegment(index=2, start=1.5, end=3.0, text="Second line"),
        ]

    def test_export(self, plugin, segments, tmp_path):
        """测试 SRT 文件导出"""
        output = str(tmp_path / "test.srt")
        result = plugin.export(segments, output)
        assert result is True
        assert Path(output).exists()

        content = Path(output).read_text(encoding="utf-8")
        assert "1\n00:00:00,000 --> 00:00:01,500\nHello World\n" in content
        assert "2\n00:00:01,500 --> 00:00:03,000\nSecond line\n" in content

    def test_supported_formats(self, plugin):
        assert plugin.get_supported_formats() == ["srt"]
        assert plugin.get_format_name() == "SRT 字幕 (.srt)"

    def test_timestamp_format(self, plugin):
        """测试时间戳格式"""
        # 用整数毫秒避免浮点精度问题
        ts = plugin._format_timestamp(3661.0, sep=",", ms=True)
        assert ts == "01:01:01,000"
        # 测试带毫秒的情况
        ts2 = plugin._format_timestamp(1.234, sep=",", ms=True)
        assert ts2 == "00:00:01,234"


class TestVTTPlugin:
    """VTT 格式插件测试"""

    @pytest.fixture
    def plugin(self):
        return VTTPlugin()

    @pytest.fixture
    def segments(self):
        return [
            SubtitleSegment(index=1, start=0.0, end=1.5, text="Test VTT"),
        ]

    def test_export(self, plugin, segments, tmp_path):
        """测试 VTT 文件导出"""
        output = str(tmp_path / "test.vtt")
        result = plugin.export(segments, output)
        assert result is True
        assert Path(output).exists()

        content = Path(output).read_text(encoding="utf-8")
        assert content.startswith("WEBVTT\n\n")


class TestTXTPlugin:
    """TXT 格式插件测试"""

    @pytest.fixture
    def plugin(self):
        return TXTPlugin()

    @pytest.fixture
    def segments(self):
        return [
            SubtitleSegment(index=1, start=0.0, end=1.5, text="First sentence"),
            SubtitleSegment(index=2, start=1.5, end=3.0, text="Second sentence"),
        ]

    def test_export_with_timestamps(self, plugin, segments, tmp_path):
        """测试带时间戳的 TXT 导出"""
        output = str(tmp_path / "test.txt")
        result = plugin.export(segments, output, include_timestamps=True)
        assert result is True

        content = Path(output).read_text(encoding="utf-8")
        assert "[00:00] First sentence" in content
        assert "[00:01] Second sentence" in content

    def test_export_without_timestamps(self, plugin, segments, tmp_path):
        """测试不带时间戳的 TXT 导出"""
        output = str(tmp_path / "test2.txt")
        plugin.export(segments, output, include_timestamps=False)
        content = Path(output).read_text(encoding="utf-8")
        assert "First sentence" in content
        assert "[00:00]" not in content
