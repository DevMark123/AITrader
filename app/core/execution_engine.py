"""交易执行引擎 - 负责执行真实的交易订单。

支持功能：
- 真实交易执行（通过交易所API）
- 模拟交易模式（纸面交易）
- 风险检查和仓位控制
- 止损止盈自动设置
- 交易记录持久化
"""

from abc import ABC, abstractmethod
from typing import Optional, Dict, List
from dataclasses import dataclass
from datetime import datetime
from enum import Enum

from sqlalchemy.ext.asyncio import AsyncSession

from app.exchanges.base import (
    BaseExchange,
    BalanceInfo,
    PositionInfo,
    OrderResult,
    ExchangeError,
    InsufficientBalance,
    SymbolNotFound
)
from app.utils.logger import logger


# ============================================================================
# 枚举和常量
# ============================================================================

class ExecutionMode(Enum):
    """交易执行模式。"""
    LIVE = "live"  # 真实交易
    PAPER = "paper"  # 模拟交易（纸面交易）


class OrderSide(Enum):
    """订单方向。"""
    BUY = "buy"
    SELL = "sell"


class PositionSide(Enum):
    """持仓方向。"""
    LONG = "long"
    SHORT = "short"


# ============================================================================
# 数据模型
# ============================================================================

@dataclass
class TradeRequest:
    """交易请求。"""
    symbol: str
    side: OrderSide  # buy/sell
    position_side: PositionSide  # long/short
    quantity: float  # 数量
    leverage: int  # 杠杆
    stop_loss: Optional[float] = None  # 止损价格
    take_profit: Optional[float] = None  # 止盈价格


@dataclass
class TradeResult:
    """交易执行结果。"""
    success: bool
    symbol: str
    action: str  # open_long, open_short, close_long, close_short
    order_id: Optional[int]
    price: Optional[float]
    quantity: float
    leverage: int
    error: Optional[str] = None
    execution_time: Optional[datetime] = None
    sl_order_id: Optional[int] = None  # 止损订单ID
    tp_order_id: Optional[int] = None  # 止盈订单ID


@dataclass
class PaperPosition:
    """模拟持仓。"""
    symbol: str
    side: PositionSide
    quantity: float
    entry_price: float
    leverage: int
    stop_loss: Optional[float] = None
    take_profit: Optional[float] = None
    open_time: datetime = None
    un_realized_profit: float = 0.0


# ============================================================================
# 基础执行器接口
# ============================================================================

class BaseExecutor(ABC):
    """交易执行器基础接口。"""

    @abstractmethod
    async def open_long(
        self,
        symbol: str,
        quantity: float,
        leverage: int,
        stop_loss: Optional[float] = None,
        take_profit: Optional[float] = None
    ) -> TradeResult:
        """开多仓。"""
        pass

    @abstractmethod
    async def open_short(
        self,
        symbol: str,
        quantity: float,
        leverage: int,
        stop_loss: Optional[float] = None,
        take_profit: Optional[float] = None
    ) -> TradeResult:
        """开空仓。"""
        pass

    @abstractmethod
    async def close_long(self, symbol: str, quantity: Optional[float] = None) -> TradeResult:
        """平多仓。"""
        pass

    @abstractmethod
    async def close_short(self, symbol: str, quantity: Optional[float] = None) -> TradeResult:
        """平空仓。"""
        pass

    @abstractmethod
    async def get_balance(self) -> BalanceInfo:
        """获取账户余额。"""
        pass

    @abstractmethod
    async def get_positions(self) -> List[PositionInfo]:
        """获取所有持仓。"""
        pass


# ============================================================================
# 真实交易执行器
# ============================================================================

