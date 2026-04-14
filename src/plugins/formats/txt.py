"""TXT 纯文本格式导出插件"""

from typing import List

from src.core.logger import get_logger
from src.plugins.base import FormatPlugin, PluginType, SubtitleSegment

logger = get_logger(__name__)


class TXTPlugin(FormatPlugin):
    """纯文本格式导出器"""

    _PLUGIN_TYPE = PluginType.FORMAT
    _PLUGIN_ID = "txt"

    def export(
        self,
        segments: List[SubtitleSegment],
        output_path: str,
        **kwargs,
    ) -> bool:
        include_timestamps = kwargs.get("include_timestamps", True)

        with open(output_path, "w", encoding="utf-8") as f:
            for seg in segments:
                if include_timestamps:
                    start = self._format_time(seg.start)
                    speaker = f"[{seg.speaker}] " if seg.speaker else ""
                    f.write(f"[{start}] {speaker}{seg.text}\n")
                else:
                    f.write(f"{seg.text}\n")
        logger.info(f"TXT 导出完成: {output_path}")
        return True

    @staticmethod
    def _format_time(seconds: float) -> str:
        h = int(seconds // 3600)
        m = int((seconds % 3600) // 60)
        s = int(seconds % 60)
        if h > 0:
            return f"{h:02d}:{m:02d}:{s:02d}"
        return f"{m:02d}:{s:02d}"

    def get_supported_formats(self) -> List[str]:
        return ["txt"]

    def get_format_name(self) -> str:
        return "纯文本 (.txt)"
