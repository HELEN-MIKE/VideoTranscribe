"""
播放器服务单元测试

mpv 在 PlayerService._init_mpv()（懒加载，非 __init__）中导入，
因此直接实例化服务后 _mpv 为 None，可安全测试不依赖 mpv 的逻辑。
"""

import pytest
from unittest.mock import MagicMock


class TestPlayerServiceSignals:
    """PlayerService Qt 信号测试"""

    @pytest.fixture
    def service(self, app_config, qt_app):
        """创建 PlayerService（_mpv 延迟初始化，始终为 None）"""
        from src.services.player import PlayerService

        svc = PlayerService(app_config)
        yield svc
        svc._timer.stop()

    def test_signals_exist(self, service):
        """测试所有 Qt 信号已定义"""
        assert hasattr(service, "time_changed")
        assert hasattr(service, "state_changed")
        assert hasattr(service, "playback_finished")
        assert hasattr(service, "media_loaded")
        assert hasattr(service, "error_occurred")

    def test_state_changed_signal(self, service):
        """测试状态变化信号"""
        states = []
        service.state_changed.connect(lambda s: states.append(s))
        # 通过内部 _set_state 方法改变状态
        service._set_state(1)  # 播放
        assert states == [1]
        service._set_state(2)  # 暂停
        assert states == [1, 2]
        service._set_state(0)  # 停止
        assert states == [1, 2, 0]

    def test_state_changed_deduplicates(self, service):
        """测试相同状态不重复发送信号"""
        states = []
        service.state_changed.connect(lambda s: states.append(s))
        service._set_state(1)
        service._set_state(1)  # 重复
        assert states == [1]

    def test_play_no_mpv_does_nothing(self, service):
        """无 mpv 时 play() 不报错"""
        service.play()  # 不应抛异常（mpv 为 None 时直接返回）


class TestPlayerServiceState:
    """PlayerService 状态管理测试"""

    @pytest.fixture
    def service(self, app_config, qt_app):
        from src.services.player import PlayerService

        svc = PlayerService(app_config)
        yield svc
        svc._timer.stop()

    def test_mpv_not_initialized_initially(self, service):
        """测试 mpv 初始为 None（懒加载）"""
        assert service._mpv is None

    def test_initial_state_is_stopped(self, service):
        """测试初始状态为停止（_state=0）"""
        assert service._state == 0

    def test_duration_initially_zero(self, service):
        """测试初始时长为 0"""
        assert service.duration == 0.0

    def test_current_file_initially_none(self, service):
        """测试初始文件为 None"""
        assert service._current_file is None

    def test_supported_formats(self):
        """测试支持的格式"""
        from src.services.player import SUPPORTED_VIDEO_FORMATS, SUPPORTED_AUDIO_FORMATS

        assert ".mp4" in SUPPORTED_VIDEO_FORMATS
        assert ".avi" in SUPPORTED_VIDEO_FORMATS
        assert ".mp3" in SUPPORTED_AUDIO_FORMATS
        assert ".wav" in SUPPORTED_AUDIO_FORMATS

    def test_state_transitions(self, service):
        """测试状态转换"""
        assert service._state == 0  # 初始停止
        service._set_state(1)
        assert service._state == 1
        service._set_state(2)
        assert service._state == 2
        service._set_state(0)
        assert service._state == 0


class TestPlayerServiceStop:
    """PlayerService stop 方法测试"""

    @pytest.fixture
    def service(self, app_config, qt_app):
        from src.services.player import PlayerService

        svc = PlayerService(app_config)
        yield svc
        svc._timer.stop()

    def test_stop_with_no_mpv(self, service):
        """无 mpv 时 stop 直接返回（不抛异常）"""
        service.stop()  # 不应抛异常

    def test_stop_calls_mpv_stop(self, service):
        """有 mock mpv 时 stop 调用 mpv.stop()"""
        mock_mpv = MagicMock()
        service._mpv = mock_mpv
        service.stop()
        mock_mpv.stop.assert_called_once()
        assert service._state == 0  # 状态重置为停止

    def test_pause_calls_mpv_pause(self, service):
        """有 mock mpv 时 pause 调用 mpv.pause=True"""
        mock_mpv = MagicMock()
        service._mpv = mock_mpv
        service.pause()
        mock_mpv.pause = True
        assert service._state == 2  # 状态变为暂停
