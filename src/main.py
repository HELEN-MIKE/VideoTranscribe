"""
VideoTranscribe 程序入口
"""

import sys
import os

# ── macOS dyld 动态库路径配置 ─────────────────────────────────
# 核心策略: 隔离 PyAV FFmpeg 与 Homebrew FFmpeg，通过 @loader_path + 符号链接实现
#
# 方案说明:
# 1. PyAV 17.0.0 的 av/.dylibs/ 使用 @loader_path 自包含加载（PyAV 内部 FFmpeg）
# 2. libmpv_patched.dylib 通过 install_name_tool 补丁改为 @loader_path，
#    符号链接到 venv/site-packages/ 下的 Homebrew FFmpeg 库
# 3. Homebrew ffmpeg 二进制通过硬编码的 /opt/homebrew/Cellar/ffmpeg/8.1/lib/ 自包含
# 4. libav_display_stub.dylib 通过 DYLD_INSERT_LIBRARIES 提供 PyAV 缺失的符号
#
# 加载分工:
#   - PyAV → av/.dylibs/（@loader_path 自加载，完全隔离）
#   - libmpv → venv/site-packages/ 下符号链接 → Homebrew FFmpeg（@loader_path 解析）
#   - ffmpeg 二进制 → /opt/homebrew/Cellar/ffmpeg/8.1/lib/（硬编码，不受 DYLD_LIBRARY_PATH 影响）
#   - libplacebo, libass → /opt/homebrew/lib/（DYLD_FALLBACK_LIBRARY_PATH）
# ───────────────────────────────────────────────────────────────

_pyav_dylibs = (
    "/Users/dlj/MyPython/VideoTranscribe/.venv/lib/python3.12/site-packages/av/.dylibs"
)
_venv_site_packages = (
    "/Users/dlj/MyPython/VideoTranscribe/.venv/lib/python3.12/site-packages"
)
_homebrew_lib = "/opt/homebrew/lib"
_stub_dylib = (
    "/Users/dlj/MyPython/VideoTranscribe/.venv/lib/python3.12/site-packages/av/.dylibs/libav_display_stub.dylib"
)

if os.path.exists(_homebrew_lib):
    # DYLD_INSERT_LIBRARIES: 在所有库加载前预加载 stub，填补 PyAV FFmpeg 缺失的符号
    _cur_insert = os.environ.get("DYLD_INSERT_LIBRARIES", "")
    if _stub_dylib not in _cur_insert:
        os.environ["DYLD_INSERT_LIBRARIES"] = (
            f"{_stub_dylib}:{_cur_insert}" if _cur_insert else _stub_dylib
        )

    # DYLD_LIBRARY_PATH: PyAV 和 libmpv 各走各的 @loader_path，互不干扰
    #   1. venv/site-packages/  → libmpv_patched.dylib 的 @loader_path 解析
    #      （已通过 install_name_tool 补丁，符号链接到 Homebrew FFmpeg 库）
    #   2. av/.dylibs/           → PyAV 内部 FFmpeg（@loader_path 自包含）
    # 注意：不放 Homebrew 显式路径，避免 Homebrew ffmpeg 二进制被 PyAV dylibs 劫持
    _cur_dylp = os.environ.get("DYLD_LIBRARY_PATH", "")
    _parts = [_venv_site_packages, _pyav_dylibs]
    _new_dylp = ":".join(p for p in _parts if os.path.exists(p))
    if _cur_dylp:
        _new_dylp = f"{_new_dylp}:{_cur_dylp}"
    os.environ["DYLD_LIBRARY_PATH"] = _new_dylp

    _cur_fallback = os.environ.get("DYLD_FALLBACK_LIBRARY_PATH", "")
    if _homebrew_lib not in _cur_fallback:
        os.environ["DYLD_FALLBACK_LIBRARY_PATH"] = (
            f"{_homebrew_lib}:{_cur_fallback}" if _cur_fallback else _homebrew_lib
        )

# 确保项目根目录在 Python 路径中
_project_root = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _project_root)

from PySide6.QtWidgets import QApplication

