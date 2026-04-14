"""
插件基类模块

定义 STT、NLP、Format 三类插件的抽象接口。
所有插件必须实现对应接口，并通过 PluginMeta 元类注册。
"""

from abc import ABCMeta, abstractmethod
from dataclasses import dataclass
from typing import Dict, List, Any, Optional, Iterator, Callable
from enum import Enum

from src.core.logger import get_logger

logger = get_logger(__name__)


# ─── 数据结构定义 ────────────────────────────────────────────

@dataclass
class SubtitleSegment:
    """字幕片段"""
    index: int          # 序号（从1开始）
    start: float        # 开始时间（秒）
    end: float          # 结束时间（秒）
    text: str           # 文本内容
    speaker: Optional[str] = None  # 发言人（可选）


@dataclass
class TranscriptionResult:
    """转录结果"""
    text: str                    # 完整文本
    segments: List[SubtitleSegment]  # 字幕片段列表
    language: str                # 检测到的语言
    duration: float             # 音频总时长（秒）


@dataclass
class SummaryResult:
    """摘要结果"""
    keywords: List[str]         # 关键词列表
    summary: str                # 摘要文本
    outline: List[str]          # 大纲要点


# ─── 插件类型枚举 ────────────────────────────────────────────

class PluginType(Enum):
    """插件类型枚举"""
    STT = "stt"      # 语音转文字
    NLP = "nlp"      # 自然语言处理
    FORMAT = "format" # 格式导出


# ─── 插件元类 ────────────────────────────────────────────────

class PluginMeta(ABCMeta):
    """
    插件元类：自动注册所有实现了 ABC 接口的插件子类。
    通过 PluginMeta.plugins 字典按类型访问所有已注册插件。
    """

    plugins: Dict[PluginType, Dict[str, type]] = {
        PluginType.STT: {},
        PluginType.NLP: {},
        PluginType.FORMAT: {},
    }

    def __new__(mcs, name: str, bases: tuple, namespace: dict) -> "PluginMeta":
        cls = super().__new__(mcs, name, bases, namespace)

        # 跳过抽象基类本身
        if name in ("STTPlugin", "NLPPlugin", "FormatPlugin"):
            return cls

        # 如果是插件实现类（非 ABC），则注册
        plugin_type = namespace.get("_PLUGIN_TYPE")
        plugin_id = namespace.get("_PLUGIN_ID", name.lower())

        if plugin_type and isinstance(plugin_type, PluginType):
            mcs.plugins[plugin_type][plugin_id] = cls
            logger.debug(
                f"插件已注册: [{plugin_type.value}] {plugin_id} -> {name}"
            )

        return cls


# ─── STT 插件接口 ────────────────────────────────────────────

class STTPlugin(metaclass=PluginMeta):
    """
    语音识别（Speech-to-Text）插件接口。

    实现类需注册:
        _PLUGIN_TYPE = PluginType.STT
        _PLUGIN_ID   = "your_id"
    """

    _PLUGIN_TYPE = PluginType.STT
    _PLUGIN_ID = ""

    @abstractmethod
    def load_model(self, model_name: str, model_dir: str, use_gpu: str = "auto") -> bool:
        """
        加载指定的语音识别模型。

        Args:
            model_name: 模型名称，如 "tiny", "base", "small" 等
            model_dir: 模型文件存放目录
            use_gpu: 设备选择，"auto" | "cuda" | "cpu"

        Returns:
            True 加载成功，False 失败

        Raises:
            ModelLoadError: 模型加载失败
            ModelDownloadError: 模型下载失败
        """
        pass

    @abstractmethod
    def transcribe(
        self,
        audio_path: str,
        language: str = "auto",
        **kwargs,
    ) -> TranscriptionResult:
        """
        转录完整的音频文件（批量模式）。

        Args:
            audio_path: 音频文件路径
            language: 语言，"auto" 表示自动检测

        Returns:
            TranscriptionResult 转录结果
        """
        pass

    @abstractmethod
    def stream_transcribe(
        self,
        audio_path: str,
        language: str = "auto",
        chunk_seconds: float = 2.0,
    ) -> Iterator[SubtitleSegment]:
        """
        流式转录（实时模式）：从音频文件尾部持续读取新内容并转录。

        适用于本地文件模式的边播边转场景。

        Args:
            audio_path: 音频文件路径
            language: 语言
            chunk_seconds: 每次读取的音频时长（秒）

        Yields:
            SubtitleSegment 实时产生的字幕片段
        """
        pass

    @abstractmethod
    def get_supported_languages(self) -> List[str]:
        """返回支持的语言代码列表"""
        pass

    @abstractmethod
    def is_model_loaded(self) -> bool:
        """返回模型是否已加载"""
        pass

    def unload_model(self) -> None:
        """卸载模型，释放内存"""
        pass


