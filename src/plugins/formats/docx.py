"""Word (.docx) 格式导出插件"""

from typing import List

from src.core.logger import get_logger
from src.plugins.base import FormatPlugin, PluginType, SubtitleSegment

logger = get_logger(__name__)


class DOCXPlugin(FormatPlugin):
    """Word 文档格式导出器"""

    _PLUGIN_TYPE = PluginType.FORMAT
    _PLUGIN_ID = "docx"

    def export(
        self,
        segments: List[SubtitleSegment],
        output_path: str,
        **kwargs,
    ) -> bool:
        try:
            import docx
            from docx.shared import Pt, RGBColor
            from docx.enum.text import WD_ALIGN_PARAGRAPH
        except ImportError:
            logger.error("python-docx 未安装，无法导出 Word 格式")
            logger.info("请运行: pip install python-docx")
            raise ImportError("需要安装 python-docx: pip install python-docx")

        doc = docx.Document()

        # 标题
        title = doc.add_heading("VideoTranscribe 字幕文档", level=1)
        title.alignment = WD_ALIGN_PARAGRAPH.CENTER

        # 统计信息
        total_duration = max((s.end for s in segments), default=0)
        info_para = doc.add_paragraph()
        info_para.add_run(f"总片段数: {len(segments)}  |  ")
        info_para.add_run(f"总时长: {self._format_time(total_duration)}")
        info_para.alignment = WD_ALIGN_PARAGRAPH.CENTER

        doc.add_paragraph()  # 空行

        # 分隔线（用空段落代替）
        doc.add_paragraph("─" * 50)

        # 字幕内容
        for seg in segments:
            p = doc.add_paragraph()

            # 时间戳（蓝灰色）
            ts_run = p.add_run(f"[{self._format_time(seg.start)} → {self._format_time(seg.end)}]")
            ts_run.font.size = Pt(9)
            ts_run.font.color.rgb = RGBColor(0x71, 0x80, 0x96)

            # 发言人（如果存在）
            if seg.speaker:
                sp_run = p.add_run(f"  [{seg.speaker}]")
                sp_run.font.bold = True
                sp_run.font.color.rgb = RGBColor(0x4A, 0x90, 0xE2)

            p.add_run(f"\n{seg.text}")

        # 保存
        doc.save(output_path)
        logger.info(f"DOCX 导出完成: {output_path}")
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
        return ["docx"]

    def get_format_name(self) -> str:
        return "Word 文档 (.docx)"