from src.core.logger import setup_logger
from src.core.config import AppConfig
from src.ui.main_window import MainWindow


def main() -> None:
    """程序主入口"""
    # 初始化日志
    logger = setup_logger("videotranscribe")
    logger.info("=" * 50)
    logger.info("VideoTranscribe 启动中...")
    logger.info("=" * 50)

    # 加载配置
    config = AppConfig()
    logger.info(f"配置加载完成: {config.config_dir}")

    # 创建 Qt 应用
    app = QApplication(sys.argv)
    app.setApplicationName("VideoTranscribe")
    app.setApplicationVersion("0.1.0")

    # 应用样式
    _apply_stylesheet(app, config.theme)

    # 创建并显示主窗口
    window = MainWindow(config)
    window.show()

    logger.info("主窗口已显示，启动完成")

    # 事件循环
    sys.exit(app.exec())


def _apply_stylesheet(app: QApplication, theme: str = "light") -> None:
    """应用全局样式表"""
    if theme == "dark":
        app.setStyleSheet(_DARK_STYLESHEET)
    else:
        app.setStyleSheet(_LIGHT_STYLESHEET)


# ---------------------------------------------------------------------------
# 全局样式表
# ---------------------------------------------------------------------------

_LIGHT_STYLESHEET = """
QWidget {
    font-family: "Segoe UI", -apple-system, "SF Pro Display",
                 "Ubuntu", "Microsoft YaHei", "PingFang SC", sans-serif;
    font-size: 14px;
}

QMainWindow {
    background-color: #F7FAFC;
}

QPushButton {
    background-color: #4A90E2;
    color: white;
    border: none;
    border-radius: 6px;
    padding: 8px 20px;
    font-size: 14px;
    font-weight: 500;
}
QPushButton:hover {
    background-color: #357ABD;
}
QPushButton:pressed {
    background-color: #2B6CB0;
}
QPushButton:disabled {
    background-color: #A0AEC0;
    color: #E2E8F0;
}

QPushButton[secondary="true"] {
    background-color: white;
    color: #4A90E2;
    border: 1px solid #4A90E2;
}
QPushButton[secondary="true"]:hover {
    background-color: #EBF8FF;
}

QLineEdit, QTextEdit {
    background-color: white;
    border: 1px solid #E2E8F0;
    border-radius: 6px;
    padding: 8px 12px;
    color: #2D3748;
}
QLineEdit:focus, QTextEdit:focus {
    border: 1px solid #4A90E2;
}

QLabel {
    color: #2D3748;
}

QScrollBar:vertical {
    width: 8px;
    background: #F7FAFC;
}
QScrollBar::handle:vertical {
    background: #CBD5E0;
    border-radius: 4px;
}
QScrollBar::handle:vertical:hover {
    background: #A0AEC0;
}

QMenuBar {
    background-color: #FFFFFF;
    border-bottom: 1px solid #E2E8F0;
}
QMenuBar::item:selected {
    background-color: #EBF8FF;
}
"""

_DARK_STYLESHEET = """
QWidget {
    font-family: "Segoe UI", -apple-system, "SF Pro Display",
                 "Ubuntu", "Microsoft YaHei", "PingFang SC", sans-serif;
    font-size: 14px;
    color: #F7FAFC;
}

QMainWindow {
    background-color: #1A202C;
}

QPushButton {
    background-color: #4A90E2;
    color: white;
    border: none;
    border-radius: 6px;
    padding: 8px 20px;
    font-size: 14px;
    font-weight: 500;
}
QPushButton:hover {
    background-color: #357ABD;
}
QPushButton:disabled {
    background-color: #4A5568;
    color: #718096;
}

QLineEdit, QTextEdit {
    background-color: #2D3748;
    border: 1px solid #4A5568;
    border-radius: 6px;
    padding: 8px 12px;
    color: #F7FAFC;
}

QScrollBar:vertical {
    width: 8px;
    background: #1A202C;
}
QScrollBar::handle:vertical {
    background: #4A5568;
    border-radius: 4px;
}
"""


if __name__ == "__main__":
    main()