class LiveExecutor(BaseExecutor):
    """真实交易执行器 - 通过交易所API执行交易。"""

    def __init__(self, exchange: BaseExchange, initial_balance: float = None):
        """初始化真实交易执行器。

        Args:
            exchange: 交易所实例
            initial_balance: 初始账户余额（用于计算盈亏）
        """
        self.exchange = exchange
        self.initial_balance = initial_balance if initial_balance is not None else 10000.0
        logger.info(f"真实交易执行器初始化完成 (exchange={type(exchange).__name__}, initial_balance={self.initial_balance})")

    def _calculate_initial_stop_loss(
        self,
        entry_price: float,
        position_side: str,
        leverage: float
    ) -> float:
        """计算初始止损价格（杠杆后-5%）。

        注意：5%是杠杆后的盈亏百分比，实际价格变动需要除以杠杆。
        例如：10倍杠杆的5%盈亏 = 实际价格变动0.5%。

        Args:
            entry_price: 开仓成交价
            position_side: 持仓方向 ("long" 或 "short")
            leverage: 杠杆倍数

        Returns:
            止损价格
        """
        STOP_LOSS_PNL_PCT = 0.05  # 杠杆后盈亏百分比（后续可配置）

        # 实际价格变动百分比 = 杠杆后盈亏 / 杠杆
        actual_price_change_pct = STOP_LOSS_PNL_PCT / leverage

        if position_side.lower() == "long":
            return entry_price * (1 - actual_price_change_pct)
        else:  # short
            return entry_price * (1 + actual_price_change_pct)

    def _calculate_take_profit(
        self,
        entry_price: float,
        position_side: str,
        leverage: float
    ) -> float:
        """计算止盈价格（杠杆后+5%）。

        注意：5%是杠杆后的盈亏百分比，实际价格变动需要除以杠杆。

        Args:
            entry_price: 开仓成交价
            position_side: 持仓方向 ("long" 或 "short")
            leverage: 杠杆倍数

        Returns:
            止盈价格
        """
        TAKE_PROFIT_PNL_PCT = 0.05  # 杠杆后盈亏百分比（后续可配置）

        # 实际价格变动百分比 = 杠杆后盈亏 / 杠杆
        actual_price_change_pct = TAKE_PROFIT_PNL_PCT / leverage

        if position_side.lower() == "long":
            return entry_price * (1 + actual_price_change_pct)
        else:  # short
            return entry_price * (1 - actual_price_change_pct)

    async def open_long(
        self,
        symbol: str,
        quantity: float,
        leverage: int,
        stop_loss: Optional[float] = None,
        take_profit: Optional[float] = None,
        db: Optional[AsyncSession] = None,
        trader_id: Optional[str] = None,
        user_id: Optional[str] = None
    ) -> TradeResult:
        """开多仓（真实交易）。"""
        try:
            logger.info(f"[真实交易] 开多仓: {symbol} {quantity} @{leverage}x")

            # 1. 开仓
            order_result = await self.exchange.open_long(symbol, quantity, leverage)

            if order_result.status != "filled":
                return TradeResult(
                    success=False,
                    symbol=symbol,
                    action="open_long",
                    order_id=None,
                    price=None,
                    quantity=quantity,
                    leverage=leverage,
                    error=order_result.error,
                    execution_time=datetime.now()
                )

            # 2. 设置初始止损（杠杆后-5%）和50%止盈单（杠杆后+5%）
            sl_order_id = None
            tp_order_id = None
            if order_result.price:
                try:
                    # 2.1 设置初始止损（覆盖全部仓位）
                    stop_loss_price = self._calculate_initial_stop_loss(
                        entry_price=order_result.price,
                        position_side="long",
                        leverage=leverage
                    )

                    sl_set = await self.exchange.set_stop_loss(
                        symbol=symbol,
                        price=stop_loss_price,
                        quantity=0  # 0表示自动适配整个持仓
                    )

                    if sl_set:
                        logger.info(
                            f"✅ 初始止损设置成功: {symbol} "
                            f"开仓@{order_result.price:.4f} → "
                            f"止损@{stop_loss_price:.4f} (-5%/{leverage}x杠杆)"
                        )
                    else:
                        logger.warning(
                            f"⚠️ 初始止损设置失败: {symbol} "
                            f"（将依赖定时止损系统兜底）"
                        )
                except Exception as e:
                    logger.warning(f"⚠️ 设置初始止损失败: {e}，开仓流程继续")

                try:
                    # 2.2 设置50%止盈单
                    take_profit_price = self._calculate_take_profit(
                        entry_price=order_result.price,
                        position_side="long",
                        leverage=leverage
                    )

                    tp_set = await self.exchange.set_take_profit(
                        symbol=symbol,
                        price=take_profit_price,
                        quantity=quantity * 0.5  # 50%仓位
                    )

                    if tp_set:
                        logger.info(
                            f"✅ 50%%止盈单设置成功: {symbol} "
                            f"开仓@{order_result.price:.4f} → "
                            f"止盈@{take_profit_price:.4f} (+5%/{leverage}x杠杆, "
                            f"平仓{quantity * 0.5:.4f}个)"
                        )
                    else:
                        logger.warning(
                            f"⚠️ 50%%止盈单设置失败: {symbol} "
                        )
                except Exception as e:
                    logger.warning(f"⚠️ 设置止盈失败: {e}，开仓流程继续")

            logger.info(f"[真实交易] 开多仓成功: {symbol} 价格=${order_result.price}")

            # 新增：创建Trade记录到数据库
            if db and trader_id and user_id:
                from app.models.database import Trade
                from uuid import uuid4

                try:
                    trade = Trade(
                        id=str(uuid4()),
                        trader_id=trader_id,
                        user_id=user_id,
                        symbol=symbol,
                        side="long",
                        entry_price=order_result.price,
                        entry_time=datetime.utcnow(),
                        quantity=quantity,
                        leverage=leverage,
                        stop_loss_price=stop_loss,
                        take_profit_price=take_profit,
                        commission=0.0  # TODO: 从交易所获取手续费
                    )

                    db.add(trade)
                    await db.commit()
                    await db.refresh(trade)

                    logger.info(f"Trade记录已创建: {trade.id} - {symbol} long @ {order_result.price}")
                except Exception as e:
                    logger.error(f"创建Trade记录失败: {e}")
                    # 不影响交易执行结果

            return TradeResult(
                success=True,
                symbol=symbol,
                action="open_long",
                order_id=order_result.order_id,
                price=order_result.price,
                quantity=quantity,
                leverage=leverage,
                execution_time=datetime.now(),
                sl_order_id=sl_order_id,
                tp_order_id=tp_order_id
            )

        except ExchangeError as e:
            logger.error(f"[真实交易] 开多仓失败: {symbol}, {e}")
            return TradeResult(
                success=False,
                symbol=symbol,
                action="open_long",
                order_id=None,
                price=None,
                quantity=quantity,
                leverage=leverage,
                error=str(e),
                execution_time=datetime.now()
            )

    async def open_short(
        self,
        symbol: str,
        quantity: float,
        leverage: int,
        stop_loss: Optional[float] = None,
        take_profit: Optional[float] = None,
        db: Optional[AsyncSession] = None,
        trader_id: Optional[str] = None,
        user_id: Optional[str] = None
    ) -> TradeResult:
        """开空仓（真实交易）。"""
        try:
            logger.info(f"[真实交易] 开空仓: {symbol} {quantity} @{leverage}x")

            # 1. 开仓
            order_result = await self.exchange.open_short(symbol, quantity, leverage)

            if order_result.status != "filled":
                return TradeResult(
                    success=False,
                    symbol=symbol,
                    action="open_short",
                    order_id=None,
                    price=None,
                    quantity=quantity,
                    leverage=leverage,
                    error=order_result.error,
                    execution_time=datetime.now()
                )

            # 2. 设置初始止损（杠杆后-5%）和50%止盈单（杠杆后+5%）
            sl_order_id = None
            tp_order_id = None
            if order_result.price:
                try:
                    # 2.1 设置初始止损（覆盖全部仓位）
                    stop_loss_price = self._calculate_initial_stop_loss(
                        entry_price=order_result.price,
                        position_side="short",
                        leverage=leverage
                    )

                    sl_set = await self.exchange.set_stop_loss(
                        symbol=symbol,
                        price=stop_loss_price,
                        quantity=0  # 0表示自动适配整个持仓
                    )

                    if sl_set:
                        logger.info(
                            f"✅ 初始止损设置成功: {symbol} "
                            f"开仓@{order_result.price:.4f} → "
                            f"止损@{stop_loss_price:.4f} (-5%/{leverage}x杠杆)"
                        )
                    else:
                        logger.warning(
                            f"⚠️ 初始止损设置失败: {symbol} "
                            f"（将依赖定时止损系统兜底）"
                        )
                except Exception as e:
                    logger.warning(f"⚠️ 设置初始止损失败: {e}，开仓流程继续")

                try:
                    # 2.2 设置50%止盈单
                    take_profit_price = self._calculate_take_profit(
                        entry_price=order_result.price,
                        position_side="short",
                        leverage=leverage
                    )

                    tp_set = await self.exchange.set_take_profit(
                        symbol=symbol,
                        price=take_profit_price,
                        quantity=quantity * 0.5  # 50%仓位
                    )

                    if tp_set:
                        logger.info(
                            f"✅ 50%%止盈单设置成功: {symbol} "
                            f"开仓@{order_result.price:.4f} → "
                            f"止盈@{take_profit_price:.4f} (+5%/{leverage}x杠杆, "
                            f"平仓{quantity * 0.5:.4f}个)"
                        )
                    else:
                        logger.warning(
                            f"⚠️ 50%%止盈单设置失败: {symbol} "
                        )
                except Exception as e:
                    logger.warning(f"⚠️ 设置止盈失败: {e}，开仓流程继续")

            logger.info(f"[真实交易] 开空仓成功: {symbol} 价格=${order_result.price}")

            # 新增：创建Trade记录到数据库
            if db and trader_id and user_id:
                from app.models.database import Trade
                from uuid import uuid4

                try:
                    trade = Trade(
                        id=str(uuid4()),
                        trader_id=trader_id,
                        user_id=user_id,
                        symbol=symbol,
                        side="short",
                        entry_price=order_result.price,
                        entry_time=datetime.utcnow(),
                        quantity=quantity,
                        leverage=leverage,
                        stop_loss_price=stop_loss,
                        take_profit_price=take_profit,
                        commission=0.0  # TODO: 从交易所获取手续费
                    )

                    db.add(trade)
                    await db.commit()
                    await db.refresh(trade)

                    logger.info(f"Trade记录已创建: {trade.id} - {symbol} short @ {order_result.price}")
                except Exception as e:
                    logger.error(f"创建Trade记录失败: {e}")
                    # 不影响交易执行结果

            return TradeResult(
                success=True,
                symbol=symbol,
                action="open_short",
                order_id=order_result.order_id,
                price=order_result.price,
                quantity=quantity,
                leverage=leverage,
                execution_time=datetime.now(),
                sl_order_id=sl_order_id,
                tp_order_id=tp_order_id
            )

        except ExchangeError as e:
            logger.error(f"[真实交易] 开空仓失败: {symbol}, {e}")
            return TradeResult(
                success=False,
                symbol=symbol,
                action="open_short",
                order_id=None,
                price=None,
                quantity=quantity,
                leverage=leverage,
                error=str(e),
                execution_time=datetime.now()
            )

    async def close_long(
        self,
        symbol: str,
        quantity: Optional[float] = None,
        db: Optional[AsyncSession] = None,
        trader_id: Optional[str] = None,
        user_id: Optional[str] = None
    ) -> TradeResult:
        """平多仓（真实交易）。"""
        try:
            logger.info(f"[真实交易] 平多仓: {symbol} {quantity or '全部'}")

            order_result = await self.exchange.close_long(symbol, quantity or 0)

            if order_result.status != "filled":
                return TradeResult(
                    success=False,
                    symbol=symbol,
                    action="close_long",
                    order_id=None,
                    price=None,
                    quantity=quantity or 0,
                    leverage=0,
                    error=order_result.error,
                    execution_time=datetime.now()
                )

            logger.info(f"[真实交易] 平多仓成功: {symbol}")

            # ==================== 新增：更新数据库Trade记录 ====================
            if db and trader_id and user_id:
                from app.models.database import Trade
                from sqlalchemy import select

                try:
                    # 查找对应的未平仓Trade记录
                    result = await db.execute(
                        select(Trade).where(
                            Trade.trader_id == trader_id,
                            Trade.symbol == symbol.replace("USDT", ""),  # 移除USDT后缀
                            Trade.side == "long",
                            Trade.exit_price.is_(None)  # 未平仓
                        ).order_by(Trade.entry_time.desc()).limit(1)
                    )
                    trade = result.scalars().first()

                    if trade:
                        # 计算盈亏
                        entry_price = trade.entry_price
                        exit_price = order_result.price
                        leverage = trade.leverage

                        # 多头盈亏计算
                        price_change_pct = ((exit_price - entry_price) / entry_price) * 100
                        pnl_pct = price_change_pct * leverage
                        pnl = (pnl_pct / 100) * (trade.quantity * entry_price)

                        # 更新Trade记录
                        trade.exit_price = exit_price
                        trade.exit_time = datetime.utcnow()
                        trade.exit_reason = "manual"  # 主动平仓
                        trade.pnl = pnl
                        trade.pnl_pct = pnl_pct

                        await db.commit()
                        await db.refresh(trade)

                        logger.info(
                            f"Trade记录已更新: {trade.id} - {symbol} long "
                            f"entry=${entry_price:.2f} exit=${exit_price:.2f} "
                            f"PnL=${pnl:.2f} ({pnl_pct:+.2f}%)"
                        )
                    else:
                        logger.warning(f"未找到对应的Trade记录: {symbol} long")

                except Exception as e:
                    logger.error(f"更新Trade记录失败: {e}")
                    # 不影响交易执行结果
            # ==================== 新增结束 ====================

            return TradeResult(
                success=True,
                symbol=symbol,
                action="close_long",
                order_id=order_result.order_id,
                price=order_result.price,
                quantity=order_result.quantity,
                leverage=0,
                execution_time=datetime.now()
            )

        except ExchangeError as e:
            logger.error(f"[真实交易] 平多仓失败: {symbol}, {e}")
            return TradeResult(
                success=False,
                symbol=symbol,
                action="close_long",
                order_id=None,
                price=None,
                quantity=quantity or 0,
                leverage=0,
                error=str(e),
                execution_time=datetime.now()
            )

    async def close_short(
        self,
        symbol: str,
        quantity: Optional[float] = None,
        db: Optional[AsyncSession] = None,
        trader_id: Optional[str] = None,
        user_id: Optional[str] = None
    ) -> TradeResult:
        """平空仓（真实交易）。"""
        try:
            logger.info(f"[真实交易] 平空仓: {symbol} {quantity or '全部'}")

            order_result = await self.exchange.close_short(symbol, quantity or 0)

            if order_result.status != "filled":
                return TradeResult(
                    success=False,
                    symbol=symbol,
                    action="close_short",
                    order_id=None,
                    price=None,
                    quantity=quantity or 0,
                    leverage=0,
                    error=order_result.error,
                    execution_time=datetime.now()
                )

            logger.info(f"[真实交易] 平空仓成功: {symbol}")

            # ==================== 新增：更新数据库Trade记录 ====================
            if db and trader_id and user_id:
                from app.models.database import Trade
                from sqlalchemy import select

                try:
                    # 查找对应的未平仓Trade记录
                    result = await db.execute(
                        select(Trade).where(
                            Trade.trader_id == trader_id,
                            Trade.symbol == symbol.replace("USDT", ""),  # 移除USDT后缀
                            Trade.side == "short",
                            Trade.exit_price.is_(None)  # 未平仓
                        ).order_by(Trade.entry_time.desc()).limit(1)
                    )
                    trade = result.scalars().first()

                    if trade:
                        # 计算盈亏
                        entry_price = trade.entry_price
                        exit_price = order_result.price
                        leverage = trade.leverage

                        # 空头盈亏计算（注意：与多头相反）
                        price_change_pct = ((entry_price - exit_price) / entry_price) * 100
                        pnl_pct = price_change_pct * leverage
                        pnl = (pnl_pct / 100) * (trade.quantity * entry_price)

                        # 更新Trade记录
                        trade.exit_price = exit_price
                        trade.exit_time = datetime.utcnow()
                        trade.exit_reason = "manual"  # 主动平仓
                        trade.pnl = pnl
                        trade.pnl_pct = pnl_pct

                        await db.commit()
                        await db.refresh(trade)

                        logger.info(
                            f"Trade记录已更新: {trade.id} - {symbol} short "
                            f"entry=${entry_price:.2f} exit=${exit_price:.2f} "
                            f"PnL=${pnl:.2f} ({pnl_pct:+.2f}%)"
                        )
                    else:
                        logger.warning(f"未找到对应的Trade记录: {symbol} short")

                except Exception as e:
                    logger.error(f"更新Trade记录失败: {e}")
                    # 不影响交易执行结果
            # ==================== 新增结束 ====================

            return TradeResult(
                success=True,
                symbol=symbol,
                action="close_short",
                order_id=order_result.order_id,
                price=order_result.price,
                quantity=order_result.quantity,
                leverage=0,
                execution_time=datetime.now()
            )

        except ExchangeError as e:
            logger.error(f"[真实交易] 平空仓失败: {symbol}, {e}")
            return TradeResult(
                success=False,
                symbol=symbol,
                action="close_short",
                order_id=None,
                price=None,
                quantity=quantity or 0,
                leverage=0,
                error=str(e),
                execution_time=datetime.now()
            )

    async def get_balance(self) -> BalanceInfo:
        """获取账户余额（真实）。"""
        return await self.exchange.get_balance()

    async def get_positions(self) -> List[PositionInfo]:
        """获取所有持仓（真实）。"""
        return await self.exchange.get_positions()

    async def get_account_status(self) -> dict:
        """获取完整账户状态（真实交易）。

        Returns:
            dict: 包含余额和持仓信息的字典
        """
        # 获取余额信息
        balance_info = await self.get_balance()

        # 获取持仓信息并转换为字典
        positions_list = []
        total_unrealized_pnl = 0.0
        total_margin_used = 0.0

        positions = await self.get_positions()

        for pos in positions:
            # 使用开仓时间（如果有的话）
            open_time = pos.open_time if hasattr(pos, 'open_time') else 0

            # 计算保证金：优先使用 API 返回值，否则手动计算
            if pos.margin_used is not None and pos.margin_used > 0:
                margin_used = pos.margin_used
            else:
                # 降级到手动计算
                margin_used = (pos.entry_price * pos.position_amt) / pos.leverage if pos.leverage > 0 else 0

            position_dict = {
                "symbol": pos.symbol,
                "side": pos.side,  # Already a string ("long" or "short")
                "entry_price": pos.entry_price,
                "mark_price": pos.mark_price,  # Changed to match trader.py expectation
                "current_price": pos.mark_price,  # Keep for compatibility
                "quantity": pos.position_amt,
                "leverage": pos.leverage,
                "margin_used": margin_used,
                "unrealized_pnl": pos.un_realized_profit,
                "unrealized_pnl_pct": (pos.un_realized_profit / margin_used * 100) if margin_used > 0 else 0,
                "liquidation_price": pos.liquidation_price,
                "take_profit_price": pos.take_profit_price,
                "stop_loss_price": pos.stop_loss_price,
                "open_time": open_time,
            }
            positions_list.append(position_dict)

            total_unrealized_pnl += pos.un_realized_profit
            total_margin_used += margin_used

        # 计算总收益率（使用初始余额作为基准）
        initial_balance = self.initial_balance
        total_return = balance_info.total_wallet_balance - initial_balance
        return_pct = (total_return / initial_balance * 100) if initial_balance > 0 else 0

        return {
            "total_balance": balance_info.total_wallet_balance,
            "available_balance": balance_info.withdrawable,
            "total_unrealized_profit": balance_info.total_unrealized_profit,
            "total_pnl": total_unrealized_pnl,
            "total_pnl_pct": return_pct,
            "margin_used_pct": (total_margin_used / balance_info.total_wallet_balance * 100) if balance_info.total_wallet_balance > 0 else 0,
            "positions": positions_list
        }


