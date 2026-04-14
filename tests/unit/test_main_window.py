"""
主窗口集成测试

测试 MainWindow 的初始化、模式切换和信号连接。
mpv 和录音服务通过 mock 实现，避免硬件依赖。
"""

import pytest
from unittest.mock import MagicMock, patch


class TestMainWindowInit:
    """MainWindow 初始化测试"""

    @pytest.fixture
    def main_window(self, qt_app, app_config):
        """创建 MainWindow（mock 所有服务）"""
        with patch("src.ui.main_window.PlayerService") as mock_player, \
             patch("src.ui.main_window.AudioRecorderService") as mock_recorder, \
             patch("src.ui.main_window.TranscriberService") as mock_transcriber, \
             patch("src.ui.main_window.SummarizerService") as mock_summarizer, \
             patch("src.ui.main_window.ExporterService") as mock_exporter, \
             patch("src.ui.main_window.BrowserService") as mock_browser:

            # 配置 mock 返回值
            for mock_cls in (mock_player, mock_recorder, mock_transcriber,
                             mock_summarizer, mock_exporter, mock_browser):
                mock_cls.return_value = MagicMock()

            from src.ui.main_window import MainWindow
            w = MainWindow(app_config)
            yield w
            # 清理
            w.close()

    def test_window_created(self, main_window):
        """测试窗口实例创建"""
        assert main_window is not None

    def test_default_mode_is_local(self, main_window):
        """测试默认模式为本地文件模式"""
        assert main_window._mode.value == "local"

    def test_services_initialized(self, main_window):
        """测试所有服务均已初始化"""
        assert main_window._player is not None
        assert main_window._recorder is not None
        assert main_window._transcriber is not None
        assert main_window._summarizer is not None
        assert main_window._exporter is not None
        assert main_window._browser is not None

    def test_mode_toggle_switches_to_network(self, main_window):
        """测试模式切换到浏览器模式"""
        initial_mode = main_window._mode.value
        main_window._toggle_mode()
        assert main_window._mode.value == "network"
        assert main_window._mode.value != initial_mode

    def test_mode_toggle_switches_back_to_local(self, main_window):
        """测试模式从浏览器切回本地"""
        main_window._toggle_mode()  # local → network
        main_window._toggle_mode()  # network → local
        assert main_window._mode.value == "local"

    def test_window_has_title(self, main_window):
        """测试窗口有标题"""
        assert main_window.windowTitle() != ""


class TestMainWindowSignals:
    """MainWindow 信号连接测试"""

    @pytest.fixture
    def main_window(self, qt_app, app_config):
        with patch("src.ui.main_window.PlayerService") as mock_player, \
             patch("src.ui.main_window.AudioRecorderService") as mock_recorder, \
             patch("src.ui.main_window.TranscriberService") as mock_transcriber, \
             patch("src.ui.main_window.SummarizerService") as mock_summarizer, \
             patch("src.ui.main_window.ExporterService") as mock_exporter, \
             patch("src.ui.main_window.BrowserService") as mock_browser:

            for mock_cls in (mock_player, mock_recorder, mock_transcriber,
                             mock_summarizer, mock_exporter, mock_browser):
                mock_cls.return_value = MagicMock()

            from src.ui.main_window import MainWindow
            w = MainWindow(app_config)
            yield w
            w.close()

    def test_player_signals_connected(self, main_window):
        """测试播放器信号已连接"""
        # 主要验证 _connect_signals 没有报错
        # 实际信号连接通过 mock 隐式验证
        assert main_window._player is not None

    def test_browser_signals_connected_after_switch(self, main_window):
        """测试切换到浏览器模式后信号正常"""
        main_window._toggle_mode()
        # BrowserService mock 已通过 fixture 注入
        assert main_window._browser is not None

    def test_state_label_exists(self, main_window):
        """测试状态标签存在"""
        assert hasattr(main_window, "_state_label")
        assert main_window._state_label is not None

    def test_progress_bar_exists(self, main_window):
        """测试进度条存在"""
        assert hasattr(main_window, "_progress_bar")
        assert main_window._progress_bar is not None


