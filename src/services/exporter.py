"""
导出服务

支持 SRT / VTT / TXT / Word 等多种格式的字幕导出。
"""

from pathlib import Path
from typing import List

from src.core.logger import get_logger
from src.core.config import AppConfig
from src.core.exceptions import ExportError, ExportFormatError
from src.plugins.base import FormatPlugin, PluginRegistry, SubtitleSegment

logger = get_logger(__name__)

# 已注册的格式插件映射
_FORMAT_PLUGIN_MAP = {
    "srt": "srt",
    "vtt": "vtt",
    "txt": "txt",
    "docx": "docx",
}


class ExporterService:
    """导出服务"""

    def __init__(self, config: AppConfig) -> None:
        self._config = config
        self._registry = PluginRegistry()
        self._plugins: dict[str, FormatPlugin] = {}

    def _get_plugin(self, fmt: str) -> FormatPlugin:
        """懒加载格式插件"""
        if fmt not in self._plugins:
            plugin_id = _FORMAT_PLUGIN_MAP.get(fmt)
            if plugin_id is None:
                raise ExportFormatError(f"不支持的导出格式: {fmt}")
            self._plugins[fmt] = self._registry.get_format_plugin(plugin_id)
        return self._plugins[fmt]

    def export(
        self,
        segments: List[SubtitleSegment],
        output_path: str,
        fmt: str | None = None,
    ) -> str:
        """
        导出字幕到文件。

        Args:
            segments: 字幕片段列表
            output_path: 输出文件路径（不含格式后缀则自动添加）
            fmt: 格式，"srt" | "vtt" | "txt" | "docx"，默认取配置值

        Returns:
            实际输出的文件路径

        Raises:
            ExportError: 导出失败
        """
        if fmt is None:
            fmt = self._config.default_export_format

        # 自动补全后缀
        output_path = Path(output_path)
        if output_path.suffix.lower() not in [f".{fmt}"]:
            output_path = output_path.with_suffix(f".{fmt}")

        plugin = self._get_plugin(fmt)

        try:
            plugin.export(segments, str(output_path))
            logger.info(f"导出成功: {output_path} (格式: {fmt})")
            return str(output_path)
        except Exception as e:
            logger.error(f"导出失败: {e}")
            raise ExportError(f"导出失败: {e}")

    def get_supported_formats(self) -> List[str]:
        """返回所有支持的导出格式"""
        return list(_FORMAT_PLUGIN_MAP.keys())