# ============================================================================
# 模拟交易执行器
# ============================================================================

class PaperExecutor(BaseExecutor):
    """模拟交易执行器 - 纸面交易（不执行真实订单）。"""

    def __init__(self, initial_balance: float = 10000.0):
        """初始化模拟交易执行器。

        Args:
            initial_balance: 初始账户余额
        """
        self.balance = initial_balance
        self.positions: Dict[str, PaperPosition] = {}  # symbol -> PaperPosition
        logger.info(f"模拟交易执行器初始化完成 (初始余额=${initial_balance})")

    async def open_long(
        self,
        symbol: str,
        quantity: float,
        leverage: int,
        stop_loss: Optional[float] = None,
        take_profit: Optional[float] = None,
        db: Optional[AsyncSession] = None,
        trader_id: Optional[str] = None,
        user_id: Optional[str] = None
    ) -> TradeResult:
        """开多仓（模拟，使用真实市场价格）。"""
        try:
            logger.info(f"[模拟交易] 开多仓: {symbol} {quantity} @{leverage}x")

            # 从真实市场获取当前价格
            from app.core.market_data import MarketDataService
            market_service = MarketDataService()

            try:
                market_data = await market_service.get_market_data(symbol)
                entry_price = market_data.price
                logger.info(f"[模拟交易] 获取真实市场价格: {symbol} = ${entry_price:.2f}")
            except Exception as e:
                logger.warning(f"获取市场价格失败，使用模拟价格: {e}")
                entry_price = 100.0

            # 创建模拟持仓
            position = PaperPosition(
                symbol=symbol,
                side=PositionSide.LONG,
                quantity=quantity,
                entry_price=entry_price,
                leverage=leverage,
                stop_loss=stop_loss,
                take_profit=take_profit,
                open_time=datetime.now()
            )

            self.positions[symbol] = position

            logger.info(f"[模拟交易] 开多仓成功: {symbol} 价格=${entry_price}")

            # 新增：创建Trade记录到数据库
            if db and trader_id and user_id:
                from app.models.database import Trade
                from uuid import uuid4

                try:
                    trade = Trade(
                        id=str(uuid4()),
                        trader_id=trader_id,
                        user_id=user_id,
                        symbol=symbol,
                        side="long",
                        entry_price=entry_price,
                        entry_time=datetime.utcnow(),
                        quantity=quantity,
                        leverage=leverage,
                        stop_loss_price=stop_loss,
                        take_profit_price=take_profit,
                        commission=0.0  # 模拟交易无手续费
                    )

                    db.add(trade)
                    await db.commit()
                    await db.refresh(trade)

                    logger.info(f"Trade记录已创建: {trade.id} - {symbol} long @ {entry_price}")
                except Exception as e:
                    logger.error(f"创建Trade记录失败: {e}")
                    # 不影响交易执行结果

            return TradeResult(
                success=True,
                symbol=symbol,
                action="open_long",
                order_id=int(datetime.now().timestamp()),  # 模拟订单ID
                price=entry_price,
                quantity=quantity,
                leverage=leverage,
                execution_time=datetime.now()
            )

        except Exception as e:
            logger.error(f"[模拟交易] 开多仓失败: {symbol}, {e}")
            return TradeResult(
                success=False,
                symbol=symbol,
                action="open_long",
                order_id=None,
                price=None,
                quantity=quantity,
                leverage=leverage,
                error=str(e),
                execution_time=datetime.now()
            )

    async def open_short(
        self,
        symbol: str,
        quantity: float,
        leverage: int,
        stop_loss: Optional[float] = None,
        take_profit: Optional[float] = None,
        db: Optional[AsyncSession] = None,
        trader_id: Optional[str] = None,
        user_id: Optional[str] = None
    ) -> TradeResult:
        """开空仓（模拟）。"""
        try:
            logger.info(f"[模拟交易] 开空仓: {symbol} {quantity} @{leverage}x")

            # 获取当前价格（模拟）
            entry_price = 100.0  # TODO: 从行情服务获取

            # 创建模拟持仓
            position = PaperPosition(
                symbol=symbol,
                side=PositionSide.SHORT,
                quantity=quantity,
                entry_price=entry_price,
                leverage=leverage,
                stop_loss=stop_loss,
                take_profit=take_profit,
                open_time=datetime.now()
            )

            self.positions[symbol] = position

            logger.info(f"[模拟交易] 开空仓成功: {symbol} 价格=${entry_price}")

            # 新增：创建Trade记录到数据库
            if db and trader_id and user_id:
                from app.models.database import Trade
                from uuid import uuid4

                try:
                    trade = Trade(
                        id=str(uuid4()),
                        trader_id=trader_id,
                        user_id=user_id,
                        symbol=symbol,
                        side="short",
                        entry_price=entry_price,
                        entry_time=datetime.utcnow(),
                        quantity=quantity,
                        leverage=leverage,
                        stop_loss_price=stop_loss,
                        take_profit_price=take_profit,
                        commission=0.0  # 模拟交易无手续费
                    )

                    db.add(trade)
                    await db.commit()
                    await db.refresh(trade)

                    logger.info(f"Trade记录已创建: {trade.id} - {symbol} short @ {entry_price}")
                except Exception as e:
                    logger.error(f"创建Trade记录失败: {e}")
                    # 不影响交易执行结果

            return TradeResult(
                success=True,
                symbol=symbol,
                action="open_short",
                order_id=int(datetime.now().timestamp()),
                price=entry_price,
                quantity=quantity,
                leverage=leverage,
                execution_time=datetime.now()
            )

        except Exception as e:
            logger.error(f"[模拟交易] 开空仓失败: {symbol}, {e}")
            return TradeResult(
                success=False,
                symbol=symbol,
                action="open_short",
                order_id=None,
                price=None,
                quantity=quantity,
                leverage=leverage,
                error=str(e),
                execution_time=datetime.now()
            )

    async def close_long(self, symbol: str, quantity: Optional[float] = None) -> TradeResult:
        """平多仓（模拟）。"""
        try:
            logger.info(f"[模拟交易] 平多仓: {symbol} {quantity or '全部'}")

            if symbol not in self.positions:
                return TradeResult(
                    success=False,
                    symbol=symbol,
                    action="close_long",
                    order_id=None,
                    price=None,
                    quantity=0,
                    leverage=0,
                    error="没有找到持仓",
                    execution_time=datetime.now()
                )

            position = self.positions[symbol]
            close_price = 110.0  # TODO: 从行情服务获取

            # 计算盈亏
            pnl = (close_price - position.entry_price) * position.quantity * position.leverage

            del self.positions[symbol]

            logger.info(f"[模拟交易] 平多仓成功: {symbol} 盈亏=${pnl:.2f}")

            return TradeResult(
                success=True,
                symbol=symbol,
                action="close_long",
                order_id=int(datetime.now().timestamp()),
                price=close_price,
                quantity=position.quantity,
                leverage=0,
                execution_time=datetime.now()
            )

        except Exception as e:
            logger.error(f"[模拟交易] 平多仓失败: {symbol}, {e}")
            return TradeResult(
                success=False,
                symbol=symbol,
                action="close_long",
                order_id=None,
                price=None,
                quantity=0,
                leverage=0,
                error=str(e),
                execution_time=datetime.now()
            )

    async def close_short(self, symbol: str, quantity: Optional[float] = None) -> TradeResult:
        """平空仓（模拟）。"""
        try:
            logger.info(f"[模拟交易] 平空仓: {symbol} {quantity or '全部'}")

            if symbol not in self.positions:
                return TradeResult(
                    success=False,
                    symbol=symbol,
                    action="close_short",
                    order_id=None,
                    price=None,
                    quantity=0,
                    leverage=0,
                    error="没有找到持仓",
                    execution_time=datetime.now()
                )

            position = self.positions[symbol]
            close_price = 90.0  # TODO: 从行情服务获取

            # 计算盈亏
            pnl = (position.entry_price - close_price) * position.quantity * position.leverage

            del self.positions[symbol]

            logger.info(f"[模拟交易] 平空仓成功: {symbol} 盈亏=${pnl:.2f}")

            return TradeResult(
                success=True,
                symbol=symbol,
                action="close_short",
                order_id=int(datetime.now().timestamp()),
                price=close_price,
                quantity=position.quantity,
                leverage=0,
                execution_time=datetime.now()
            )

        except Exception as e:
            logger.error(f"[模拟交易] 平空仓失败: {symbol}, {e}")
            return TradeResult(
                success=False,
                symbol=symbol,
                action="close_short",
                order_id=None,
                price=None,
                quantity=0,
                leverage=0,
                error=str(e),
                execution_time=datetime.now()
            )

    async def get_balance(self) -> BalanceInfo:
        """获取账户余额（模拟）。"""
        return BalanceInfo(
            total_wallet_balance=self.balance,
            available_balance=self.balance,
            total_unrealized_profit=0.0
        )

    async def get_positions(self) -> List[PositionInfo]:
        """获取所有持仓（模拟）。"""
        result = []
        for pos in self.positions.values():
            result.append(PositionInfo(
                symbol=pos.symbol,
                side=pos.side.value,
                position_amt=pos.quantity,
                entry_price=pos.entry_price,
                mark_price=pos.entry_price,  # 简化处理
                un_realized_profit=pos.un_realized_profit,
                leverage=pos.leverage,
                liquidation_price=0.0  # 简化处理
            ))
        return result

    async def get_account_status(self) -> dict:
        """获取完整账户状态（模拟）。

        Returns:
            dict: 包含余额和持仓信息的字典
        """
        # 获取余额信息
        balance_info = await self.get_balance()

        # 获取持仓信息并转换为字典
        positions_list = []
        total_unrealized_pnl = 0.0
        total_margin_used = 0.0

        for pos in self.positions.values():
            current_price = pos.entry_price  # 简化：使用入场价作为当前价

            position_dict = {
                "symbol": pos.symbol,
                "side": "long" if pos.side.value == "long" else "short",
                "entry_price": pos.entry_price,
                "current_price": current_price,
                "quantity": pos.quantity,
                "leverage": pos.leverage,
                "margin_used": (pos.entry_price * pos.quantity) / pos.leverage,
                "unrealized_pnl": pos.un_realized_profit,
                "unrealized_pnl_pct": (pos.un_realized_profit / (pos.entry_price * pos.quantity) * 100) if pos.quantity > 0 else 0,
                "liquidation_price": 0.0  # 简化处理
            }
            positions_list.append(position_dict)

            total_unrealized_pnl += pos.un_realized_profit
            total_margin_used += position_dict["margin_used"]

        # 计算总收益率
        initial_balance = self.initial_balance
        total_return = self.balance - initial_balance
        return_pct = (total_return / initial_balance * 100) if initial_balance > 0 else 0

        return {
            "total_balance": balance_info.total_wallet_balance,
            "available_balance": balance_info.withdrawable,
            "total_unrealized_profit": balance_info.total_unrealized_profit,
            "total_pnl": total_unrealized_pnl,
            "total_pnl_pct": return_pct,
            "margin_used_pct": (total_margin_used / self.balance * 100) if self.balance > 0 else 0,
            "positions": positions_list
        }


# ============================================================================
# 执行引擎工厂
# ============================================================================

def create_executor(
    mode: ExecutionMode,
    exchange: Optional[BaseExchange] = None,
    initial_balance: float = 10000.0
) -> BaseExecutor:
    """创建交易执行器。

    Args:
        mode: 执行模式（LIVE/PAPER）
        exchange: 交易所实例（LIVE模式必需）
        initial_balance: 初始余额（用于计算盈亏）

    Returns:
        交易执行器实例

    Raises:
        ValueError: 参数错误
    """
    if mode == ExecutionMode.LIVE:
        if not exchange:
            raise ValueError("真实交易模式必须提供exchange实例")
        return LiveExecutor(exchange, initial_balance=initial_balance)

    elif mode == ExecutionMode.PAPER:
        return PaperExecutor(initial_balance)

    else:
        raise ValueError(f"不支持的执行模式: {mode}")
