"""交易所基础接口。

定义所有交易所必须实现的抽象接口。
"""

from abc import ABC, abstractmethod
from typing import List, Optional, Dict, Any

from pydantic import BaseModel

from app.utils.logger import logger


# ============================================================================
# 数据模型
# ============================================================================

class BalanceInfo(BaseModel):
    """余额信息。

    Attributes:
        total_wallet_balance: 总钱包余额
        withdrawable: 可提取余额
        total_margin_used: 总已用保证金
        total_unrealized_profit: 未实现盈亏
    """
    total_wallet_balance: float
    withdrawable: float
    total_margin_used: float
    total_unrealized_profit: float


class PositionInfo(BaseModel):
    """持仓信息。

    Attributes:
        symbol: 交易对符号
        side: 持仓方向 ("long" or "short")
        position_amt: 持仓数量
        entry_price: 入场价格
        mark_price: 标记价格
        un_realized_profit: 未实现盈亏
        leverage: 杠杆倍数
        liquidation_price: 强平价格
        margin_used: 使用的保证金（从API获取）
        return_on_equity: 收益率（从API获取）
        take_profit_price: 止盈价格（可选）
        stop_loss_price: 止损价格（可选）
        open_time: 开仓时间戳（毫秒，可选）
    """
    symbol: str
    side: str  # "long" or "short"
    position_amt: float
    entry_price: float
    mark_price: float
    un_realized_profit: float
    leverage: int
    liquidation_price: float
    margin_used: Optional[float] = None  # 从API获取的保证金
    return_on_equity: Optional[float] = None  # 从API获取的收益率
    take_profit_price: Optional[float] = None
    stop_loss_price: Optional[float] = None
    open_time: Optional[int] = None  # 开仓时间（毫秒时间戳）


class OrderResult(BaseModel):
    """订单结果。

    Attributes:
        order_id: 订单ID
        symbol: 交易对符号
        price: 成交价格（市价单可能为None）
        quantity: 数量
        status: 订单状态 ("filled", "failed", "pending")
        error: 错误信息（如果失败）
    """
    order_id: Optional[int] = None
    symbol: str
    price: Optional[float] = None
    quantity: float
    status: str
    error: Optional[str] = None


# ============================================================================
# 异常类
# ============================================================================

class ExchangeError(Exception):
    """交易所基础异常。"""
    pass


class NetworkError(ExchangeError):
    """网络请求失败。"""
    pass


class AuthenticationError(ExchangeError):
    """认证失败。"""
    pass


class InsufficientBalance(ExchangeError):
    """余额不足。"""
    pass


class SymbolNotFound(ExchangeError):
    """交易对不存在。"""
    pass


class InvalidOrderError(ExchangeError):
    """订单无效。"""
    pass


# ============================================================================
# 抽象基类
# ============================================================================

