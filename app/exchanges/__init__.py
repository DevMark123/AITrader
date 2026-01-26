"""交易所接口模块。

提供统一的交易所接口，支持多个交易所。
"""

from app.exchanges.base import (
    BaseExchange,
    BalanceInfo,
    PositionInfo,
    OrderResult,
    ExchangeError,
    NetworkError,
    AuthenticationError,
    InsufficientBalance,
    SymbolNotFound,
    InvalidOrderError,
)
from app.exchanges.binance import BinanceFutures
from app.exchanges.hyperliquid_sdk import HyperliquidSDK
from app.exchanges.factory import ExchangeFactory
from app.exchanges.connection_pool import ExchangeConnectionPool, get_connection_pool

__all__ = [
    # 基础接口
    "BaseExchange",
    "BalanceInfo",
    "PositionInfo",
    "OrderResult",
    # 异常
    "ExchangeError",
    "NetworkError",
    "AuthenticationError",
    "InsufficientBalance",
    "SymbolNotFound",
    "InvalidOrderError",
    # 具体实现
    "BinanceFutures",
    "HyperliquidSDK",  # 官方SDK实现
    # 工厂
    "ExchangeFactory",
    # 连接池
    "ExchangeConnectionPool",
    "get_connection_pool",
]
