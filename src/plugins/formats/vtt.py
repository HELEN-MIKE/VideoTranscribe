"""VTT (WebVTT) 字幕格式导出插件"""

from typing import List

from src.core.logger import get_logger
from src.plugins.base import FormatPlugin, PluginType, SubtitleSegment

logger = get_logger(__name__)


class VTTPlugin(FormatPlugin):
    """WebVTT 字幕格式导出器"""

    _PLUGIN_TYPE = PluginType.FORMAT
    _PLUGIN_ID = "vtt"

    def export(
        self,
        segments: List[SubtitleSegment],
        output_path: str,
        **kwargs,
    ) -> bool:
        with open(output_path, "w", encoding="utf-8") as f:
            # WebVTT 头
            f.write("WEBVTT\n\n")
            for seg in segments:
                start = self._format_timestamp(seg.start)
                end = self._format_timestamp(seg.end)
                speaker = f"<v {seg.speaker}>" if seg.speaker else ""
                # 移除可能引起问题的 HTML 标签
                text = seg.text.replace("<", "&lt;").replace(">", "&gt;")
                f.write(f"{seg.index}\n{start} --> {end}\n{speaker}{text}\n\n")
        logger.info(f"VTT 导出完成: {output_path}")
        return True

    @staticmethod
    def _format_timestamp(seconds: float) -> str:
        """将秒数格式化为 WebVTT 时间戳 HH:MM:SS.mmm"""
        h = int(seconds // 3600)
        m = int((seconds % 3600) // 60)
        s = int(seconds % 60)
        ms_val = int((seconds - int(seconds)) * 1000)
        return f"{h:02d}:{m:02d}:{s:02d}.{ms_val:03d}"

    def get_supported_formats(self) -> List[str]:
        return ["vtt"]

    def get_format_name(self) -> str:
        return "WebVTT 字幕 (.vtt)"
