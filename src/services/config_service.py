"""配置服务（业务层封装，代理 src.core.config.AppConfig）"""

from src.core.config import AppConfig

# 直接复用 core.config
ConfigService = AppConfig

__all__ = ["ConfigService"]