class BaseExchange(ABC):
    """交易所基础接口（抽象类）。

    所有交易所实现都必须继承此类并实现所有抽象方法。
    """

    def __init__(self, config: dict):
        """初始化交易所。

        Args:
            config: 配置字典，包含API密钥等
        """
        self.config = config
        self.testnet = config.get("testnet", False)
        self._client = None  # 子类实现具体的客户端

        # 降低日志级别，避免终端信息过多
        logger.debug(f"初始化交易所: {self.__class__.__name__}, 测试网: {self.testnet}")

    @abstractmethod
    async def connect(self) -> bool:
        """建立连接。

        Returns:
            bool: 连接是否成功
        """
        pass

    @abstractmethod
    async def disconnect(self) -> bool:
        """断开连接。

        Returns:
            bool: 断开是否成功
        """
        pass

    @abstractmethod
    async def get_balance(self) -> BalanceInfo:
        """获取账户余额。

        Returns:
            BalanceInfo: 余额信息

        Raises:
            NetworkError: 网络请求失败
            AuthenticationError: 认证失败
        """
        pass

    @abstractmethod
    async def get_positions(self) -> List[PositionInfo]:
        """获取所有持仓。

        Returns:
            List[PositionInfo]: 持仓列表，只包含有持仓的币种

        Raises:
            NetworkError: 网络请求失败
        """
        pass

    @abstractmethod
    async def set_leverage(self, symbol: str, leverage: int) -> bool:
        """设置杠杆倍数。

        Args:
            symbol: 交易对符号（如 "BTCUSDT"）
            leverage: 杠杆倍数（1-125）

        Returns:
            bool: 是否成功

        Raises:
            ValueError: 杠杆倍数无效
            ExchangeError: 交易所返回错误
        """
        pass

    @abstractmethod
    async def open_long(
        self,
        symbol: str,
        quantity: float,
        leverage: int
    ) -> OrderResult:
        """开多仓。

        Args:
            symbol: 交易对符号
            quantity: 数量（币的数量，不是USDT价值）
            leverage: 杠杆倍数

        Returns:
            OrderResult: 订单结果

        Raises:
            InsufficientBalance: 余额不足
            SymbolNotFound: 交易对不存在
            ExchangeError: 交易所返回错误
        """
        pass

    @abstractmethod
    async def open_short(
        self,
        symbol: str,
        quantity: float,
        leverage: int
    ) -> OrderResult:
        """开空仓。

        Args:
            symbol: 交易对符号
            quantity: 数量（币的数量，不是USDT价值）
            leverage: 杠杆倍数

        Returns:
            OrderResult: 订单结果
        """
        pass

    @abstractmethod
    async def close_long(
        self,
        symbol: str,
        quantity: float = 0
    ) -> OrderResult:
        """平多仓。

        Args:
            symbol: 交易对符号
            quantity: 数量，0表示全部平仓

        Returns:
            OrderResult: 订单结果
        """
        pass

    @abstractmethod
    async def close_short(
        self,
        symbol: str,
        quantity: float = 0
    ) -> OrderResult:
        """平空仓。

        Args:
            symbol: 交易对符号
            quantity: 数量，0表示全部平仓

        Returns:
            OrderResult: 订单结果
        """
        pass

    @abstractmethod
    async def get_market_price(self, symbol: str) -> float:
        """获取当前市场价格。

        Args:
            symbol: 交易对符号

        Returns:
            float: 当前价格

        Raises:
            SymbolNotFound: 交易对不存在
        """
        pass

    @abstractmethod
    async def set_stop_loss(
        self,
        symbol: str,
        position_side: str,
        quantity: float,
        stop_price: float
    ) -> bool:
        """设置止损单。

        Args:
            symbol: 交易对符号
            position_side: 持仓方向 ("LONG" or "SHORT")
            quantity: 数量
            stop_price: 止损价格

        Returns:
            bool: 是否成功
        """
        pass

    @abstractmethod
    async def set_take_profit(
        self,
        symbol: str,
        position_side: str,
        quantity: float,
        take_profit_price: float
    ) -> bool:
        """设置止盈单。

        Args:
            symbol: 交易对符号
            position_side: 持仓方向 ("LONG" or "SHORT")
            quantity: 数量
            take_profit_price: 止盈价格

        Returns:
            bool: 是否成功
        """
        pass

    @abstractmethod
    async def cancel_all_orders(self, symbol: str) -> bool:
        """取消该币种的所有挂单。

        Args:
            symbol: 交易对符号

        Returns:
            bool: 是否成功
        """
        pass

    @abstractmethod
    async def format_quantity(self, symbol: str, quantity: float) -> str:
        """格式化数量到交易所要求的精度。

        Args:
            symbol: 交易对符号
            quantity: 原始数量

        Returns:
            str: 格式化后的数量字符串
        """
        pass

    @abstractmethod
    async def get_order_history(
        self,
        symbol: str,
        limit: int = 100,
        order_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """获取订单历史记录，用于查找被动平仓的实际成交价格。

        Args:
            symbol: 交易对符号（如 "BTCUSDT"）
            limit: 返回记录数量限制
            order_id: 可选，查询特定订单ID

        Returns:
            订单历史列表，每个订单包含:
            {
                "order_id": str,
                "symbol": str,
                "side": str,  # BUY/SELL
                "order_type": str,  # MARKET/LIMIT/STOP
                "quantity": float,
                "filled_quantity": float,
                "avg_price": float,  # 平均成交价
                "status": str,  # FILLED/CANCELED/EXPIRED
                "time": int,  # 成交时间戳（毫秒）
                "commission": float,  # 手续费
                "realized_pnl": float  # 已实现盈亏（可选）
            }

        Raises:
            NetworkError: 网络请求失败
            AuthenticationError: 认证失败
        """
        pass

    # ============================================================================
    # 异步上下文管理器
    # ============================================================================

    async def __aenter__(self):
        """异步上下文管理器入口。"""
        await self.connect()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """异步上下文管理器出口。"""
        await self.disconnect()
