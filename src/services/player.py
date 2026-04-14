"""
播放器服务

封装 mpv，提供视频/音频播放能力，支持精确时间同步和字幕叠加。
"""

import time
from pathlib import Path
from typing import Callable, Optional

from PySide6 import QtCore

from src.core.logger import get_logger
from src.core.config import AppConfig
from src.core.exceptions import PlayerError, UnsupportedFormatError

logger = get_logger(__name__)

# 支持的视频格式
SUPPORTED_VIDEO_FORMATS = {".mp4", ".avi", ".mkv", ".mov", ".webm", ".flv"}
SUPPORTED_AUDIO_FORMATS = {".mp3", ".wav", ".flac", ".aac", ".m4a", ".ogg"}


class PlayerService(QtCore.QObject):
    """
    播放器服务（Qt 信号驱动）。

    封装 mpv player，提供：
    - 视频/音频播放控制
    - 精确时间同步（毫秒级）
    - 字幕叠加渲染
    - 播放进度回调
    """

    # ─── Qt 信号定义 ────────────────────────────────────────

    # 当前播放时间变化（秒）
    time_changed = QtCore.Signal(float)
    # 播放状态变化：0=停止 1=播放 2=暂停
    state_changed = QtCore.Signal(int)
    # 播放结束
    playback_finished = QtCore.Signal()
    # 加载完成
    media_loaded = QtCore.Signal(float)  # 发送总时长
    # 错误信号
    error_occurred = QtCore.Signal(str)

    def __init__(self, config: AppConfig) -> None:
        super().__init__()
        self._config = config
        self._mpv: Optional[object] = None
        self._state = 0  # 0=stopped, 1=playing, 2=paused
        self._current_file: Optional[str] = None
        self._duration: float = 0.0
        self._is_video: bool = False

        # 定时器：轮询播放时间（mpv 的回调在独立线程，不适合直接更新 Qt UI）
        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(100)  # 100ms 轮询
        self._timer.timeout.connect(self._on_timer_tick)

    # ─── 初始化 ─────────────────────────────────────────────

    def _init_mpv(self) -> None:
        """延迟初始化 mpv player（不设置 wid，视频窗口由 UI 层控制）"""
        if self._mpv is not None:
            return

        try:
            import mpv
            self._mpv = mpv.MPV(
                loglevel="warn",
                keep_open="yes",
                # 禁用内置 OSC，避免遮挡自定义字幕叠加
                osc="no",
                # 禁用内置字幕渲染，由 Qt overlay 层接管
                sid="no",
                # 静音（避免 macOS 首次播放爆音）
                volume=100,
            )
            # 设置回调
            self._mpv.observe_property("time-pos", self._on_mpv_time_pos)
            self._mpv.event_callback("end-file")(self._on_mpv_end_file)
            logger.info("mpv 播放器初始化完成")
        except Exception as e:
            logger.error(f"mpv 初始化失败: {e}")
            raise PlayerError(f"mpv 初始化失败: {e}")

    def attach_to_widget(self, widget) -> None:
        """
        将 mpv 绑定到 Qt widget 的窗口 ID。

        必须在 widget 可见后调用（在 macOS 上 winId() 依赖 widget 窗口已创建）。
        Qt 中通过 QWidget.winId() 隐式触发窗口创建。

        Args:
            widget: QWidget 实例
        """
        self._init_mpv()
        if self._mpv is not None:
            # winId() 在 macOS 上需要 widget 窗口已创建
            # 先触发窗口创建，再获取 winId
            widget.winId()
            self._mpv.wid = str(int(widget.winId()))
            logger.debug(f"mpv 已绑定到 widget winId={widget.winId()}")

    # ─── 媒体加载 ───────────────────────────────────────────

    def load(self, file_path: str) -> bool:
        """
        加载媒体文件（异步，不阻塞主线程）。

        加载完成后通过 media_loaded 信号通知，时长作为参数。

        Args:
            file_path: 文件路径

        Returns:
            True 成功启动加载流程，False 文件不存在/不支持
        """
        path = Path(file_path)
        suffix = path.suffix.lower()

        if not path.exists():
            self.error_occurred.emit(f"文件不存在: {file_path}")
            return False

        if suffix not in SUPPORTED_VIDEO_FORMATS | SUPPORTED_AUDIO_FORMATS:
            raise UnsupportedFormatError(
                f"不支持的格式: {suffix}",
                details=f"支持的视频: {SUPPORTED_VIDEO_FORMATS}, "
                        f"音频: {SUPPORTED_AUDIO_FORMATS}",
            )

        self._init_mpv()
        self._current_file = str(path)
        self._is_video = suffix in SUPPORTED_VIDEO_FORMATS

        try:
            self._mpv.play(self._current_file)
            # 异步等待 duration 就绪，通过 QTimer + observe_property 实现
            self._start_duration_watcher()
            logger.info(f"媒体加载已启动: {path.name}")
            return True
        except Exception as e:
            logger.error(f"媒体加载失败: {e}")
            self.error_occurred.emit(str(e))
            return False

    def _start_duration_watcher(self, timeout: float = 8.0) -> None:
        """
        使用 QTimer + observe_property 异步等待 duration，避免阻塞主线程。
        """
        self._duration = 0.0
        self._duration_start_time = time.time()
        self._duration_timeout = timeout
        self._duration_finished = False  # 防重入标志

        # 保存 handler 引用，以便后续 unobserve
        self._duration_handler = self._on_mpv_duration

        # 观察 duration 属性，mpv 加载完成后会自动更新
        self._mpv.observe_property("duration", self._duration_handler)

        # 启动定时器轮询（兜底，observe_property 回调可能不触发）
        self._duration_timer = QtCore.QTimer(self)
        self._duration_timer.setInterval(200)
        self._duration_timer.timeout.connect(self._poll_duration)
        self._duration_timer.start()

    def _poll_duration(self) -> None:
        """定时器回调：检测 duration 是否就绪"""
        if self._duration_finished:
            return
        dur = self._mpv.duration if self._mpv else None
        if dur is not None and dur > 0:
            self._finish_duration_loading(float(dur))
            return
        # 超时检测
        if time.time() - self._duration_start_time > self._duration_timeout:
            logger.warning("等待 mpv duration 超时，使用默认值")
            self._finish_duration_loading(0.0)

    def _on_mpv_duration(self, name: str, value) -> None:
        """mpv duration 属性变化回调（可能在主线程外调用）"""
        if value is not None and value > 0:
            # 通过 Qt 信号延迟到主线程处理，避免线程安全问题
            QtCore.QTimer.singleShot(0, lambda v=value: self._finish_duration_loading(float(v)))

    def _finish_duration_loading(self, duration: float) -> None:
        """完成加载：停止定时器，发送信号"""
        if self._duration_finished:
            return
        self._duration_finished = True

        if hasattr(self, "_duration_timer") and self._duration_timer.isActive():
            self._duration_timer.stop()
        if self._mpv is not None and hasattr(self, "_duration_handler"):
            self._mpv.unobserve_property("duration", self._duration_handler)
        self._duration = duration
        self.media_loaded.emit(duration)
        logger.info(
            f"媒体加载完成: {Path(self._current_file).name}, "
            f"类型={'视频' if self._is_video else '音频'}, "
            f"时长={duration:.1f}s"
        )

    # ─── 播放控制 ───────────────────────────────────────────

    def play(self) -> None:
        """开始/继续播放"""
        if self._mpv is None:
            return
        self._mpv.pause = False
        self._set_state(1)
        self._timer.start()

    def pause(self) -> None:
        """暂停播放"""
        if self._mpv is None:
            return
        self._mpv.pause = True
        self._set_state(2)

    def stop(self) -> None:
        """停止播放"""
        if self._mpv is None:
            return
        self._mpv.stop()
        self._set_state(0)
        self._timer.stop()

    def seek(self, time_seconds: float) -> None:
        """
        跳转到指定时间。

        Args:
            time_seconds: 目标时间（秒）
        """
        if self._mpv is None:
            return
        self._mpv.seek(time_seconds, "absolute")

    def seek_relative(self, delta_seconds: float) -> None:
        """相对跳转"""
        if self._mpv is None:
            return
        self._mpv.seek(delta_seconds, "relative")

    # ─── 属性 ───────────────────────────────────────────────

    @property
    def duration(self) -> float:
        """媒体总时长（秒）"""
        return self._duration

    @property
    def current_time(self) -> float:
        """当前播放时间（秒）"""
        if self._mpv is None:
            return 0.0
        return self._mpv.time_pos or 0.0

    @property
    def state(self) -> int:
        """播放状态: 0=停止, 1=播放, 2=暂停"""
        return self._state

    @property
    def is_video(self) -> bool:
        """是否为视频文件"""
        return self._is_video

    @property
    def current_file(self) -> str | None:
        """当前加载的文件路径"""
        return self._current_file

    def get_supported_formats(self) -> dict:
        """返回支持的格式"""
        return {
            "video": sorted(SUPPORTED_VIDEO_FORMATS),
            "audio": sorted(SUPPORTED_AUDIO_FORMATS),
        }

    # ─── 内部方法 ───────────────────────────────────────────

    def _set_state(self, state: int) -> None:
        if self._state != state:
            self._state = state
            self.state_changed.emit(state)

    def _on_timer_tick(self) -> None:
        """定时器回调：更新当前播放时间"""
        if self._state == 1 and self._mpv is not None:
            t = self._mpv.time_pos
            if t is not None:
                self.time_changed.emit(float(t))

    def _on_mpv_time_pos(self, name: str, value) -> None:
        """mpv time-pos 属性变化回调（主线程外）"""
        if value is not None:
            # 通过 Qt 信号线程安全地传递到主线程
            self.time_changed.emit(float(value))

    def _on_mpv_end_file(self, event) -> None:
        """mpv 文件播放结束回调"""
        self._timer.stop()
        self._set_state(0)
        self.playback_finished.emit()

    def shutdown(self) -> None:
        """关闭播放器，释放资源"""
        self._timer.stop()
        if self._mpv is not None:
            self._mpv.terminate()
            self._mpv = None
            logger.info("mpv 播放器已关闭")
