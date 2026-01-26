"""Application Configuration Management.

AI-TRADER 配置管理。
支持环境变量加载、配置验证、敏感信息加密和热加载。
"""

import secrets
from functools import lru_cache
from pathlib import Path
from typing import Literal

import logging
from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)


class Settings(BaseSettings):
    """Application settings.

    从 .env 文件和环境变量加载配置。
    支持配置验证和默认值。
    """

    # =========================================================================
    # 应用基础配置
    # =========================================================================
    APP_NAME: str = "AI-TRADER"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False
    ENVIRONMENT: Literal["development", "testing", "production"] = "development"

    # =========================================================================
    # 服务器配置
    # =========================================================================
    HOST: str = "0.0.0.0"
    PORT: int = Field(default=8080, ge=1024, le=65535)
    WORKERS: int = Field(default=1, ge=1, le=16)

    # =========================================================================
    # 数据库配置
    # =========================================================================
    DATABASE_URL: str = Field(
        default="sqlite+aiosqlite:///./ai_trader.db",
        description="数据库连接URL"
    )
    DATABASE_ECHO: bool = False  # SQL语句日志

    # =========================================================================
    # 安全配置
    # =========================================================================
    # JWT配置
    SECRET_KEY: SecretStr = Field(
        default=SecretStr("your-secret-key-change-in-production"),
        description="JWT密钥（生产环境必须修改）"
    )
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=1440, ge=1, le=43200)  # 最长30天
    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(default=30, ge=1, le=365)

    # 密码策略
    PASSWORD_MIN_LENGTH: int = Field(default=8, ge=6, le=128)
    PASSWORD_REQUIRE_UPPERCASE: bool = True
    PASSWORD_REQUIRE_LOWERCASE: bool = True
    PASSWORD_REQUIRE_DIGIT: bool = True
    PASSWORD_REQUIRE_SPECIAL: bool = False

    # OTP配置
    OTP_ISSUER: str = "AI-TRADER"
    OTP_DIGITS: Literal[6, 8] = 6

    # =========================================================================
    # CORS配置
    # =========================================================================
    CORS_ORIGINS: list[str] = Field(
        default=["http://localhost:3000", "http://localhost:8080"],
        description="允许的CORS源"
    )
    CORS_ALLOW_CREDENTIALS: bool = True
    CORS_ALLOW_METHODS: list[str] = ["*"]
    CORS_ALLOW_HEADERS: list[str] = ["*"]

    # =========================================================================
    # AI服务配置
    # =========================================================================
    # OpenAI (兼容DeepSeek、Qwen等)
    OPENAI_API_KEY: SecretStr = Field(default=SecretStr(""), description="OpenAI API密钥")
    OPENAI_BASE_URL: str = "https://api.openai.com/v1"
    OPENAI_DEFAULT_MODEL: str = "gpt-4"
    OPENAI_TEMPERATURE: float = Field(default=0.7, ge=0.0, le=2.0)
    OPENAI_MAX_TOKENS: int = Field(default=4096, ge=1, le=128000)

    # Anthropic (Claude)
    ANTHROPIC_API_KEY: SecretStr = Field(default=SecretStr(""), description="Anthropic API密钥")
    ANTHROPIC_DEFAULT_MODEL: str = "claude-3-opus-20240229"
    ANTHROPIC_MAX_TOKENS: int = Field(default=4096, ge=1, le=200000)

    # 默认AI提供商
    DEFAULT_AI_PROVIDER: Literal["openai", "anthropic", "deepseek", "qwen"] = "openai"
    DEFAULT_AI_MODEL: str = "gpt-4"

    # AI请求配置
    AI_TIMEOUT_SECONDS: int = Field(default=30, ge=5, le=300)
    AI_MAX_RETRIES: int = Field(default=3, ge=0, le=10)
    AI_RETRY_DELAY_SECONDS: float = Field(default=1.0, ge=0.1, le=10.0)

    # =========================================================================
    # 交易所配置
    # =========================================================================
    # Binance
    BINANCE_API_KEY: SecretStr = Field(default=SecretStr(""), description="Binance API密钥")
    BINANCE_API_SECRET: SecretStr = Field(default=SecretStr(""), description="Binance API密钥")
    BINANCE_TESTNET: bool = True
    BINANCE_DEFAULT_LEVERAGE: int = Field(default=3, ge=1, le=125)

    # Hyperliquid DEX
    HYPERLIQUID_PRIVATE_KEY: SecretStr = Field(default=SecretStr(""), description="Hyperliquid私钥")
    HYPERLIQUID_TESTNET: bool = True
    HYPERLIQUID_BASE_URL: str = "https://api.hyperliquid.xyz"
    HYPERLIQUID_TESTNET_BASE_URL: str = "https://api.hyperliquid-testnet.xyz"

    # Aster DEX
    ASTER_PRIVATE_KEY: SecretStr = Field(default=SecretStr(""), description="Aster私钥")
    ASTER_TESTNET: bool = True
    ASTER_BASE_URL: str = "https://aster.woo.network"

    # 交易所通用配置
    EXCHANGE_TIMEOUT_SECONDS: int = Field(default=10, ge=1, le=60)
    EXCHANGE_RATE_LIMIT: int = Field(default=1200, ge=1, le=10000)  # 每分钟请求数

    # =========================================================================
    # 交易配置
    # =========================================================================
    # 仓位限制
    MAX_POSITIONS: int = Field(default=5, ge=1, le=20)
    MAX_POSITION_SIZE_USD: float = Field(default=10000.0, ge=50.0, le=1000000.0)

    # 杠杆限制
    MAX_LEVERAGE_BTC_ETH: int = Field(default=10, ge=1, le=125)
    MAX_LEVERAGE_ALTCOIN: int = Field(default=5, ge=1, le=125)
    DEFAULT_LEVERAGE: int = Field(default=2, ge=1, le=125)

    # 风险管理
    MIN_RISK_REWARD_RATIO: float = Field(default=0.333, ge=0.1, le=1.0)  # 1:3 = 0.333
    MAX_RISK_PER_TRADE_PCT: float = Field(default=0.10, ge=0.001, le=0.1)  # 10%
    MAX_DAILY_LOSS_PCT: float = Field(default=0.20, ge=0.01, le=0.2)  # 5%

    # 仓位比例配置
    MIN_POSITION_EQUITY_RATIO: float = Field(default=0.3, ge=0.1, le=0.5)  # 最小仓位30%
    MAX_POSITION_EQUITY_RATIO: float = Field(default=1.0, ge=0.5, le=2.0)  # 最大仓位100%
    MIN_ALT_POSITION_RATIO: float = Field(default=0.8, ge=0.5, le=1.5)  # 山寨最小80%
    MAX_ALT_POSITION_RATIO: float = Field(default=1.5, ge=1.0, le=3.0)  # 山寨最大150%
    MIN_BTC_ETH_POSITION_RATIO: float = Field(default=2.0, ge=1.0, le=3.0)  # BTC最小200%
    MAX_BTC_ETH_POSITION_RATIO: float = Field(default=5.0, ge=3.0, le=10.0)  # BTC最大500%
    MARGIN_USAGE_LIMIT: float = Field(default=0.9, ge=0.5, le=0.95)  # 保证金使用率90%

    # 流动性过滤
    MIN_LIQUIDITY_USD: int = Field(default=15_000_000, ge=1_000_000, le=1_000_000_000)
    MIN_VOLUME_24H_USD: int = Field(default=10_000_000, ge=1_000_000, le=1_000_000_000)

    # 交易间隔
    TRADING_INTERVAL_MINUTES: int = Field(default=5, ge=1, le=60)

    # 止损止盈
    DEFAULT_STOP_LOSS_PCT: float = Field(default=0.02, ge=0.005, le=0.1)  # 2%
    DEFAULT_TAKE_PROFIT_PCT: float = Field(default=0.06, ge=0.01, le=0.5)  # 6%

    # =========================================================================
    # 市场数据配置
    # =========================================================================
    # K线间隔
    CHART_INTERVALS: list[str] = ["1m", "3m", "5m", "15m", "1h", "4h", "1d"]
    DEFAULT_INTERVAL: str = "3m"

    # 技术指标
    INDICATORS_ENABLED: list[str] = [
        "ema", "macd", "rsi", "atr", "bollinger_bands"
    ]

    # 数据源
    COIN_POOL_API_URL: str = ""
    OI_TOP_API_URL: str = ""
    USE_DEFAULT_COINS: bool = True

    # =========================================================================
    # 日志配置
    # =========================================================================
    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    LOG_DIR: str = "./logs"
    LOG_FILE_MAX_BYTES: int = Field(default=10 * 1024 * 1024, ge=1_000_000, le=1_000_000_000)  # 10MB
    LOG_FILE_BACKUP_COUNT: int = Field(default=5, ge=0, le=50)

    # 决策日志
    DECISION_LOG_ENABLED: bool = True
    DECISION_LOG_RETENTION_DAYS: int = Field(default=30, ge=1, le=365)

    # =========================================================================
    # 管理员配置
    # =========================================================================
    ADMIN_MODE: bool = False  # 无需登录的管理员模式
    ADMIN_EMAIL: str = "admin@ai-trader.com"
    ADMIN_PASSWORD: str = "change-me-immediately"

    # =========================================================================
    # 监控配置
    # =========================================================================
    PROMETHEUS_ENABLED: bool = False
    PROMETHEUS_PORT: int = Field(default=9090, ge=1024, le=65535)

    # 健康检查
    HEALTH_CHECK_INTERVAL_SECONDS: int = Field(default=60, ge=10, le=600)

    # =========================================================================
    # 持仓监控配置
    # =========================================================================
    # 持仓监控间隔（秒）
    POSITION_MONITOR_INTERVAL_SECONDS: int = Field(default=60, ge=10, le=600)
    # 订单状态检查间隔（秒）
    ORDER_CHECK_INTERVAL_SECONDS: int = Field(default=30, ge=10, le=300)
    # 是否启用持仓监控
    ENABLE_POSITION_MONITOR: bool = True
    # 是否启用订单状态跟踪
    ENABLE_ORDER_TRACKING: bool = True

    # 持仓监控详细配置
    # 价格容忍度（用于判断是否接近止损/止盈价）
    POSITION_MONITOR_EXIT_PRICE_TOLERANCE: float = 0.01  # 1%价格容忍度
    # 数量匹配容忍度（用于匹配平仓订单）
    POSITION_MONITOR_QUANTITY_TOLERANCE: float = 0.001  # 数量匹配容忍度
    # 是否启用订单历史查询（从交易所获取实际成交价格）
    POSITION_MONITOR_ENABLE_ORDER_HISTORY_QUERY: bool = True
    # 是否在查询失败时使用标记价格（最后手段）
    POSITION_MONITOR_FALLBACK_TO_MARK_PRICE: bool = False

    # 告警配置
    # 大额亏损告警阈值（美元）
    ALERT_LARGE_LOSS_THRESHOLD_USD: float = 100.0
    # 大额盈利通知阈值（美元）
    ALERT_LARGE_GAIN_THRESHOLD_USD: float = 500.0

    # =========================================================================
    # 性能配置
    # =========================================================================
    ASYNC_TASK_TIMEOUT: int = Field(default=300, ge=30, le=3600)  # 5分钟
    MAX_CONCURRENT_TASKS: int = Field(default=10, ge=1, le=100)

    # =========================================================================
    # 功能开关
    # =========================================================================
    ENABLE_TRADING: bool = False  # 生产环境启用真实交易
    ENABLE_AUTO_TRADING: bool = False  # 自动交易开关
    ENABLE_SIGNALS: bool = True  # 信号通知
    ENABLE_BACKTEST: bool = True  # 回测功能
    ENABLE_REVERSE_OPERATIONS: bool = False  # 反向交易操作（反转AI的多空决策）

    # =========================================================================
    # 经验学习配置
    # =========================================================================
    EXPERIENCE_ENABLED: bool = True  # 是否启用经验学习
    EXPERIENCE_TRADE_COUNT: int = Field(default=50, ge=10, le=500)  # 获取交易数量
    EXPERIENCE_UPDATE_INTERVAL_HOURS: int = Field(default=10, ge=1, le=168)  # 更新间隔（小时）
    EXPERIENCE_DATA_DIR: str = "./data/experience"  # 数据存储目录
    EXPERIENCE_MAX_FILES: int = Field(default=5, ge=1, le=20)  # 保留的最大文件数
    EXPERIENCE_RETENTION_DAYS: int = Field(default=7, ge=1, le=30)  # 文件保留天数

    # =========================================================================
    # Pydantic配置
    # =========================================================================
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        env_prefix="",  # 环境变量前缀
        extra="ignore",  # 忽略额外的环境变量
    )

    # =========================================================================
    # 验证器
    # =========================================================================

    @field_validator("OTP_DIGITS", mode="before")
    @classmethod
    def parse_otp_digits(cls, v: str | int) -> int:
        """将OTP_DIGITS从字符串转换为整数。"""
        if isinstance(v, str):
            return int(v)
        return v

    @field_validator("SECRET_KEY")
    @classmethod
    def validate_secret_key(cls, v: SecretStr) -> SecretStr:
        """验证密钥强度。"""
        key = v.get_secret_value()
        if key == "your-secret-key-change-in-production":
            if cls.model_config.get("ENVIRONMENT") == "production":
                raise ValueError("SECRET_KEY must be changed in production")
        return v

    @field_validator("DATABASE_URL")
    @classmethod
    def validate_database_url(cls, v: str) -> str:
        """验证数据库URL格式。"""
        if not v.startswith(("sqlite", "postgresql", "mysql")):
            raise ValueError(f"Unsupported database: {v}")
        return v

    @model_validator(mode="after")
    def validate_environment_config(self) -> "Settings":
        """验证环境特定的配置。"""
        if self.ENVIRONMENT == "production":
            if self.DEBUG:
                raise ValueError("DEBUG cannot be True in production")
            if self.ADMIN_MODE:
                raise ValueError("ADMIN_MODE cannot be True in production")
            if not self.SECRET_KEY.get_secret_value() or len(self.SECRET_KEY.get_secret_value()) < 32:
                raise ValueError("SECRET_KEY must be at least 32 characters in production")
        return self

    @model_validator(mode="after")
    def validate_ai_config(self) -> "Settings":
        """验证AI配置。"""
        # 只在生产环境强制要求API密钥
        if self.ENVIRONMENT == "production":
            if self.DEFAULT_AI_PROVIDER == "openai" and not self.OPENAI_API_KEY.get_secret_value():
                raise ValueError("OPENAI_API_KEY is required when using OpenAI in production")
            if self.DEFAULT_AI_PROVIDER == "anthropic" and not self.ANTHROPIC_API_KEY.get_secret_value():
                raise ValueError("ANTHROPIC_API_KEY is required when using Anthropic in production")
        return self

    @model_validator(mode="after")
    def validate_reverse_operations_config(self) -> "Settings":
        """验证反向交易配置。

        反向交易会将AI的 open_long 变为 open_short，反之亦然。
        仅在开发/测试环境启用，生产环境需谨慎使用。
        """
        if self.ENABLE_REVERSE_OPERATIONS:
            if self.ENVIRONMENT == "production" and not self.ENABLE_TRADING:
                logger.warning(
                    "反向交易已启用，但真实交易未开启。"
                    "这仅影响模拟交易。"
                )
            elif self.ENVIRONMENT == "production" and self.ENABLE_TRADING:
                logger.warning(
                    "⚠️ 警告：生产环境启用了反向交易 + 真实交易！"
                    "这会反转所有AI的多空决策。"
                )
            elif self.ENVIRONMENT == "development":
                logger.info("反向交易模式已启用 - 仅影响模拟交易")

        return self

    # =========================================================================
    # 工具方法
    # =========================================================================

    def get_database_url(self, async_driver: bool = True) -> str:
        """获取数据库连接URL。

        Args:
            async_driver: 是否使用异步驱动

        Returns:
            str: 数据库连接URL
        """
        url = self.DATABASE_URL
        if async_driver and not url.startswith("sqlite+"):
            # 确保使用异步驱动
            if url.startswith("postgresql://"):
                url = url.replace("postgresql://", "postgresql+asyncpg://")
            elif url.startswith("mysql://"):
                url = url.replace("mysql://", "mysql+aiomysql://")
        return url

    def is_production(self) -> bool:
        """是否为生产环境。"""
        return self.ENVIRONMENT == "production"

    def is_development(self) -> bool:
        """是否为开发环境。"""
        return self.ENVIRONMENT == "development"

    def is_testing(self) -> bool:
        """是否为测试环境。"""
        return self.ENVIRONMENT == "testing"

    def get_ai_api_key(self, provider: str) -> str | None:
        """获取AI服务的API密钥。

        Args:
            provider: AI提供商（openai, anthropic, deepseek, qwen）

        Returns:
            str | None: API密钥或None
        """
        if provider == "openai":
            return self.OPENAI_API_KEY.get_secret_value()
        elif provider == "anthropic":
            return self.ANTHROPIC_API_KEY.get_secret_value()
        return None

    def get_exchange_credentials(self, exchange: str) -> tuple[str, str] | None:
        """获取交易所凭证。

        Args:
            exchange: 交易所名称（binance, hyperliquid, aster）

        Returns:
            tuple[str, str] | None: (api_key, secret_key) 或 None
        """
        if exchange == "binance":
            return (
                self.BINANCE_API_KEY.get_secret_value(),
                self.BINANCE_API_SECRET.get_secret_value()
            )
        elif exchange == "hyperliquid":
            return (self.HYPERLIQUID_PRIVATE_KEY.get_secret_value(), "")
        elif exchange == "aster":
            return (self.ASTER_PRIVATE_KEY.get_secret_value(), "")
        return None

    def get_leverage_limit(self, symbol: str) -> int:
        """获取杠杆限制。

        Args:
            symbol: 交易对符号

        Returns:
            int: 最大杠杆倍数
        """
        symbol_upper = symbol.upper()
        if any(coin in symbol_upper for coin in ["BTC", "ETH"]):
            return self.MAX_LEVERAGE_BTC_ETH
        return self.MAX_LEVERAGE_ALTCOIN

    def model_dump_safe(self) -> dict:
        """导出配置（隐藏敏感信息）。"""
        data = self.model_dump()
        # 隐藏敏感信息
        sensitive_keys = [
            "SECRET_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY",
            "BINANCE_API_KEY", "BINANCE_API_SECRET",
            "HYPERLIQUID_PRIVATE_KEY", "ASTER_PRIVATE_KEY",
            "ADMIN_PASSWORD"
        ]
        for key in sensitive_keys:
            if key in data:
                value = data[key]
                if isinstance(value, str):
                    data[key] = f"****{value[-4:]}" if len(value) > 4 else "****"
                elif isinstance(value, dict):
                    # 处理 SecretStr 类型
                    data[key] = "****"
        return data


