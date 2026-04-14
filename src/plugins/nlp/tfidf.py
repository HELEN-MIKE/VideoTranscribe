"""
TF-IDF NLP 插件实现

基于 scikit-learn 的 TfidfVectorizer 实现关键词提取和摘要生成。
无需网络连接，完全本地运行。
"""

import re
import jieba
from typing import List

from src.core.logger import get_logger
from src.plugins.base import NLPPlugin, PluginType, SummaryResult

logger = get_logger(__name__)


class TfidfPlugin(NLPPlugin):
    """
    TF-IDF 自然语言处理插件。

    提供：
    - extract_keywords(): 基于 TF-IDF 的关键词提取
    - summarize(): 基于 TextRank 的句子重要性排序生成摘要
    """

    _PLUGIN_TYPE = PluginType.NLP
    _PLUGIN_ID = "tfidf"

    # 中文停用词列表（常用）
    _STOPWORDS = {
        "的", "了", "和", "是", "就", "都", "而", "及", "与", "着",
        "或", "一个", "没有", "我们", "你们", "他们", "这个", "那个",
        "什么", "怎么", "如何", "为什么", "可以", "不", "也", "很",
        "还", "会", "能", "要", "把", "被", "让", "从", "到", "在",
        "上", "下", "中", "为", "之", "以", "于", "但", "却", "因为",
        "所以", "如果", "虽然", "而且", "并且", "或者", "而是", "只是",
    }

    # 英文停用词
    _ENGLISH_STOPWORDS = {
        "the", "a", "an", "and", "or", "but", "in", "on", "at", "to",
        "for", "of", "with", "by", "from", "is", "are", "was", "were",
        "be", "been", "being", "have", "has", "had", "do", "does", "did",
        "will", "would", "should", "could", "may", "might", "can",
        "this", "that", "these", "those", "it", "its",
    }

    def __init__(self) -> None:
        self._jieba_loaded = False

    def _ensure_jieba(self) -> None:
        """延迟加载 jieba"""
        if not self._jieba_loaded:
            jieba.initialize()
            self._jieba_loaded = True

    def _tokenize(self, text: str) -> List[str]:
        """
        分词（中英文混合）。

        Args:
            text: 输入文本

        Returns:
            分词后的词列表
        """
        self._ensure_jieba()

        # 提取英文单词
        english_words = re.findall(r"[a-zA-Z]+", text)

        # 提取中文词
        chinese_text = re.sub(r"[a-zA-Z0-9]", "", text)
        chinese_tokens = [
            w for w in jieba.cut(chinese_text)
            if w not in self._STOPWORDS and len(w) > 1
        ]

        # 提取英文词
        english_tokens = [
            w.lower() for w in english_words
            if w.lower() not in self._ENGLISH_STOPWORDS and len(w) > 2
        ]

        return chinese_tokens + english_tokens

    def extract_keywords(self, text: str, top_n: int = 10) -> List[str]:
        """
        基于 TF-IDF 提取关键词。

        Args:
            text: 输入文本
            top_n: 返回关键词数量

        Returns:
            关键词列表（按重要性排序）
        """
        if not text or len(text.strip()) < 10:
            return []

        try:
            from sklearn.feature_extraction.text import TfidfVectorizer

            tokens = self._tokenize(text)
            token_text = " ".join(tokens)

            # TF-IDF 向量化
            vectorizer = TfidfVectorizer(
                max_features=top_n * 2,
                token_pattern=r"(?u)\b\w+\b",  # 支持单字符词
            )
            tfidf_matrix = vectorizer.fit_transform([token_text])

            # 按 TF-IDF 权重排序
            feature_names = vectorizer.get_feature_names_out()
            scores = tfidf_matrix.toarray()[0]

            ranked = sorted(zip(feature_names, scores), key=lambda x: x[1], reverse=True)

            keywords = [word for word, score in ranked[:top_n]]
            logger.debug(f"关键词提取完成: {keywords}")
            return keywords

        except Exception as e:
            logger.warning(f"TF-IDF 关键词提取失败，降级到词频统计: {e}")
            return self._fallback_keywords(text, top_n)

    def _fallback_keywords(self, text: str, top_n: int) -> List[str]:
        """降级方案：简单词频统计"""
        tokens = self._tokenize(text)
        from collections import Counter
        counter = Counter(tokens)
        return [word for word, _ in counter.most_common(top_n)]

    def summarize(self, text: str, max_sentences: int = 5) -> SummaryResult:
        """
        生成摘要。

        策略：基于 TextRank 算法对句子进行重要性排序，
        选取得分最高的句子组成摘要。

        Args:
            text: 输入文本
            max_sentences: 摘要最大句子数

        Returns:
            SummaryResult
        """
        if not text or len(text.strip()) < 20:
            return SummaryResult(
                keywords=[],
                summary="文本过短，无法生成摘要",
                outline=[],
            )

        try:
            # ── 分句 ──
            # 支持中英文句号
            raw_sentences = re.split(r"[。！？.!?]+", text)
            sentences = [s.strip() for s in raw_sentences if len(s.strip()) > 5]
            if len(sentences) <= max_sentences:
                return SummaryResult(
                    keywords=extract_keywords.__get__(self)(text, 10),
                    summary=text,
                    outline=sentences,
                )

            # ── TextRank 句子打分 ──
            keywords = extract_keywords.__get__(self)(text, top_n=20)
            keyword_set = set(keywords)

            def sentence_score(sent: str) -> float:
                tokens = self._tokenize(sent)
                if not tokens:
                    return 0.0
                # 词频得分
                word_overlap = sum(1 for t in tokens if t in keyword_set)
                # 位置得分（前几句话权重略高）
                return word_overlap / len(tokens)

            scored = sorted(
                enumerate(sentences),
                key=lambda x: sentence_score(x[1]),
                reverse=True,
            )
            top_sentence_indices = sorted([idx for idx, _ in scored[:max_sentences]])
            summary_sentences = [sentences[i] for i in top_sentence_indices]

            # ── 生成大纲 ──
            outline = self._generate_outline(summary_sentences)

            logger.info(
                f"摘要生成完成: {len(keywords)} 个关键词, "
                f"{len(summary_sentences)} 句摘要"
            )

            return SummaryResult(
                keywords=keywords,
                summary="。".join(summary_sentences) + ("。" if summary_sentences else ""),
                outline=outline,
            )

        except Exception as e:
            logger.error(f"摘要生成失败: {e}")
            return SummaryResult(
                keywords=[],
                summary="摘要生成失败",
                outline=[],
            )

    def _generate_outline(self, sentences: List[str]) -> List[str]:
        """
        从摘要句子生成大纲要点。

        Args:
            sentences: 摘要句子列表

        Returns:
            大纲要点列表
        """
        outline = []
        for sent in sentences[:5]:
            # 取句子的前 20 个字符作为要点标题
            title = sent[:30].strip()
            if len(sent) > 30:
                title += "..."
            outline.append(f"• {title}")
        return outline

    def get_supported_languages(self) -> List[str]:
        """支持中文和英文"""
        return ["zh", "en", "zh-CN", "en-US", "auto"]
