"""
浏览器服务单元测试（BrowserService + BrowserPage）

BrowserPage 继承 QWebEngineView，真实实例化在 offscreen 模式
下可能导致 segfault。因此 BrowserPage 本身用 mock 覆盖，
单独保留少量创建型测试；BrowserService 逻辑全面覆盖。
"""

import pytest
from unittest.mock import Mock, MagicMock, patch, PropertyMock

from src.services.browser import BrowserService


# ─── BrowserService 测试（mock BrowserPage）────────────────────────

class TestBrowserServiceInit:
    """BrowserService 初始化测试"""

    @pytest.fixture
    def service(self, app_config):
        return BrowserService(app_config)

    def test_init(self, service, app_config):
        """测试服务初始化"""
        assert service._config is app_config
        assert service._page is None
        assert service._is_loading is False
        assert service._current_url is None
        assert service._extraction_thread is None

    def test_properties(self, service):
        """测试属性访问器"""
        assert service.is_loading is False
        assert service.current_url is None
        assert service.page is None

    def test_attach_page(self, service):
        """测试绑定 BrowserPage"""
        mock_page = MagicMock()
        service.attach_page(mock_page)
        assert service._page is mock_page
        assert service.page is mock_page
        # 验证所有5个信号都被 connect 调用（各1次）
        assert mock_page.loading_progress.connect.called
        assert mock_page.loading_finished.connect.called
        assert mock_page.loading_started.connect.called
        assert mock_page.title_changed.connect.called
        assert mock_page.url_changed.connect.called

    def test_shutdown_with_no_page(self, service):
        """测试无 page 时 shutdown 不报错"""
        service.shutdown()  # 不应抛出


class TestBrowserServiceLoadURL:
    """BrowserService URL 加载测试"""

    @pytest.fixture
    def service(self, app_config):
        return BrowserService(app_config)

    @pytest.fixture
    def mock_page(self):
        """Mock BrowserPage（不实例化真实 QWebEngineView）"""
        page = MagicMock()
        page.loading_progress = MagicMock()
        page.loading_finished = MagicMock()
        page.loading_started = MagicMock()
        page.title_changed = MagicMock()
        page.url_changed = MagicMock()
        return page

    def test_load_url_empty_string(self, service):
        """空 URL 返回 False 并发错误信号"""
        errors = []
        service.error_occurred.connect(lambda e: errors.append(e))

        result = service.load_url("")
        assert result is False
        assert any("URL 不能为空" in err for err in errors)

    def test_load_url_whitespace_only(self, service, mock_page):
        """纯空白 URL 返回 False"""
        service.attach_page(mock_page)
        result = service.load_url("   ")
        assert result is False

    def test_load_url_no_scheme_prepends_https(self, service, mock_page):
        """无 scheme 的 URL 自动补全 https://"""
        service.attach_page(mock_page)
        service.load_url("www.youtube.com/watch?v=abc123")

        call_args = mock_page.load.call_args
        assert call_args is not None
        loaded_url = call_args[0][0]
        assert loaded_url.scheme() == "https"

    def test_load_url_preserves_existing_scheme(self, service, mock_page):
        """已有 scheme 的 URL 不被修改"""
        service.attach_page(mock_page)

        for url, expected_scheme in [
            ("https://example.com", "https"),
            ("http://example.com", "http"),
            ("file:///path/to/file.html", "file"),
        ]:
            mock_page.reset_mock()
            service.load_url(url)
            loaded_url = mock_page.load.call_args[0][0]
            assert loaded_url.scheme() == expected_scheme, f"URL: {url}"

    def test_load_url_no_page_attached(self, service):
        """未绑定 page 时返回 False 并发错误信号"""
        errors = []
        service.error_occurred.connect(lambda e: errors.append(e))

        result = service.load_url("https://example.com")
        assert result is False
        assert any("未初始化" in err for err in errors)

    def test_load_url_sets_current_url(self, service, mock_page):
        """load_url 设置 current_url 属性"""
        service.attach_page(mock_page)
        service.load_url("https://example.com/video")
        assert service.current_url == "https://example.com/video"


