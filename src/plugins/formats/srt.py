"""SRT 字幕格式导出插件"""

from typing import List

from src.core.logger import get_logger
from src.plugins.base import FormatPlugin, PluginType, SubtitleSegment

logger = get_logger(__name__)


class SRTPlugin(FormatPlugin):
    """SRT (SubRip Text) 字幕格式导出器"""

    _PLUGIN_TYPE = PluginType.FORMAT
    _PLUGIN_ID = "srt"

    def export(
        self,
        segments: List[SubtitleSegment],
        output_path: str,
        **kwargs,
    ) -> bool:
        with open(output_path, "w", encoding="utf-8") as f:
            for seg in segments:
                # SRT 时间格式: HH:MM:SS,mmm --> HH:MM:SS,mmm
                start = self._format_timestamp(seg.start, sep=",", ms=True)
                end = self._format_timestamp(seg.end, sep=",", ms=True)
                speaker = f"[{seg.speaker}] " if seg.speaker else ""
                f.write(f"{seg.index}\n{start} --> {end}\n{speaker}{seg.text}\n\n")
        logger.info(f"SRT 导出完成: {output_path}")
        return True

    @staticmethod
    def _format_timestamp(seconds: float, sep: str = ",", ms: bool = True) -> str:
        """将秒数格式化为 SRT 时间戳 HH:MM:SS,mmm"""
        h = int(seconds // 3600)
        m = int((seconds % 3600) // 60)
        s = int(seconds % 60)
        ms_val = int((seconds - int(seconds)) * 1000)
        if ms:
            return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms_val:03d}"
        return f"{h:02d}:{m:02d}:{s:02d}"

    def get_supported_formats(self) -> List[str]:
        return ["srt"]

    def get_format_name(self) -> str:
        return "SRT 字幕 (.srt)"