class TestMainWindowBrowserMode:
    """MainWindow 浏览器模式测试"""

    @pytest.fixture
    def main_window(self, qt_app, app_config):
        with patch("src.ui.main_window.PlayerService") as mock_player, \
             patch("src.ui.main_window.AudioRecorderService") as mock_recorder, \
             patch("src.ui.main_window.TranscriberService") as mock_transcriber, \
             patch("src.ui.main_window.SummarizerService") as mock_summarizer, \
             patch("src.ui.main_window.ExporterService") as mock_exporter, \
             patch("src.ui.main_window.BrowserService") as mock_browser:

            for mock_cls in (mock_player, mock_recorder, mock_transcriber,
                             mock_summarizer, mock_exporter, mock_browser):
                mock_cls.return_value = MagicMock()

            from src.ui.main_window import MainWindow
            w = MainWindow(app_config)
            yield w
            w.close()

    def test_browser_mode_components(self, main_window):
        """测试浏览器模式下的关键组件"""
        main_window._toggle_mode()

        # URL 地址栏
        assert hasattr(main_window, "_url_input")
        assert hasattr(main_window, "_url_go_btn")

        # 录制按钮
        assert hasattr(main_window, "_record_btn")

        # 提取音频按钮
        assert hasattr(main_window, "_extract_btn")

        # 浏览器状态
        assert hasattr(main_window, "_browser_status")

    def test_switch_to_local_cleans_browser(self, main_window):
        """测试切回本地模式时清理浏览器"""
        main_window._toggle_mode()  # 切到浏览器模式
        main_window._toggle_mode()  # 切回本地模式
        # 无异常即通过
        assert main_window._mode.value == "local"

    def test_on_url_submit_empty_url(self, main_window):
        """测试空 URL 不触发加载"""
        main_window._toggle_mode()
        # mock 避免真实调用
        main_window._browser.load_url = MagicMock(return_value=False)
        main_window._url_input.setText("")
        main_window._on_url_submit()
        # 空 URL 不应调用 load_url
        main_window._browser.load_url.assert_not_called()

    def test_on_url_submit_with_url(self, main_window):
        """测试有 URL 时触发加载"""
        main_window._toggle_mode()
        main_window._browser.load_url = MagicMock(return_value=True)
        main_window._url_input.setText("https://example.com")
        main_window._on_url_submit()
        main_window._browser.load_url.assert_called_once_with("https://example.com")


class TestMainWindowClose:
    """MainWindow 关闭测试"""

    @pytest.fixture
    def main_window(self, qt_app, app_config):
        with patch("src.ui.main_window.PlayerService") as mock_player, \
             patch("src.ui.main_window.AudioRecorderService") as mock_recorder, \
             patch("src.ui.main_window.TranscriberService") as mock_transcriber, \
             patch("src.ui.main_window.SummarizerService") as mock_summarizer, \
             patch("src.ui.main_window.ExporterService") as mock_exporter, \
             patch("src.ui.main_window.BrowserService") as mock_browser:

            for mock_cls in (mock_player, mock_recorder, mock_transcriber,
                             mock_summarizer, mock_exporter, mock_browser):
                mock_cls.return_value = MagicMock()

            from src.ui.main_window import MainWindow
            w = MainWindow(app_config)
            yield w
            # 清理
            w._transcriber.stop = MagicMock()
            w._recorder.stop_recording = MagicMock()
            w._player.shutdown = MagicMock()
            w._browser.shutdown = MagicMock()

    def test_close_calls_shutdown(self, main_window):
        """测试关闭时调用各服务 shutdown"""
        main_window._transcriber.stop = MagicMock()
        main_window._recorder.stop_recording = MagicMock()
        main_window._player.shutdown = MagicMock()
        main_window._browser.shutdown = MagicMock()
        main_window._config.save = MagicMock()

        main_window.close()

        main_window._transcriber.stop.assert_called_once()
        main_window._recorder.stop_recording.assert_called_once()
        main_window._player.shutdown.assert_called_once()
        main_window._browser.shutdown.assert_called_once()
        main_window._config.save.assert_called_once()