class TestBrowserServiceSignals:
    """BrowserService Qt 信号转发测试"""

    @pytest.fixture
    def service(self, app_config):
        return BrowserService(app_config)

    @pytest.fixture
    def mock_page(self):
        page = MagicMock()
        page.loading_progress = MagicMock()
        page.loading_finished = MagicMock()
        page.loading_started = MagicMock()
        page.title_changed = MagicMock()
        page.url_changed = MagicMock()
        return page

    def test_loading_started_emits_signals(self, service, mock_page):
        """BrowserPage loading_started → BrowserService loading_changed"""
        service.attach_page(mock_page)
        loading_states = []
        service.loading_changed.connect(lambda v: loading_states.append(v))

        # 触发 BrowserPage 信号
        callback = mock_page.loading_started.connect.call_args[0][0]
        callback()

        assert loading_states == [True]
        assert service.is_loading is True

    def test_loading_finished_emits_signals(self, service, mock_page):
        """BrowserPage loading_finished → BrowserService loading_changed + page_loaded"""
        service.attach_page(mock_page)
        loading_states = []
        finished_states = []
        service.loading_changed.connect(lambda v: loading_states.append(v))
        service.page_loaded.connect(lambda v: finished_states.append(v))

        callback = mock_page.loading_finished.connect.call_args[0][0]
        callback(True)

        assert loading_states == [False]
        assert finished_states == [True]
        assert service.is_loading is False

    def test_loading_progress_forwards(self, service, mock_page):
        """BrowserPage loading_progress 转发到 BrowserService"""
        service.attach_page(mock_page)
        progress_values = []
        service.loading_progress.connect(lambda v: progress_values.append(v))

        callback = mock_page.loading_progress.connect.call_args[0][0]
        callback(50)
        callback(75)
        callback(100)

        assert progress_values == [50, 75, 100]

    def test_title_changed_forwards(self, service, mock_page):
        """BrowserPage title_changed 转发到 BrowserService"""
        service.attach_page(mock_page)
        titles = []
        service.title_changed.connect(lambda t: titles.append(t))

        callback = mock_page.title_changed.connect.call_args[0][0]
        callback("YouTube - Video Title")

        assert titles == ["YouTube - Video Title"]

    def test_url_changed_updates_current_url(self, service, mock_page):
        """BrowserPage url_changed 更新 BrowserService current_url"""
        service.attach_page(mock_page)

        callback = mock_page.url_changed.connect.call_args[0][0]
        callback("https://new-url.com/page")

        assert service.current_url == "https://new-url.com/page"


class TestBrowserServiceExtraction:
    """BrowserService yt-dlp 音频提取测试（mock yt_dlp）"""

    @pytest.fixture
    def service(self, app_config):
        return BrowserService(app_config)

    def test_extract_audio_no_url(self, service):
        """无 URL 时发错误信号"""
        errors = []
        service.error_occurred.connect(lambda e: errors.append(e))
        service.extract_audio(url=None, title="test")
        assert any("没有可提取的 URL" in err for err in errors)

    def test_extract_audio_uses_current_url(self, service):
        """extract_audio 使用 current_url"""
        service._current_url = "https://example.com/video"

        with patch("src.services.browser.BrowserService._yt_dlp_worker"):
            service.extract_audio(title="myvideo")  # 不应报错

    @patch("src.services.browser.threading.Thread")
    def test_extract_audio_starts_thread(self, mock_thread_class, service):
        """extract_audio 启动后台线程"""
        mock_thread = MagicMock()
        mock_thread_class.return_value = mock_thread

        service._current_url = "https://example.com"
        service.extract_audio(title="myvideo")

        mock_thread_class.assert_called_once()
        mock_thread.start.assert_called_once()
        # 确认线程参数包含目标 URL 和标题
        call_kwargs = mock_thread_class.call_args
        args = call_kwargs.kwargs.get("args") or call_kwargs[1].get("args")
        assert "https://example.com" in args
        assert "myvideo" in args

    def test_stop_extraction_sets_event(self, service):
        """stop_extraction 设置停止事件"""
        assert service._stop_extraction.is_set() is False
        service.stop_extraction()
        assert service._stop_extraction.is_set() is True

    def test_shutdown_stops_extraction_thread(self, service):
        """shutdown 停止提取线程并关闭 page"""
        service._stop_extraction.set()
        mock_thread = MagicMock()
        service._extraction_thread = mock_thread
        mock_page = MagicMock()
        service._page = mock_page

        service.shutdown()

        mock_thread.join.assert_called_once_with(timeout=3.0)
        mock_page.close.assert_called_once()
        assert service._page is None

    @patch("yt_dlp.YoutubeDL")
    def test_yt_dlp_worker_success(self, mock_ydl_class, service, tmp_path):
        """yt-dlp 成功提取音频"""
        # 准备 mock yt-dlp 返回值
        mock_ydl_instance = MagicMock()
        mock_ydl_instance.extract_info.return_value = {"id": "abc123"}
        mock_ydl_class.return_value.__enter__ = MagicMock(
            return_value=mock_ydl_instance
        )
        mock_ydl_class.return_value.__exit__ = MagicMock(return_value=False)

        service._ydl_cache = tmp_path
        (tmp_path / "video_abc123.wav").write_bytes(b"")

        extracted = []
        service.audio_extracted.connect(lambda p: extracted.append(p))

        # 直接调用 worker（同步测试）
        service._yt_dlp_worker("https://example.com/video", "video")

        assert len(extracted) == 1
        assert extracted[0] is not None

    @patch("yt_dlp.YoutubeDL")
    def test_yt_dlp_worker_error(self, mock_ydl_class, service):
        """yt-dlp 提取失败发错误信号"""
        mock_ydl_instance = MagicMock()
        mock_ydl_instance.extract_info.side_effect = Exception("Network error")
        mock_ydl_class.return_value.__enter__ = MagicMock(
            return_value=mock_ydl_instance
        )
        mock_ydl_class.return_value.__exit__ = MagicMock(return_value=False)

        errors = []
        service.error_occurred.connect(lambda e: errors.append(e))
        extracted = []
        service.audio_extracted.connect(lambda p: extracted.append(p))

        service._yt_dlp_worker("https://example.com/video", "video")

        assert len(errors) == 1
        assert "Network error" in errors[0]
        # PySide6 Signal(str) 将 emit(None) 转为 emit('')
        assert extracted == [""]

    @patch("yt_dlp.YoutubeDL")
    def test_yt_dlp_worker_respects_stop_flag(self, mock_ydl_class, service):
        """yt-dlp 提取被用户取消"""
        service._stop_extraction.set()  # 先设置停止标志

        errors = []
        service.error_occurred.connect(lambda e: errors.append(e))
        extracted = []
        service.audio_extracted.connect(lambda p: extracted.append(p))

        service._yt_dlp_worker("https://example.com/video", "video")

        # 用户取消不发错误，只发空字符串（PySide6 Signal(str) 行为）
        assert any("取消" in str(e) for e in errors) or (extracted == [""])


