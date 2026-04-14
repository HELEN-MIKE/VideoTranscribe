"""
异常定义模块

定义 VideoTranscribe 项目专用的异常类型，便于模块间错误传播和捕获。
"""


class VideoTranscribeError(Exception):
    """项目通用基异常"""

    def __init__(self, message: str = "", details: str = ""):
        self.message = message
        self.details = details
        super().__init__(self.message)

    def __str__(self) -> str:
        if self.details:
            return f"{self.message} (详情: {self.details})"
        return self.message


# ─── 音频相关异常 ────────────────────────────────────────────
class AudioError(VideoTranscribeError):
    """音频处理基异常"""
    pass


class AudioDeviceNotFoundError(AudioError):
    """未找到音频设备"""
    pass


class AudioPermissionError(AudioError):
    """缺少音频录制权限"""
    pass


class AudioFormatError(AudioError):
    """音频格式不支持"""
    pass


# ─── 文件相关异常 ────────────────────────────────────────────
class FileError(VideoTranscribeError):
    """文件操作基异常"""
    pass


class FileNotFoundError_(FileError):
    """文件不存在"""
    pass


class UnsupportedFormatError(FileError):
    """不支持的文件格式"""
    pass


class FileTooLargeError(FileError):
    """文件过大"""
    pass


class CorruptedFileError(FileError):
    """文件已损坏"""
    pass


# ─── 转录相关异常 ────────────────────────────────────────────
class TranscriptionError(VideoTranscribeError):
    """转录处理基异常"""
    pass


class ModelLoadError(TranscriptionError):
    """模型加载失败"""
    pass


class ModelDownloadError(TranscriptionError):
    """模型下载失败"""
    pass


class NoAudioStreamError(TranscriptionError):
    """视频/音频文件中无音频流"""
    pass


# ─── 导出相关异常 ────────────────────────────────────────────
class ExportError(VideoTranscribeError):
    """导出基异常"""
    pass


class ExportFormatError(ExportError):
    """不支持的导出格式"""
    pass


# ─── 播放器相关异常 ──────────────────────────────────────────
class PlayerError(VideoTranscribeError):
    """播放器基异常"""
    pass


class PlayerBackendError(PlayerError):
    """播放器后端错误"""
    pass


# ─── 插件相关异常 ────────────────────────────────────────────
class PluginError(VideoTranscribeError):
    """插件基异常"""
    pass


class PluginLoadError(PluginError):
    """插件加载失败"""
    pass


class PluginNotFoundError(PluginError):
    """插件不存在"""
    pass
