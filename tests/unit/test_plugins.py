"""
插件系统单元测试
"""

import pytest
from unittest.mock import MagicMock

from src.plugins.base import (
    PluginMeta,
    PluginType,
    STTPlugin,
    NLPPlugin,
    FormatPlugin,
    SubtitleSegment,
    TranscriptionResult,
    SummaryResult,
    PluginRegistry,
)


# ─── PluginRegistry 测试 ────────────────────────────────────────────

class TestPluginRegistry:
    """PluginRegistry 单元测试"""

    def test_registry_has_stt_plugins(self):
        """测试注册表中存在 STT 插件"""
        registry = PluginRegistry()
        # 通过 PluginMeta.plugins 访问（PluginRegistry.list_plugins 内部实现）
        plugin_ids = registry.list_plugins(PluginType.STT)
        assert len(plugin_ids) > 0
        assert "faster_whisper" in plugin_ids

    def test_registry_has_nlp_plugins(self):
        """测试注册表中存在 NLP 插件"""
        registry = PluginRegistry()
        plugin_ids = registry.list_plugins(PluginType.NLP)
        assert len(plugin_ids) > 0
        assert "tfidf" in plugin_ids

    def test_registry_has_format_plugins(self):
        """测试注册表中存在格式插件"""
        registry = PluginRegistry()
        plugin_ids = registry.list_plugins(PluginType.FORMAT)
        assert len(plugin_ids) > 0
        for fmt in ("srt", "vtt", "txt", "docx"):
            assert fmt in plugin_ids

    def test_get_stt_plugin(self):
        """测试获取 STT 插件"""
        registry = PluginRegistry()
        plugin = registry.get_stt_plugin("faster_whisper")
        assert plugin is not None
        assert isinstance(plugin, STTPlugin)

    def test_get_stt_plugin_unknown(self):
        """测试获取未知 STT 插件抛出 PluginNotFoundError"""
        from src.core.exceptions import PluginNotFoundError

        registry = PluginRegistry()
        with pytest.raises(PluginNotFoundError):
            registry.get_stt_plugin("nonexistent_plugin_xyz")

    def test_get_nlp_plugin(self):
        """测试获取 NLP 插件"""
        registry = PluginRegistry()
        plugin = registry.get_nlp_plugin("tfidf")
        assert plugin is not None
        assert isinstance(plugin, NLPPlugin)

    def test_get_format_plugin(self):
        """测试获取格式插件"""
        registry = PluginRegistry()
        for fmt in ("srt", "vtt", "txt", "docx"):
            plugin = registry.get_format_plugin(fmt)
            assert plugin is not None
            assert isinstance(plugin, FormatPlugin)


# ─── 数据类测试 ─────────────────────────────────────────────────────

class TestSubtitleSegment:
    """SubtitleSegment 数据类测试"""

    def test_create_with_all_fields(self):
        """测试完整字段创建"""
        seg = SubtitleSegment(
            index=5,
            start=10.5,
            end=12.3,
            text="测试文本内容",
            speaker="说话人A",
        )
        assert seg.index == 5
        assert seg.start == 10.5
        assert seg.end == 12.3
        assert seg.text == "测试文本内容"
        assert seg.speaker == "说话人A"

    def test_create_minimal(self):
        """测试最小字段创建"""
        seg = SubtitleSegment(index=1, start=0.0, end=1.0, text="Hi")
        assert seg.index == 1
        assert seg.speaker is None

    def test_segment_duration(self):
        """测试片段时长计算"""
        seg = SubtitleSegment(index=1, start=2.0, end=5.5, text="Hi")
        assert abs(seg.end - seg.start - 3.5) < 1e-9

    def test_segment_repr(self):
        """测试片段字符串表示"""
        seg = SubtitleSegment(index=1, start=0.0, end=1.0, text="Hello")
        r = repr(seg)
        assert "SubtitleSegment" in r
        assert "Hello" in r


class TestTranscriptionResult:
    """TranscriptionResult 数据类测试"""

    def test_create(self):
        """测试创建转录结果"""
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

    def test_segments_is_copy(self):
        """测试 segments 属性返回副本而非原始引用"""
        segments = [SubtitleSegment(index=1, start=0.0, end=1.0, text="Hi")]
        result = TranscriptionResult(
            text="Hi", segments=segments, language="en", duration=1.0
        )
        # 修改返回的列表不应影响原始数据
        result.segments.append(
            SubtitleSegment(index=99, start=0, end=0, text="X")
        )
        assert len(result.segments) == 2  # 副本被修改


class TestSummaryResult:
    """SummaryResult 数据类测试"""

    def test_create(self):
        """测试创建摘要结果"""
        result = SummaryResult(
            keywords=["AI", "机器学习", "深度学习"],
            summary="这是一段摘要内容。",
            outline=["第一章：AI基础", "第二章：机器学习", "第三章：深度学习"],
        )
        assert len(result.keywords) == 3
        assert "AI" in result.keywords
        assert len(result.outline) == 3

    def test_create_minimal(self):
        """测试最小创建"""
        result = SummaryResult(keywords=[], summary="", outline=[])
        assert result.keywords == []
        assert result.summary == ""


# ─── PluginMeta 测试 ────────────────────────────────────────────────

class TestPluginMeta:
    """插件元类测试"""

    def test_plugins_dict_populated(self):
        """测试插件注册表已填充"""
        plugins = PluginMeta.plugins
        assert PluginType.STT in plugins
        assert PluginType.NLP in plugins
        assert PluginType.FORMAT in plugins

    def test_stt_plugin_registered(self):
        """测试 STT 插件已注册"""
        assert "faster_whisper" in PluginMeta.plugins[PluginType.STT]

    def test_nlp_plugin_registered(self):
        """测试 NLP 插件已注册"""
        assert "tfidf" in PluginMeta.plugins[PluginType.NLP]

    def test_format_plugins_registered(self):
        """测试格式插件已注册"""
        assert "srt" in PluginMeta.plugins[PluginType.FORMAT]
        assert "vtt" in PluginMeta.plugins[PluginType.FORMAT]
        assert "txt" in PluginMeta.plugins[PluginType.FORMAT]
        assert "docx" in PluginMeta.plugins[PluginType.FORMAT]