class TestBrowserServiceStopReload:
    """BrowserService 停止和重载测试"""

    @pytest.fixture
    def service(self, app_config):
        return BrowserService(app_config)

    @pytest.fixture
    def mock_page(self):
        page = MagicMock()
        page.loading_progress = MagicMock()
        page.loading_finished = MagicMock()
        page.loading_started = MagicMock()
        page.title_changed = MagicMock()
        page.url_changed = MagicMock()
        return page

    def test_stop_loading_no_page(self, service):
        """无 page 时 stop_loading 不报错"""
        service.stop_loading()  # 不应抛异常

    @patch("src.services.browser.QWebEngineView.Stop", create=True)
    def test_stop_loading_calls_stop_action(self, mock_stop, service, mock_page):
        """stop_loading 调用 BrowserPage Stop"""
        service.attach_page(mock_page)
        service.stop_loading()
        mock_page.triggerPageAction.assert_called_once_with(mock_stop)

    def test_reload_without_page(self, service):
        """无 page 时 reload 不报错"""
        service.reload()  # 不应抛异常

    def test_reload_reloads_current_url(self, service, mock_page):
        """reload 重新加载当前 URL"""
        service.attach_page(mock_page)
        service._current_url = "https://example.com/current"
        service.reload()

        call_args = mock_page.load.call_args
        assert call_args is not None


# ─── BrowserPage 少量创建型测试（独立运行，不与其他测试共享 QApp）─

class TestBrowserPageCreation:
    """BrowserPage 创建测试（独立 class，避免 segfault）"""

    def test_browser_page_can_be_created(self, qt_app):
        """BrowserPage 可以被创建（验证 Qt WebEngine 可用）"""
        # 在单独进程中，这是唯一真实 BrowserPage 创建测试
        from src.services.browser import BrowserPage

        page = BrowserPage()
        assert page is not None
        assert hasattr(page, "loading_progress")
        assert hasattr(page, "loading_finished")
        assert hasattr(page, "loading_started")
        assert hasattr(page, "title_changed")
        assert hasattr(page, "url_changed")
        page.close()

    def test_browser_page_set_html(self, qt_app):
        """BrowserPage setHtml 不依赖网络"""
        from src.services.browser import BrowserPage

        page = BrowserPage()
        page.setHtml("<html><body><p>Test</p></body></html>")
        page.close()
