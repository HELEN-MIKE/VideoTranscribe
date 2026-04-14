"""
浏览器服务

管理 QWebEngineView，提供：
- URL 输入和加载
- 页面加载进度跟踪
- 音频流提取（通过 yt-dlp）

WebEngineView 由 UI 层创建和布局，本服务只负责业务逻辑。
"""

import threading
import tempfile
import time
from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import QObject, Signal, QUrl, QTimer
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWebEngineCore import QWebEngineProfile

from src.core.logger import get_logger
from src.core.config import AppConfig

logger = get_logger(__name__)


class BrowserPage(QWebEngineView):
    """
    自定义 QWebEngineView 页面。

    捕获 loadStarted / loadFinished / loadProgress 信号，
    通过 Qt 信号转发给 BrowserService。
    """

    # 加载进度 (0-100)
    loading_progress = Signal(int)
    # 加载完成（成功=True，失败=False）
    loading_finished = Signal(bool)
    # 加载开始
    loading_started = Signal()
    # 当前页面标题变化
    title_changed = Signal(str)
    # 当前 URL 变化
    url_changed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.loadStarted.connect(self._on_load_started)
        self.loadFinished.connect(self._on_load_finished)
        self.loadProgress.connect(self._on_load_progress)
        self.titleChanged.connect(lambda t: self.title_changed.emit(t))
        self.urlChanged.connect(lambda u: self.url_changed.emit(u.toString()))

    def _on_load_started(self) -> None:
        logger.debug("WebEngine: 加载开始")
        self.loading_started.emit()

    def _on_load_finished(self, ok: bool) -> None:
        logger.debug(f"WebEngine: 加载完成 ok={ok}")
        self.loading_finished.emit(ok)

    def _on_load_progress(self, progress: int) -> None:
        self.loading_progress.emit(progress)


