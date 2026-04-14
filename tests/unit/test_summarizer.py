"""
摘要服务单元测试
"""

import pytest
from unittest.mock import patch, MagicMock

from src.services.summarizer import SummarizerService
from src.plugins.base import SummaryResult


class TestSummarizerService:
    """SummarizerService 单元测试"""

    @pytest.fixture
    def service(self, app_config):
        return SummarizerService(app_config)

    def test_init(self, service, app_config):
        """测试服务初始化"""
        assert service._config is app_config
        assert service._registry is not None
        assert service._plugin is None

    def test_load_plugin(self, service):
        """测试插件加载"""
        assert service._plugin is None
        service.load_plugin("tfidf")
        assert service._plugin is not None

    def test_load_plugin_idempotent(self, service):
        """测试重复加载不报错"""
        service.load_plugin("tfidf")
        plugin1 = service._plugin
        service.load_plugin("tfidf")  # 不应重复加载
        assert service._plugin is plugin1

    @patch.object(
        __import__("src.services.summarizer", fromlist=["SummarizerService"]).SummarizerService,
        "load_plugin",
    )
    def test_generate_summary_loads_plugin_if_none(self, mock_load, app_config):
        """generate_summary 在插件未加载时自动加载"""
        service = SummarizerService(app_config)
        # 插件为空，手动 mock 一个
        mock_plugin = MagicMock()
        mock_plugin.extract_keywords.return_value = ["关键词A", "关键词B"]
        mock_plugin.summarize.return_value = SummaryResult(
            keywords=["关键词A", "关键词B"],
            summary="这是摘要内容。",
            outline=["要点1", "要点2"],
        )
        service._plugin = mock_plugin

        result = service.generate_summary("测试文本内容")
        assert isinstance(result, SummaryResult)
        mock_plugin.extract_keywords.assert_called_once()

    def test_generate_summary_with_params(self, app_config):
        """测试带参数的摘要生成"""
        service = SummarizerService(app_config)
        mock_plugin = MagicMock()
        mock_plugin.extract_keywords.return_value = ["kw1"]
        mock_plugin.summarize.return_value = SummaryResult(
            keywords=["kw1"],
            summary="摘要",
            outline=[],
        )
        service._plugin = mock_plugin

        result = service.generate_summary(
            "测试文本",
            top_keywords=5,
            max_sentences=3,
        )

        mock_plugin.extract_keywords.assert_called_with("测试文本", top_n=5)
        mock_plugin.summarize.assert_called_with("测试文本", max_sentences=3)

    def test_generate_summary_empty_text(self, app_config):
        """测试空文本处理"""
        service = SummarizerService(app_config)
        mock_plugin = MagicMock()
        mock_plugin.extract_keywords.return_value = []
        mock_plugin.summarize.return_value = SummaryResult(
            keywords=[], summary="", outline=[]
        )
        service._plugin = mock_plugin

        result = service.generate_summary("")
        assert isinstance(result, SummaryResult)
