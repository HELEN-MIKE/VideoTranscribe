"""
faster-whisper STT 插件实现

基于 faster-whisper 库（OpenAI Whisper 的 CTranslate2 优化版），
提供批量转录和流式转录两种模式。
"""

import os
import time
import wave as wave_module
import tempfile
from pathlib import Path
from typing import List, Iterator, Optional

from src.core.logger import get_logger
from src.core.exceptions import ModelLoadError, ModelDownloadError
from src.plugins.base import STTPlugin, PluginType, SubtitleSegment, TranscriptionResult

logger = get_logger(__name__)

# ── 国内镜像配置 ────────────────────────────────────────────
# Hugging Face Hub 在国内直连经常超时，使用 hf-mirror.com 镜像
# 注意：load_model() 中每次调用时检测，而非模块导入时，
# 确保用户在运行前设置的代理/HF_ENDPOINT 能被正确读取。


def _get_hf_endpoint() -> str | None:
    """运行时检测 HuggingFace 端点，优先使用镜像加速下载"""
    # 用户显式指定了端点，优先使用
    explicit = os.environ.get("HF_ENDPOINT") or os.environ.get("HF_MIRROR")
    if explicit:
        return explicit
    # 默认使用 hf-mirror.com 国内镜像（对代理不可达 HuggingFace 的情况做兜底）
    return "https://hf-mirror.com"


# ── 全局超时配置 ────────────────────────────────────────────
# huggingface_hub 下载超时（秒），镜像速度慢需要设长一些
_HF_DOWNLOAD_TIMEOUT = int(os.environ.get("HF_DOWNLOAD_TIMEOUT", "600"))
os.environ.setdefault("HF_HUB_DOWNLOAD_TIMEOUT", str(_HF_DOWNLOAD_TIMEOUT))


