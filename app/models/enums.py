"""枚举类型定义。

NoFX AI Trading System 枚举类型。
"""

from enum import Enum


class ExchangeType(str, Enum):
    """交易所类型枚举。"""

    BINANCE = "binance"
    HYPERLIQUID = "hyperliquid"
    ASTER = "aster"


class AIProvider(str, Enum):
    """AI提供商枚举。"""

    DEEPSEEK = "deepseek"
    QWEN = "qwen"
    CUSTOM = "custom"
    OPENAI = "openai"
    ANTHROPIC = "anthropic"


class TradingAction(str, Enum):
    """交易动作枚举。"""

    OPEN_LONG = "open_long"
    OPEN_SHORT = "open_short"
    CLOSE_LONG = "close_long"
    CLOSE_SHORT = "close_short"
    HOLD = "hold"
    WAIT = "wait"


class OrderSide(str, Enum):
    """订单方向枚举。"""

    BUY = "buy"
    SELL = "sell"


class OrderType(str, Enum):
    """订单类型枚举。"""

    MARKET = "market"
    LIMIT = "limit"
    STOP_MARKET = "stop_market"
    STOP_LIMIT = "stop_limit"


class PositionSide(str, Enum):
    """持仓方向枚举。"""

    LONG = "long"
    SHORT = "short"


class TraderStatus(str, Enum):
    """交易员状态枚举。"""

    IDLE = "idle"
    SCANNING = "scanning"
    ANALYZING = "analyzing"
    TRADING = "trading"
    ERROR = "error"
    STOPPED = "stopped"


class DecisionStatus(str, Enum):
    """决策状态枚举。"""

    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXECUTED = "executed"
    FAILED = "failed"


class RiskLevel(str, Enum):
    """风险等级枚举。"""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    EXTREME = "extreme"


class IntervalType(str, Enum):
    """K线间隔类型枚举。"""

    MINUTE_1 = "1m"
    MINUTE_3 = "3m"
    MINUTE_5 = "5m"
    MINUTE_15 = "15m"
    MINUTE_30 = "30m"
    HOUR_1 = "1h"
    HOUR_2 = "2h"
    HOUR_4 = "4h"
    HOUR_6 = "6h"
    HOUR_12 = "12h"
    DAY_1 = "1d"
    WEEK_1 = "1w"


class TimeInForce(str, Enum):
    """订单有效期枚举。"""

    GTC = "GTC"  # Good Till Cancelled
    IOC = "IOC"  # Immediate Or Cancel
    FOK = "FOK"  # Fill Or Kill
    GTD = "GTD"  # Good Till Date


class ErrorCode(str, Enum):
    """错误码枚举。"""

    # 通用错误 1000-1999
    UNKNOWN_ERROR = "UNKNOWN_ERROR"
    INVALID_REQUEST = "INVALID_REQUEST"
    UNAUTHORIZED = "UNAUTHORIZED"
    FORBIDDEN = "FORBIDDEN"
    NOT_FOUND = "NOT_FOUND"
    RATE_LIMIT = "RATE_LIMIT"

    # 用户错误 2000-2999
    USER_NOT_FOUND = "USER_NOT_FOUND"
    INVALID_CREDENTIALS = "INVALID_CREDENTIALS"
    USER_ALREADY_EXISTS = "USER_ALREADY_EXISTS"
    OTP_REQUIRED = "OTP_REQUIRED"
    OTP_INVALID = "OTP_INVALID"

    # 交易员错误 3000-3999
    TRADER_NOT_FOUND = "TRADER_NOT_FOUND"
    TRADER_ALREADY_RUNNING = "TRADER_ALREADY_RUNNING"
    TRADER_NOT_RUNNING = "TRADER_NOT_RUNNING"
    INVALID_AI_MODEL = "INVALID_AI_MODEL"
    INVALID_EXCHANGE = "INVALID_EXCHANGE"

    # 交易所错误 4000-4999
    EXCHANGE_CONNECTION_FAILED = "EXCHANGE_CONNECTION_FAILED"
    EXCHANGE_API_ERROR = "EXCHANGE_API_ERROR"
    INSUFFICIENT_BALANCE = "INSUFFICIENT_BALANCE"
    ORDER_FAILED = "ORDER_FAILED"
    POSITION_NOT_FOUND = "POSITION_NOT_FOUND"

    # AI服务错误 5000-5999
    AI_SERVICE_ERROR = "AI_SERVICE_ERROR"
    AI_MODEL_NOT_AVAILABLE = "AI_MODEL_NOT_AVAILABLE"
    AI_RATE_LIMIT = "AI_RATE_LIMIT"
    INVALID_DECISION = "INVALID_DECISION"

    # 市场数据错误 6000-6999
    MARKET_DATA_UNAVAILABLE = "MARKET_DATA_UNAVAILABLE"
    SYMBOL_NOT_FOUND = "SYMBOL_NOT_FOUND"
    INVALID_SYMBOL = "INVALID_SYMBOL"
