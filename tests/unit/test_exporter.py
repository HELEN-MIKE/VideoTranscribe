"""
导出服务单元测试
"""

import pytest
from pathlib import Path
from unittest.mock import patch

from src.services.exporter import ExporterService, _FORMAT_PLUGIN_MAP
from src.plugins.base import SubtitleSegment
from src.core.exceptions import ExportError


class TestExporterService:
    """ExporterService 单元测试"""

    @pytest.fixture
    def service(self, app_config):
        return ExporterService(app_config)

    def test_init(self, service, app_config):
        """测试服务初始化"""
        assert service._config is app_config
        assert service._registry is not None
        assert service._plugins == {}

    def test_get_supported_formats(self, service):
        """测试支持的格式列表"""
        formats = service.get_supported_formats()
        assert set(formats) == {"srt", "vtt", "txt", "docx"}

    def test_export_srt(self, service, sample_segments, tmp_path):
        """测试 SRT 导出"""
        output = tmp_path / "exported"
        result = service.export(sample_segments, str(output), fmt="srt")

        assert Path(result).exists()
        assert result.endswith(".srt")
        content = Path(result).read_text(encoding="utf-8")
        assert "Hello World" in content
        assert "00:00:00,000 --> 00:00:01,500" in content

    def test_export_vtt(self, service, sample_segments, tmp_path):
        """测试 VTT 导出"""
        output = tmp_path / "exported"
        result = service.export(sample_segments, str(output), fmt="vtt")

        assert result.endswith(".vtt")
        content = Path(result).read_text(encoding="utf-8")
        assert content.startswith("WEBVTT")

    def test_export_txt(self, service, sample_segments, tmp_path):
        """测试 TXT 导出"""
        output = tmp_path / "exported"
        result = service.export(sample_segments, str(output), fmt="txt")

        assert result.endswith(".txt")
        content = Path(result).read_text(encoding="utf-8")
        assert "Hello World" in content
        assert "Second line here" in content

    def test_export_auto_suffix(self, service, sample_segments, tmp_path):
        """测试自动添加后缀"""
        # 传入无后缀路径时自动添加正确后缀
        output = tmp_path / "no_suffix"
        result = service.export(sample_segments, str(output), fmt="srt")

        assert result.endswith(".srt")

    def test_export_unsupported_format(self, service, sample_segments, tmp_path):
        """测试不支持的格式抛出异常"""
        output = tmp_path / "output"
        with pytest.raises(ExportError):
            service.export(sample_segments, str(output), fmt="pdf")

    def test_plugin_lazy_loading(self, service, sample_segments, tmp_path):
        """测试插件懒加载（首次导出才加载插件）"""
        assert service._plugins == {}

        output = tmp_path / "lazy_test.srt"
        service.export(sample_segments, str(output), fmt="srt")

        assert "srt" in service._plugins
        assert service._plugins["srt"] is not None

    def test_export_twice_reuses_plugin(self, service, sample_segments, tmp_path):
        """第二次导出同一格式复用已有插件"""
        output1 = tmp_path / "first.srt"
        output2 = tmp_path / "second.srt"

        service.export(sample_segments, str(output1), fmt="srt")
        plugin_id = id(service._plugins["srt"])

        service.export(sample_segments, str(output2), fmt="srt")
        # 插件应为同一实例
        assert id(service._plugins["srt"]) == plugin_id


class TestFormatPluginMap:
    """格式插件映射表测试"""

    def test_format_map_keys(self):
        """验证格式映射表包含所有支持的格式"""
        expected = {"srt", "vtt", "txt", "docx"}
        assert set(_FORMAT_PLUGIN_MAP.keys()) == expected

    def test_format_map_values(self):
        """验证格式映射值均为字符串"""
        for key, value in _FORMAT_PLUGIN_MAP.items():
            assert isinstance(key, str)
            assert isinstance(value, str)
            assert value == key  # 当前映射为同名