# ─── NLP 插件接口 ────────────────────────────────────────────

class NLPPlugin(metaclass=PluginMeta):
    """
    自然语言处理（NLP）插件接口。

    实现类需注册:
        _PLUGIN_TYPE = PluginType.NLP
        _PLUGIN_ID   = "your_id"
    """

    _PLUGIN_TYPE = PluginType.NLP
    _PLUGIN_ID = ""

    @abstractmethod
    def extract_keywords(self, text: str, top_n: int = 10) -> List[str]:
        """
        从文本中提取关键词。

        Args:
            text: 输入文本
            top_n: 返回的关键词数量

        Returns:
            关键词列表
        """
        pass

    @abstractmethod
    def summarize(self, text: str, max_sentences: int = 5) -> SummaryResult:
        """
        生成文本摘要。

        Args:
            text: 输入文本
            max_sentences: 摘要最大句子数

        Returns:
            SummaryResult 摘要结果
        """
        pass

    @abstractmethod
    def get_supported_languages(self) -> List[str]:
        """返回支持的语言列表"""
        pass


# ─── Format 插件接口 ─────────────────────────────────────────

class FormatPlugin(metaclass=PluginMeta):
    """
    格式导出插件接口。

    实现类需注册:
        _PLUGIN_TYPE = PluginType.FORMAT
        _PLUGIN_ID   = "your_id"
    """

    _PLUGIN_TYPE = PluginType.FORMAT
    _PLUGIN_ID = ""

    @abstractmethod
    def export(
        self,
        segments: List[SubtitleSegment],
        output_path: str,
        **kwargs,
    ) -> bool:
        """
        将字幕片段导出为指定格式。

        Args:
            segments: 字幕片段列表
            output_path: 输出文件路径

        Returns:
            True 导出成功，False 失败
        """
        pass

    @abstractmethod
    def get_supported_formats(self) -> List[str]:
        """返回支持的格式后缀列表，如 ["srt", "vtt"]"""
        pass

    @abstractmethod
    def get_format_name(self) -> str:
        """返回格式的显示名称，如 "SRT 字幕" """
        pass


# ─── 插件管理器 ─────────────────────────────────────────────

class PluginRegistry:
    """
    插件管理器：负责插件的发现、加载和访问。
    """

    def __init__(self) -> None:
        self._instances: Dict[str, object] = {}

    def get_stt_plugin(self, plugin_id: str = "faster_whisper") -> STTPlugin:
        """获取 STT 插件实例"""
        return self._get_plugin(PluginType.STT, plugin_id)

    def get_nlp_plugin(self, plugin_id: str = "tfidf") -> NLPPlugin:
        """获取 NLP 插件实例"""
        return self._get_plugin(PluginType.NLP, plugin_id)

    def get_format_plugin(self, plugin_id: str) -> FormatPlugin:
        """获取 Format 插件实例"""
        return self._get_plugin(PluginType.FORMAT, plugin_id)

    def list_plugins(self, plugin_type: PluginType) -> List[str]:
        """列出指定类型的所有已注册插件 ID"""
        return list(PluginMeta.plugins.get(plugin_type, {}).keys())

    def _get_plugin(self, plugin_type: PluginType, plugin_id: str) -> Any:
        """获取或创建插件实例（懒加载单例）"""
        key = f"{plugin_type.value}:{plugin_id}"
        if key not in self._instances:
            plugins = PluginMeta.plugins.get(plugin_type, {})
            cls = plugins.get(plugin_id)
            if cls is None:
                from src.core.exceptions import PluginNotFoundError
                available = list(plugins.keys())
                raise PluginNotFoundError(
                    f"插件 [{plugin_type.value}:{plugin_id}] 未找到",
                    details=f"可用的 {plugin_type.value} 插件: {available}",
                )
            self._instances[key] = cls()
            logger.info(f"插件已加载: {key}")
        return self._instances[key]