# =============================================================================
# 全局配置实例
# =============================================================================

@lru_cache
def get_settings() -> Settings:
    """获取配置实例（缓存）。"""
    return Settings()


# 导出默认实例
settings = get_settings()


# =============================================================================
# 配置热加载支持
# =============================================================================

class ConfigManager:
    """配置管理器。

    支持配置热加载和变更通知。
    """

    _instance: Settings | None = None
    _listeners: list[callable] = []

    @classmethod
    def get_config(cls) -> Settings:
        """获取当前配置。"""
        if cls._instance is None:
            cls._instance = Settings()
        return cls._instance

    @classmethod
    def reload(cls) -> Settings:
        """重新加载配置。"""
        old_config = cls._instance
        cls._instance = Settings()

        # 通知所有监听器
        for listener in cls._listeners:
            try:
                listener(old_config, cls._instance)
            except Exception as e:
                print(f"Config listener error: {e}")

        return cls._instance

    @classmethod
    def register_listener(cls, callback: callable) -> None:
        """注册配置变更监听器。

        Args:
            callback: 回调函数，接收 (old_config, new_config) 参数
        """
        cls._listeners.append(callback)

    @classmethod
    def unregister_listener(cls, callback: callable) -> None:
        """注销配置变更监听器。"""
        if callback in cls._listeners:
            cls._listeners.remove(callback)


# 导出配置管理器
config_manager = ConfigManager()
