"""
音频录制服务

支持 macOS / Windows / Linux 的系统音频录制（音频回路）。
macOS 需要安装 BlackHole 虚拟声卡，Windows 10+ 使用 WASAPI loopback，
Linux 使用 PulseAudio/ALSA loopback。

macOS BlackHole 安装指引：
  1. 安装 Homebrew: /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
  2. 安装 BlackHole: brew install blackhole-2ch
  3. 在 macOS 系统声音设置中将"输出"路由到 BlackHole
  4. 本应用中选择 BlackHole 设备即可录制系统音频
"""

import os
import sys
import time
import tempfile
import threading
import platform
import struct
import wave as wave_module
from enum import Enum
from pathlib import Path
from typing import Callable, Optional

from PySide6 import QtCore

from src.core.logger import get_logger
from src.core.config import AppConfig
from src.core.exceptions import (
    AudioError,
    AudioDeviceNotFoundError,
    AudioPermissionError,
)

logger = get_logger(__name__)


class RecorderState(Enum):
    """录制状态枚举"""
    READY = "ready"
    RECORDING = "recording"
    PAUSED = "paused"
    COMPLETED = "completed"
    ERROR = "error"


class AudioRecorderService(QtCore.QObject):
    """
    系统音频录制服务（Qt 信号驱动）。

    通过 sounddevice 库录制系统音频回路（system audio loopback）。
    录制过程中音频数据实时写入临时 WAV 文件，供 STT 服务增量读取。

    macOS: 需要 BlackHole (https://github.com/ExistentialAudio/BlackHole)
    Windows: 使用 WASAPI loopback（内置，无需额外安装）
    Linux: 使用 PulseAudio monitor 或 ALSA loop
    """

    # ─── Qt 信号 ────────────────────────────────────────────

    state_changed = QtCore.Signal(str)     # RecorderState 值
    duration_changed = QtCore.Signal(float) # 已录制时长（秒）
    audio_data_ready = QtCore.Signal(str)   # 临时文件路径更新
    error_occurred = QtCore.Signal(str)

    def __init__(self, config: AppConfig) -> None:
        super().__init__()
        self._config = config
        self._state = RecorderState.READY
        self._device_index: Optional[int] = None
        self._stream: Optional[object] = None
        self._recording_thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._wav_path: Optional[str] = None
        self._wav_file = None  # wave.Wave_write 实例（只在录制线程中操作）
        self._wav_lock = threading.Lock()  # 保护 wave 文件写入
        self._elapsed_seconds: float = 0.0
        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(500)
        self._timer.timeout.connect(self._on_timer)

        # 平台检测
        self._platform = platform.system().lower()

    # ─── 设备检测 ───────────────────────────────────────────

    def detect_loopback_device(self) -> int:
        """
        自动检测并返回系统音频回路设备索引。

        macOS 优先级: BlackHole (2ch/16ch) > Soundflower > 默认输入
        Windows 优先级: WASAPI::loopback (NVIDIA/Realtek) > 默认输入
        Linux 优先级: PulseAudio monitor > ALSA loopback

        Returns:
            sounddevice 设备索引

        Raises:
            AudioDeviceNotFoundError: 未找到合适的音频回路设备
        """
        try:
            import sounddevice as sd
        except ImportError:
            raise AudioDeviceNotFoundError(
                "sounddevice 未安装",
                details="请运行: pip install sounddevice",
            )

        devices = sd.query_devices()
        logger.info(f"检测到 {len(devices) if isinstance(devices, list) else 1} 个音频设备")

        # 关键词配置（优先级从高到低）
        loopback_keywords = {
            "darwin": [
                # BlackHole 优先级最高（2ch=立体声, 16ch=多通道）
                ("blackhole 2ch", 3),
                ("blackhole 16ch", 3),
                ("blackhole", 2),
                # Soundflower 作为备选
                ("soundflower", 1),
                # macOS Aggregate Device 也可能是音频回路
                ("loopback", 1),
            ],
            "windows": [
                ("wasapi", 2),
                ("loopback", 1),
            ],
            "linux": [
                ("monitor", 2),
                ("loopback", 1),
            ],
        }

        keywords = loopback_keywords.get(self._platform, [])

        if isinstance(devices, dict):
            devices = [devices]

        best_match = None
        best_priority = -1

        for idx, dev in enumerate(devices):
            name = dev.get("name", "").lower()
            # 检查输入通道（音频回路通常是输入设备）
            max_inputs = dev.get("max_input_channels", 0)
            if max_inputs == 0:
                continue

            for kw, priority in keywords:
                if kw in name and priority > best_priority:
                    best_match = idx
                    best_priority = priority
                    logger.info(f"找到候选音频回路设备 [{idx}]: {dev['name']} (优先级={priority})")
                    break

        if best_match is not None:
            self._device_index = best_match
            return best_match

        # 未找到时的降级策略
        logger.warning(
            f"[{self._platform}] 未找到专用音频回路设备，"
            "将尝试使用默认输入设备（可能需要用户在系统设置中选择音频来源）"
        )
        default_input = sd.query_devices(kind="input")
        if default_input:
            self._device_index = default_input.get("index")
            logger.info(f"使用默认输入设备: {default_input.get('name')}")
            return self._device_index

        # 提供详细的安装指引
        if self._platform == "darwin":
            install_hint = (
                "未找到 BlackHole，请按以下步骤安装：\n\n"
                "1. 安装 Homebrew（若未安装）：\n"
                "   /bin/bash -c \"$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)\"\n\n"
                "2. 安装 BlackHole：\n"
                "   brew install blackhole-2ch\n\n"
                "3. 在 macOS 系统声音设置中将输出路由到 BlackHole\n\n"
                "详细说明：https://github.com/ExistentialAudio/BlackHole"
            )
        elif self._platform == "windows":
            install_hint = (
                "未找到 WASAPI Loopback 设备。\n\n"
                "请在 Windows 系统声音设置中：\n"
                "1. 右键点击扬声器 → 打开声音设置\n"
                "2. 选择您的扬声器 → 属性\n"
                "3. 启用 '允许应用程序独占控制此设备'\n"
                "或安装 BlackHole for Windows"
            )
        else:
            install_hint = "请确保 PulseAudio 运行中且有监控设备可用"

        raise AudioDeviceNotFoundError(
            f"[{self._platform}] 未找到音频回路设备",
            details=install_hint,
        )

    def list_audio_devices(self) -> list[dict]:
        """返回所有音频设备列表（用于设置界面）"""
        try:
            import sounddevice as sd
        except ImportError:
            return []

        devices = sd.query_devices()
        if isinstance(devices, dict):
            devices = [devices]

        result = []
        for dev in devices:
            result.append({
                "index": dev.get("index"),
                "name": dev.get("name"),
                "channels": dev.get("max_input_channels") or dev.get("max_output_channels"),
                "type": "input" if dev.get("max_input_channels", 0) > 0 else "output",
            })
        return result

    def check_blackhole_status(self) -> dict:
        """
        检查 BlackHole 安装状态（macOS 专用，UI 启动时调用）。

        Returns:
            dict:
            - installed: bool
            - device_name: str（如已安装）
            - device_index: int（如已安装）
            - install_hint: str（如未安装，提供详细安装指引）
        """
        try:
            import sounddevice as sd
        except ImportError:
            return {"installed": False, "device_name": "", "device_index": None,
                    "install_hint": "sounddevice 未安装，请运行 pip install sounddevice"}

        devices = sd.query_devices()
        if isinstance(devices, dict):
            devices = [devices]

        for dev in devices:
            name = dev.get("name", "").lower()
            if "blackhole" in name and dev.get("max_input_channels", 0) > 0:
                return {
                    "installed": True,
                    "device_name": dev["name"],
                    "device_index": dev.get("index"),
                    "install_hint": "",
                }

        return {
            "installed": False,
            "device_name": "",
            "device_index": None,
            "install_hint": (
                "请安装 BlackHole 2ch：\n\n"
                "1. 安装 Homebrew（如未安装）：\n"
                "   /bin/bash -c \"$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)\"\n\n"
                "2. 安装 BlackHole：\n"
                "   brew install blackhole-2ch\n\n"
                "3. 在 macOS 系统声音设置中将输出路由到 BlackHole\n\n"
                "详细说明：https://github.com/ExistentialAudio/BlackHole"
            ),
        }

    # ─── 录制控制 ──────────────────────────────────────────

    def start_recording(self) -> str:
        """
        开始录制系统音频。

        Returns:
            临时 WAV 文件路径

        Raises:
            AudioDeviceNotFoundError: 找不到音频设备
            AudioPermissionError: 缺少录音权限
        """
        if self._state == RecorderState.RECORDING:
            logger.warning("已经在录制中")
            return self._wav_path or ""

        if self._device_index is None:
            self.detect_loopback_device()

        # 创建临时 WAV 文件
        fd, self._wav_path = tempfile.mkstemp(suffix=".wav", prefix="vt_rec_")
        os.close(fd)
        logger.info(f"录制临时文件: {self._wav_path}")

        self._stop_event.clear()
        self._elapsed_seconds = 0.0

        # 在独立线程中启动 sounddevice 录制
        self._recording_thread = threading.Thread(
            target=self._recording_worker,
            daemon=True,
        )
        self._recording_thread.start()

        self._set_state(RecorderState.RECORDING)
        self._timer.start()
        logger.info("音频录制已开始")
        return self._wav_path

    def pause_recording(self) -> None:
        """暂停录制"""
        if self._state != RecorderState.RECORDING:
            return
        self._set_state(RecorderState.PAUSED)
        logger.info("音频录制已暂停")

    def resume_recording(self) -> None:
        """恢复录制"""
        if self._state != RecorderState.PAUSED:
            return
        self._set_state(RecorderState.RECORDING)
        logger.info("音频录制已恢复")

    def stop_recording(self) -> Optional[str]:
        """
        停止录制。

        Returns:
            录制完成的 WAV 文件路径，失败返回 None
        """
        if self._state not in (RecorderState.RECORDING, RecorderState.PAUSED):
            return self._wav_path

        self._stop_event.set()
        self._timer.stop()

        if self._recording_thread is not None:
            self._recording_thread.join(timeout=3.0)
            self._recording_thread = None

        self._close_wav_file()
        self._set_state(RecorderState.COMPLETED)
        logger.info(f"音频录制已停止，文件: {self._wav_path}")
        return self._wav_path

    # ─── 内部录制线程 ──────────────────────────────────────

    def _recording_worker(self) -> None:
        """
        在独立线程中执行音频录制。

        sounddevice 的 callback 会在独立线程中被调用，因此：
        - wave 文件写入操作通过 threading.Lock 保护（跨线程安全）
        - sounddevice 的 numpy indata 数组直接调用 .tobytes() 转为 PCM bytes
        """
        try:
            import sounddevice as sd
        except ImportError:
            self.error_occurred.emit("sounddevice 未安装")
            self._set_state(RecorderState.ERROR)
            return

        sample_rate = self._config.audio_sample_rate
        channels = self._config.audio_channels

        # 打开 WAV 文件写入器（wave_module 是 wave as wave_module 的别名）
        try:
            self._wav_file = wave_module.open(self._wav_path, "wb")
            self._wav_file.setnchannels(channels)
            self._wav_file.setsampwidth(2)  # 16-bit
            self._wav_file.setframerate(sample_rate)
            logger.debug(
                f"WAV 文件已创建: {self._wav_path} "
                f"(sr={sample_rate}, ch={channels}, 16bit)"
            )
        except Exception as e:
            self.error_occurred.emit(f"无法创建音频文件: {e}")
            self._set_state(RecorderState.ERROR)
            return

        def callback(indata, frames, time_info, status):
            """sounddevice 音频块回调（在独立线程中执行）"""
            if status:
                logger.warning(f"录制回调警告: {status}")
            if self._state != RecorderState.RECORDING:
                return
            # indata 是 shape=(frames, channels) 的 numpy array (int16)
            # wave.writeframes() 需要 bytes，使用 tobytes() 转换
            try:
                with self._wav_lock:
                    if self._wav_file is not None:
                        self._wav_file.writeframes(indata.tobytes())
            except Exception as e:
                logger.error(f"WAV 写入异常: {e}")

        try:
            with sd.InputStream(
                device=self._device_index,
                channels=channels,
                samplerate=sample_rate,
                dtype="int16",
                callback=callback,
            ):
                while not self._stop_event.is_set():
                    time.sleep(0.05)
        except Exception as e:
            logger.error(f"音频录制异常: {e}")
            self.error_occurred.emit(str(e))
            self._set_state(RecorderState.ERROR)

    def _close_wav_file(self) -> None:
        """关闭 WAV 文件（线程安全）"""
        with self._wav_lock:
            if self._wav_file is not None:
                try:
                    self._wav_file.close()
                except Exception as e:
                    logger.warning(f"WAV 文件关闭异常: {e}")
                self._wav_file = None

    def _on_timer(self) -> None:
        """Qt 定时器回调：更新录制时长"""
        if self._state == RecorderState.RECORDING:
            self._elapsed_seconds += 0.5
            self.duration_changed.emit(self._elapsed_seconds)

    def _set_state(self, state: RecorderState) -> None:
        if self._state != state:
            self._state = state
            self.state_changed.emit(state.value)

    # ─── 属性 ───────────────────────────────────────────────

    @property
    def state(self) -> RecorderState:
        return self._state

    @property
    def is_recording(self) -> bool:
        return self._state == RecorderState.RECORDING

    @property
    def current_wav_path(self) -> Optional[str]:
        return self._wav_path

    @property
    def elapsed_seconds(self) -> float:
        return self._elapsed_seconds