class BrowserService(QObject):
    """
    浏览器服务（Qt 信号驱动）。

    负责：
    - 管理 QWebEngineView 生命周期
    - URL 加载控制
    - yt-dlp 音频流提取

    QWebEngineView 实例由调用方（MainWindow）创建和布局，
    本服务通过 BrowserPage 子类注入信号连接。
    """

    # ─── Qt 信号 ────────────────────────────────────────────

    # 加载进度更新 (0-100)
    loading_progress = Signal(int)
    # 加载状态变化 (True=加载中, False=空闲)
    loading_changed = Signal(bool)
    # 页面加载完成
    page_loaded = Signal(bool)       # bool=是否成功
    # 页面标题变化
    title_changed = Signal(str)
    # yt-dlp 音频提取进度
    extraction_progress = Signal(float)
    # yt-dlp 提取完成，返回 WAV 文件路径（失败返回 None）
    audio_extracted = Signal(str)
    # 错误信号
    error_occurred = Signal(str)

    def __init__(self, config: AppConfig) -> None:
        super().__init__()
        self._config = config
        self._page: Optional[BrowserPage] = None
        self._is_loading = False
        self._current_url: Optional[str] = None
        # 跟踪加载结果，避免重定向中间失败误报
        self._redirect_timer: Optional[QTimer] = None
        self._load_failed_emitted = False

        # yt-dlp 提取线程
        self._extraction_thread: Optional[threading.Thread] = None
        self._stop_extraction = threading.Event()

        # yt-dlp 缓存目录
        self._ydl_cache = Path.home() / ".videotranscribe" / "yt_cache"
        self._ydl_cache.mkdir(parents=True, exist_ok=True)

    # ─── WebEngineView 管理 ─────────────────────────────────

    def attach_page(self, page: BrowserPage) -> None:
        """
        将 BrowserPage（QWebEngineView 子类）绑定到本服务。

        调用方在创建 BrowserPage 后立即调用此方法。
        本服务将连接 BrowserPage 的所有信号。

        Args:
            page: BrowserPage 实例
        """
        self._page = page
        # 连接 BrowserPage 信号 → BrowserService 信号
        page.loading_progress.connect(self._on_loading_progress)
        page.loading_finished.connect(self._on_loading_finished)
        page.loading_started.connect(self._on_loading_started)
        page.title_changed.connect(self._on_title_changed)
        page.url_changed.connect(self._on_url_changed)
        logger.debug("BrowserService 已绑定 WebEngineView")

    def load_url(self, url: str) -> bool:
        """
        加载 URL。

        Args:
            url: HTTP/HTTPS URL 或 YouTube/Bilibili 等视频页面 URL

        Returns:
            True 成功发起加载，False 参数无效
        """
        if not url or not url.strip():
            self.error_occurred.emit("URL 不能为空")
            return False

        url = url.strip()
        # 自动补全 scheme
        if not url.startswith(("http://", "https://", "file://")):
            url = "https://" + url

        if self._page is None:
            self.error_occurred.emit("WebEngineView 未初始化")
            return False

        logger.info(f"加载 URL: {url}")
        self._current_url = url
        self._page.load(QUrl(url))
        return True

    def reload(self) -> None:
        """重新加载当前页面"""
        if self._page and self._current_url:
            self._page.load(QUrl(self._current_url))

    def stop_loading(self) -> None:
        """停止当前加载"""
        if self._page:
            self._page.triggerPageAction(QWebEngineView.Stop)
            self._is_loading = False
            self.loading_changed.emit(False)

    # ─── yt-dlp 音频提取 ──────────────────────────────────

    def extract_audio(
        self,
        url: Optional[str] = None,
        title: str = "video",
        cookies_path: Optional[str] = None,
    ) -> None:
        """
        使用 yt-dlp 提取视频/直播音频流并转为 WAV。

        在后台线程中运行，完成后通过 audio_extracted 信号通知调用方
        （通常是 MainWindow），传入 WAV 文件路径供转录。

        Args:
            url:  视频 URL（None 表示使用当前已加载页面的 URL）
            title: 文件名前缀
            cookies_path: Netscape 格式 cookie 文件路径
                          （支持需要登录的视频平台，如小鹅通）
        """
        target_url = url or self._current_url
        if not target_url:
            self.error_occurred.emit("没有可提取的 URL")
            return

        if self._extraction_thread and self._extraction_thread.is_alive():
            logger.warning("音频提取已在进行中，忽略此次请求")
            return

        self._stop_extraction.clear()
        self._extraction_thread = threading.Thread(
            target=self._yt_dlp_worker,
            args=(target_url, title, cookies_path),
            daemon=True,
        )
        self._extraction_thread.start()

    def stop_extraction(self) -> None:
        """停止音频提取"""
        self._stop_extraction.set()

    # ─── yt-dlp 后台线程 ───────────────────────────────────

    def _yt_dlp_worker(
        self,
        url: str,
        title: str,
        cookies_path: Optional[str] = None,
    ) -> None:
        """yt-dlp 后台工作线程"""
        import yt_dlp

        output_template = str(self._ydl_cache / f"{title}_%(id)s.%(ext)s")
        wav_path = output_template.replace(".%(ext)s", ".wav")

        ydl_opts: dict = {
            # 音频格式优先（m4a > mp3 > wav）
            "format": "bestaudio/best",
            # 提取音频并转为 WAV（16kHz 单声道，Whisper 最佳格式）
            "postprocessors": [{
                "key": "FFmpegExtractAudio",
                "preferredcodec": "wav",
                "preferredquality": "192",
            }],
            # 输出模板
            "outtmpl": output_template,
            # 覆盖已有文件
            "overwrites": True,
            # 指定 ffmpeg 路径（避免被 PYTHONPATH 中的 PyAV FFmpeg 干扰）
            "ffmpeg_location": "/opt/homebrew/bin",
            # 直播流：实时下载而非等待结束
            # nocheckcertificate 避免企业网络问题
            "nocheckcertificate": True,
            # 进度钩子
            "progress_hooks": [self._make_progress_hook()],
        }

        # 如果提供了 cookie 文件（WebEngine 导出），让 yt-dlp 使用登录状态
        if cookies_path:
            import os
            if os.path.exists(cookies_path) and os.path.getsize(cookies_path) > 30:
                ydl_opts["cookiefile"] = cookies_path
                logger.info(f"yt-dlp 使用 cookie 文件: {cookies_path}")
            else:
                logger.warning(f"Cookie 文件不存在或为空: {cookies_path}，跳过 cookie 认证")

        try:
            logger.info(f"yt-dlp 开始提取音频: {url}")
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=True)

            if self._stop_extraction.is_set():
                logger.info("音频提取已取消")
                self.audio_extracted.emit(None)
                return

            # 找到生成的 WAV 文件
            if info is None:
                raise RuntimeError("yt-dlp 未返回媒体信息")

            # yt-dlp 可能返回的是 playlist 或 video dict
            video_id = info.get("id", "unknown")
            wav_candidates = list(self._ydl_cache.glob(f"{title}_{video_id}.wav"))
            if not wav_candidates:
                # 尝试直接 glob
                wav_candidates = list(self._ydl_cache.glob("*.wav"))
                wav_candidates = [f for f in wav_candidates if title in f.name]

            if wav_candidates:
                final_path = str(wav_candidates[0])
                logger.info(f"音频提取完成: {final_path}")
                self.audio_extracted.emit(final_path)
            else:
                raise RuntimeError(f"未找到生成的 WAV 文件（cache: {self._ydl_cache}）")

        except Exception as e:
            logger.error(f"yt-dlp 音频提取失败: {e}")
            self.error_occurred.emit(f"音频提取失败: {e}")
            self.audio_extracted.emit(None)

    def _make_progress_hook(self) -> Callable:
        """创建 yt-dlp 进度钩子（线程安全）"""
        def hook(d: dict) -> None:
            if self._stop_extraction.is_set():
                raise Exception("用户取消")

            if d["status"] == "downloading":
                total = d.get("total_bytes") or d.get("fragment_count") or 1
                downloaded = d.get("downloaded_bytes", 0)
                if total > 0:
                    progress = downloaded / total
                    # 用 Qt 信号跨线程通知主线程
                    QTimer.singleShot(0, lambda: self.extraction_progress.emit(progress))
            elif d["status"] == "finished":
                QTimer.singleShot(0, lambda: self.extraction_progress.emit(0.95))

        return hook

    # ─── 内部回调 ──────────────────────────────────────────

    def _on_loading_started(self) -> None:
        self._is_loading = True
        self._load_failed_emitted = False
        if self._redirect_timer is not None:
            self._redirect_timer.stop()
            self._redirect_timer.deleteLater()
            self._redirect_timer = None
        self.loading_changed.emit(True)

    def _on_loading_progress(self, progress: int) -> None:
        self.loading_progress.emit(progress)

    def _on_loading_finished(self, ok: bool) -> None:
        self._is_loading = False
        self.loading_changed.emit(False)

        if ok:
            # 加载成功：取消可能存在的失败定时器，不再上报失败
            if self._redirect_timer is not None:
                self._redirect_timer.stop()
                self._redirect_timer.deleteLater()
                self._redirect_timer = None
            self._load_failed_emitted = False
            self.page_loaded.emit(True)
        else:
            # 加载失败：可能是重定向中间状态，启动定时器等待后续成功
            # 注意：不在此处立即 emit(False)，避免与定时器超时再次 emit 重复
            if self._load_failed_emitted:
                # 已经发过失败信号，忽略后续失败事件
                return
            if self._redirect_timer is None:
                self._redirect_timer = QTimer()
                self._redirect_timer.setSingleShot(True)
                self._redirect_timer.timeout.connect(self._emit_load_failed)
                self._redirect_timer.start(800)  # 800ms 内若有成功则取消

    def _emit_load_failed(self) -> None:
        """定时器超时，确认加载失败"""
        if not self._load_failed_emitted:
            self._load_failed_emitted = True
            self.page_loaded.emit(False)
        if self._redirect_timer is not None:
            self._redirect_timer.deleteLater()
            self._redirect_timer = None

    def _on_title_changed(self, title: str) -> None:
        self.title_changed.emit(title)

    def _on_url_changed(self, url: str) -> None:
        self._current_url = url

    # ─── 属性 ──────────────────────────────────────────────

    @property
    def is_loading(self) -> bool:
        return self._is_loading

    @property
    def current_url(self) -> Optional[str]:
        return self._current_url

    @property
    def page(self) -> Optional[BrowserPage]:
        return self._page

    # ─── 清理 ──────────────────────────────────────────────

    def shutdown(self) -> None:
        """关闭浏览器服务，停止所有后台任务"""
        self.stop_extraction()
        if self._extraction_thread:
            self._extraction_thread.join(timeout=3.0)
        if self._page:
            self._page.close()
            self._page = None
        logger.info("BrowserService 已关闭")
