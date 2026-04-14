"""
转录服务

封装 STT 插件，提供同步/流式转录能力，是整个应用的核心业务服务。
"""

import asyncio
from pathlib import Path
from typing import Optional, Callable, List

from src.core.logger import get_logger
from src.core.config import AppConfig
from src.core.exceptions import TranscriptionError, ModelLoadError
from src.plugins.base import (
    STTPlugin,
    PluginRegistry,
    TranscriptionResult as _TR,
    SubtitleSegment,
)

logger = get_logger(__name__)


class TranscriberService:
    """
    转录服务

    提供两种转录模式：
    - transcribe(): 批量转录（适合小文件）
    - transcribe_stream(): 流式转录（适合边播边转）
    """

    def __init__(self, config: AppConfig) -> None:
        self._config = config
        self._registry = PluginRegistry()
        self._plugin: Optional[STTPlugin] = None
        self._is_transcribing = False
        self._is_streaming = False

        # 已产生的字幕片段（用于流式模式）
        self._segments: List[SubtitleSegment] = []

    # ─── 公开接口 ────────────────────────────────────────────

    def load_plugin(self, plugin_id: str = "faster_whisper") -> None:
        """加载 STT 插件"""
        if self._plugin is not None:
            return

        try:
            self._plugin = self._registry.get_stt_plugin(plugin_id)
            self._plugin.load_model(
                model_name=self._config.whisper_model,
                model_dir=self._config.model_dir,
                use_gpu=self._config.use_gpu,
            )
            logger.info(f"STT 插件加载完成: {plugin_id}")
        except Exception as e:
            logger.error(f"STT 插件加载失败: {e}")
            raise ModelLoadError(f"STT 插件加载失败: {e}")

    def transcribe(
        self,
        audio_path: str,
        language: str = "auto",
        progress_callback: Optional[Callable[[float], None]] = None,
    ) -> _TR:
        """
        批量转录音频文件。

        Args:
            audio_path: 音频文件路径
            language: 语言，"auto" 自动检测
            progress_callback: 进度回调函数，参数为 0.0~1.0

        Returns:
            TranscriptionResult 转录结果
        """
        if self._plugin is None:
            self.load_plugin()

        self._is_transcribing = True
        try:
            result = self._plugin.transcribe(
                audio_path=audio_path,
                language=language,
                beam_size=self._config.transcription_beam_size,
                word_timestamps=self._config.transcription_word_timestamps,
            )
            logger.info(
                f"转录完成: {audio_path}, "
                f"语言={result.language}, "
                f"片段数={len(result.segments)}"
            )
            return result
        except Exception as e:
            logger.error(f"转录失败: {e}")
            raise TranscriptionError(f"转录失败: {e}")
        finally:
            self._is_transcribing = False

    def transcribe_stream(
        self,
        audio_path: str,
        language: str = "auto",
        on_segment: Optional[Callable[[SubtitleSegment], None]] = None,
        on_progress: Optional[Callable[[float], None]] = None,
        watch_timeout: float = 120.0,
    ) -> List[SubtitleSegment]:
        """
        流式转录（边播边转）。

        Args:
            audio_path: 音频文件路径
            language: 语言
            on_segment: 每个字幕片段产生时的回调
            on_progress: 进度回调（0.0~1.0）
            watch_timeout: 增量 watcher 无新数据时的退出超时（秒）

        Yields:
            SubtitleSegment 实时产生的字幕片段
        """
        if self._plugin is None:
            self.load_plugin()

        self._is_streaming = True
        self._segments = []
        try:
            for segment in self._plugin.stream_transcribe(
                audio_path=audio_path,
                language=language,
                chunk_seconds=self._config.stream_chunk_seconds,
                watch_timeout=watch_timeout,
            ):
                if not self._is_streaming:
                    break

                # 补充序号
                segment.index = len(self._segments) + 1
                self._segments.append(segment)

                if on_segment:
                    on_segment(segment)

                if on_progress:
                    # 以片段数估算进度，上限 99%，完成时回调方会设为 100%
                    progress = min(len(self._segments) / 50.0, 0.99)
                    on_progress(progress)

            if on_progress:
                on_progress(1.0)

            logger.info(f"流式转录完成，共 {len(self._segments)} 个片段")
            return self._segments

        except Exception as e:
            logger.error(f"流式转录失败: {e}")
            raise TranscriptionError(f"流式转录失败: {e}")
        finally:
            self._is_streaming = False

    def stop(self) -> None:
        """停止当前的转录/流式转录"""
        self._is_transcribing = False
        self._is_streaming = False
        logger.info("转录服务已停止")

    @property
    def is_transcribing(self) -> bool:
        return self._is_transcribing or self._is_streaming

    @property
    def segments(self) -> List[SubtitleSegment]:
        """当前已产生的字幕片段"""
        return self._segments.copy()
