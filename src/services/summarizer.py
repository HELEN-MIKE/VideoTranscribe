"""
摘要服务

基于 NLP 插件提供关键词提取和摘要生成能力。
"""

from typing import List

from src.core.logger import get_logger
from src.core.config import AppConfig
from src.plugins.base import NLPPlugin, PluginRegistry, SummaryResult

logger = get_logger(__name__)


class SummarizerService:
    """摘要服务"""

    def __init__(self, config: AppConfig) -> None:
        self._config = config
        self._registry = PluginRegistry()
        self._plugin: NLPPlugin | None = None

    def load_plugin(self, plugin_id: str = "tfidf") -> None:
        """加载 NLP 插件"""
        if self._plugin is not None:
            return
        self._plugin = self._registry.get_nlp_plugin(plugin_id)
        logger.info(f"摘要插件加载完成: {plugin_id}")

    def generate_summary(
        self,
        text: str,
        top_keywords: int | None = None,
        max_sentences: int | None = None,
    ) -> SummaryResult:
        """
        生成文本摘要（关键词 + 摘要 + 大纲）。

        Args:
            text: 输入文本
            top_keywords: 关键词数量，默认取配置值
            max_sentences: 摘要最大句子数，默认取配置值

        Returns:
            SummaryResult 摘要结果
        """
        if self._plugin is None:
            self.load_plugin()

        if top_keywords is None:
            top_keywords = self._config.summary_top_keywords
        if max_sentences is None:
            max_sentences = self._config.summary_top_sentences

        keywords = self._plugin.extract_keywords(text, top_n=top_keywords)
        result = self._plugin.summarize(text, max_sentences=max_sentences)

        logger.info(
            f"摘要生成完成: {len(keywords)} 个关键词, "
            f"摘要 {len(result.summary)} 字符"
        )
        return result
