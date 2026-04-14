"""插件系统模块"""

from src.plugins.base import (
    STTPlugin,
    NLPPlugin,
    FormatPlugin,
    PluginMeta,
    PluginType,
)

# 导入所有插件实现以触发元类自动注册
from src.plugins.stt import faster_whisper  # noqa: F401
from src.plugins.nlp import tfidf  # noqa: F401
from src.plugins.formats import srt, txt, vtt, docx  # noqa: F401

__all__ = ["STTPlugin", "NLPPlugin", "FormatPlugin", "PluginMeta", "PluginType"]
