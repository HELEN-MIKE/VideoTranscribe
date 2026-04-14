"""
日志模块

提供分级日志记录能力，支持 DEBUG/INFO/WARNING/ERROR 四级。
日志同时输出到控制台和文件。
"""

import logging
import os
import sys
from pathlib import Path
from datetime import datetime
from typing import Optional


# 日志格式模板
_LOG_FORMAT = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


def setup_logger(
    name: str = "videotranscribe",
    level: int = logging.INFO,
    log_dir: Optional[str] = None,
) -> logging.Logger:
    """
    配置并返回一个 logger 实例。

    Args:
        name: logger 名称，默认 "videotranscribe"
        level: 日志级别，默认 INFO
        log_dir: 日志文件目录，默认 ~/.videotranscribe/logs/

    Returns:
        配置好的 Logger 实例
    """
    logger = logging.getLogger(name)
    logger.setLevel(level)

    # 避免重复添加 handler
    if logger.handlers:
        return logger

    # 控制台 Handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(level)
    console_handler.setFormatter(logging.Formatter(_LOG_FORMAT, _DATE_FORMAT))
    logger.addHandler(console_handler)

    # 文件 Handler
    if log_dir is None:
        log_dir = Path.home() / ".videotranscribe" / "logs"
    else:
        log_dir = Path(log_dir)

    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / f"videotranscribe_{datetime.now():%Y%m%d}.log"

    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)  # 文件记录所有级别
    file_handler.setFormatter(logging.Formatter(_LOG_FORMAT, _DATE_FORMAT))
    logger.addHandler(file_handler)

    logger.info(f"日志系统初始化完成，日志文件: {log_file}")
    return logger


def get_logger(name: str) -> logging.Logger:
    """
    获取指定名称的 logger。

    Args:
        name: logger 名称，通常传入 __name__

    Returns:
        Logger 实例
    """
    return logging.getLogger(name)