class FasterWhisperPlugin(STTPlugin):
    """
    faster-whisper 语音识别插件。

    特性：
    - 基于 CTranslate2 优化，CPU 推理速度比原版 Whisper 快 4-5 倍
    - 支持 GPU (CUDA) 加速
    - 支持批量和流式两种转录模式
    - 模型按需下载到本地目录
    """

    _PLUGIN_TYPE = PluginType.STT
    _PLUGIN_ID = "faster_whisper"

    def __init__(self) -> None:
        self._model = None
        self._model_name: str = ""
        self._model_dir: str = ""
        self._is_loaded: bool = False
        self._use_gpu: str = "auto"
        self._last_wav_size: int = 0  # 用于流式转录的文件位置跟踪

    def load_model(
        self,
        model_name: str = "base",
        model_dir: str = "",
        use_gpu: str = "auto",
    ) -> bool:
        """
        加载 faster-whisper 模型。

        Args:
            model_name: 模型规模，"tiny" | "base" | "small" | "medium" | "large"
            model_dir: 模型缓存目录
            use_gpu: "auto" | "cuda" | "cpu"

        Returns:
            True 加载成功
        """
        if self._is_loaded and self._model_name == model_name:
            return True

        self._model_name = model_name
        self._model_dir = model_dir
        self._use_gpu = use_gpu

        try:
            from faster_whisper import WhisperModel

            # ── 运行时检测并设置下载端点 ──
            hf_endpoint = _get_hf_endpoint()
            if hf_endpoint:
                os.environ["HF_ENDPOINT"] = hf_endpoint
                logger.info(f"使用端点下载模型: {hf_endpoint}")
            else:
                logger.info("使用系统代理连接 Hugging Face Hub")

            # 检查模型是否已缓存
            model_cache_dir = Path(model_dir) / f"ct2fast-whisper-{model_name}"
            if model_cache_dir.exists():
                logger.info(f"检测到本地缓存模型: {model_cache_dir}，跳过下载")
                use_local = True
            else:
                logger.info(f"本地缓存未找到，将从 {hf_endpoint or 'Hugging Face Hub'} 下载模型")
                use_local = False

            # 确定设备
            device = "cuda" if self._use_gpu == "cuda" else "cpu"
            compute_type = "float16" if device == "cuda" else "int8"

            logger.info(
                f"加载 Whisper 模型: {model_name}, "
                f"设备: {device}, 计算类型: {compute_type}"
            )

            self._model = WhisperModel(
                model_name,
                device=device,
                compute_type=compute_type,
                download_root=model_dir,
                local_files_only=use_local,
            )
            self._is_loaded = True
            logger.info(f"Whisper 模型加载完成: {model_name}")
            return True

        except Exception as e:
            error_msg = str(e)
            if any(kw in error_msg.lower() for kw in ["download", "timeout", "connect", "network", "404", "not found", "snapshot"]):
                hint = (
                    f"\n\n可能原因与解决方案：\n"
                    f"1. 网络慢导致超时（常见于国内下载）：\n"
                    f"   镜像速度约 10MB/s，tiny 模型 ~75MB 约需 8 分钟\n"
                    f"   可尝试加大超时：export HF_DOWNLOAD_TIMEOUT=1200\n"
                    f"2. 手动下载模型到 {model_dir}：\n"
                    f"   模型下载地址: https://huggingface.co/Systran/faster-whisper-{model_name}\n"
                    f"   下载后放入 ~/.videotranscribe/models/ct2fast-whisper-{model_name}/\n"
                )
                raise ModelDownloadError(
                    f"模型下载失败（网络超时）: {model_name}",
                    details=hint,
                )
            raise ModelLoadError(f"模型加载失败: {error_msg}")

    def transcribe(
        self,
        audio_path: str,
        language: str = "auto",
        **kwargs,
    ) -> TranscriptionResult:
        """
        批量转录音频文件。

        Args:
            audio_path: 音频文件路径
            language: 语言，"auto" 自动检测

        Returns:
            TranscriptionResult 转录结果
        """
        if not self._is_loaded:
            raise ModelLoadError("模型未加载，请先调用 load_model()")

        beam_size = kwargs.get("beam_size", 5)
        word_timestamps = kwargs.get("word_timestamps", True)

        logger.info(f"开始批量转录: {audio_path}")

        # 执行转录
        segments, info = self._model.transcribe(
            audio_path,
            language=None if language == "auto" else language,
            beam_size=beam_size,
            word_timestamps=word_timestamps,
        )

        # 转换为 SubtitleSegment 列表
        result_segments: List[SubtitleSegment] = []
        for i, seg in enumerate(segments):
            result_segments.append(
                SubtitleSegment(
                    index=i + 1,
                    start=seg.start,
                    end=seg.end,
                    text=seg.text.strip(),
                    speaker=None,
                )
            )

        # 拼接完整文本
        full_text = " ".join(s.text for s in result_segments)

        logger.info(
            f"批量转录完成: {len(result_segments)} 个片段, "
            f"语言: {info.language} ({info.language_probability:.0%})"
        )

        return TranscriptionResult(
            text=full_text,
            segments=result_segments,
            language=info.language,
            duration=info.duration or 0.0,
        )

    def stream_transcribe(
        self,
        audio_path: str,
        language: str = "auto",
        chunk_seconds: float = 2.0,
        watch_timeout: float = 5.0,
    ) -> Iterator[SubtitleSegment]:
        """
        流式转录：持续读取音频文件尾部新内容并转录。

        工作原理：
        1. 读取整个文件进行初始转录（作为基准）
        2. 启动增量 watcher，监控 WAV 文件尾部增长
        3. 每次检测到新数据，写入临时分片文件并转录
        4. 无新数据超过 watch_timeout 秒后自动退出

        适用于：
        - 网络视频模式（边录制边转录，<3s 延迟）
        - 本地文件模式（边播放边转录，同步字幕）

        Args:
            audio_path: 音频文件路径
            language: 语言，"auto" 自动检测
            chunk_seconds: 每次处理的音频分片时长（秒），越小延迟越低
            watch_timeout: 增量 watcher 无新数据时的退出超时（秒）

        Yields:
            SubtitleSegment 实时产生的字幕片段
        """
        if not self._is_loaded:
            raise ModelLoadError("模型未加载，请先调用 load_model()")

        import tempfile
        wav_path = Path(audio_path)
        if not wav_path.exists():
            raise FileNotFoundError(f"音频文件不存在: {audio_path}")

        # ── 第一步：完整文件转录（批量模式，速度快且准确率高）─
        self._last_wav_size = 0
        base_end = 0.0

        logger.info(f"开始流式转录: {audio_path}")
        result = self.transcribe(audio_path, language=language)
        self._last_wav_size = wav_path.stat().st_size

        for seg in result.segments:
            seg.index = -1  # 标记为待编号（调用方填充）
            base_end = seg.end
            yield seg

        # ── 第二步：增量 watcher（实时追加内容时使用）─
        logger.debug(
            f"批量转录完成（{len(result.segments)} 个片段），"
            f"文件大小={self._last_wav_size} bytes，"
            "进入增量监听模式"
        )

        # 增量模式：检测文件尾部增长，无新数据超过 watch_timeout 则退出
        poll_interval = max(0.5, chunk_seconds / 2)  # 至少 0.5s
        watch_end_time = base_end  # 已处理的时间点（秒）
        last_new_data_time = time.time()  # 上次发现新数据的时刻

        while True:
            time.sleep(poll_interval)

            if not wav_path.exists():
                break

            current_size = wav_path.stat().st_size
            if current_size <= self._last_wav_size:
                # 无新数据，检查是否超时
                if time.time() - last_new_data_time > watch_timeout:
                    logger.debug(f"增量 watcher 超时（{watch_timeout}s 无新数据），退出")
                    break
                continue

            try:
                # 读取新增的音频数据
                with wave_module.open(str(wav_path), "rb") as wf:
                    sample_rate = wf.getframerate()
                    channels = wf.getnchannels()
                    sampwidth = wf.getsampwidth()
                    total_frames = wf.getnframes()

                    # 计算当前总时长（秒）
                    current_duration = total_frames / sample_rate
                    if current_duration <= watch_end_time + 0.1:
                        # 新内容不足，检查超时
                        if time.time() - last_new_data_time > watch_timeout:
                            logger.debug(f"增量 watcher 超时（{watch_timeout}s 无新数据），退出")
                            break
                        continue

                    # 读取最后 chunk_seconds 的音频数据
                    # 加入 0.5s 重叠，避免截断句首/句尾
                    read_start = max(
                        0,
                        int((watch_end_time - 0.5) * sample_rate)
                    )
                    read_frames = int((chunk_seconds + 0.5) * sample_rate)
                    wf.setpos(read_start)
                    new_frames = wf.readframes(read_frames)

                if len(new_frames) < sampwidth * channels:
                    continue

                # 写入临时分片文件
                tmp_path = Path(tempfile.gettempdir()) / f"vt_stream_{int(time.time() * 1000)}.wav"
                with wave_module.open(str(tmp_path), "wb") as out_wf:
                    out_wf.setnchannels(channels)
                    out_wf.setsampwidth(sampwidth)
                    out_wf.setframerate(sample_rate)
                    out_wf.writeframes(new_frames)

                # 转录分片（相对时间，需要校正为全局时间）
                local_segments, _ = self._model.transcribe(
                    str(tmp_path),
                    language=None if language == "auto" else language,
                    beam_size=5,
                )

                for seg in local_segments:
                    # 校正时间戳（加上已处理时长）
                    abs_start = watch_end_time + seg.start
                    abs_end = watch_end_time + seg.end
                    if abs_start < watch_end_time - 0.3:
                        # 忽略重叠区域
                        continue
                    yield SubtitleSegment(
                        index=-1,
                        start=abs_start,
                        end=abs_end,
                        text=seg.text.strip(),
                    )
                    watch_end_time = abs_end

                self._last_wav_size = current_size
                last_new_data_time = time.time()  # 重置超时计时器

                # 清理临时文件
                try:
                    tmp_path.unlink()
                except Exception:
                    pass

            except Exception as e:
                logger.error(f"增量 watcher 异常: {e}")
                continue

    def get_supported_languages(self) -> List[str]:
        """faster-whisper 支持 99 种语言，返回 ISO 代码列表"""
        return [
            "auto", "af", "am", "ar", "as", "az", "ba", "be", "bg",
            "bn", "bo", "br", "bs", "ca", "cs", "cy", "da", "de", "el",
            "en", "es", "et", "eu", "fa", "fi", "fo", "fr", "gl", "gu",
            "ha", "haw", "he", "hi", "hr", "ht", "hu", "hy", "id", "is",
            "it", "ja", "jw", "ka", "kk", "km", "kn", "ko", "la", "lb",
            "ln", "lo", "lt", "lv", "mg", "mi", "mk", "ml", "mn", "mr",
            "ms", "mt", "my", "ne", "nl", "nn", "no", "oc", "pa", "pl",
            "ps", "pt", "ro", "ru", "sa", "sd", "si", "sk", "sl", "sm",
            "sn", "so", "sq", "sr", "su", "sv", "sw", "ta", "te", "tg",
            "th", "tk", "tl", "tr", "tt", "uk", "ur", "uz", "vi", "yi",
            "yo", "zh",
        ]

    def is_model_loaded(self) -> bool:
        return self._is_loaded

    def unload_model(self) -> None:
        """卸载模型，释放内存"""
        self._model = None
        self._is_loaded = False
        logger.info("Whisper 模型已卸载")
