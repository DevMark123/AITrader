"""追踪止损管理器 - 独立的动态追踪止损系统。

该系统与交易决策逻辑完全解耦，专注于盈利后的追踪止损功能。
当持仓盈利达到配置的启动阈值后，系统会启动追踪止损，
动态调整止损价格以锁定利润。

核心特性：
- 启动阈值：盈利达到配置百分比后才启动追踪
- 追踪距离：止损价格距离当前价格的百分比
- 单向保护：多仓止损只能上移，空仓止损只能下移
- 容错机制：交易所级、持仓级错误不影响系统运行
- 多用户支持：从数据库读取所有启用的交易所配置
"""

import asyncio
from datetime import datetime
from typing import Optional, Dict, List

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import async_session_maker
from app.exchanges.base import BaseExchange, PositionInfo
from app.exchanges.factory import ExchangeFactory
from app.models.database import Exchange as ExchangeModel
from app.utils.logger import logger


# ============================================================================
# 全局单例
# ============================================================================

_trailing_stop_manager: Optional["TrailingStopLossManager"] = None


def get_trailing_stop_manager() -> "TrailingStopLossManager":
    """获取追踪止损管理器单例。

    Returns:
        TrailingStopLossManager: 管理器实例
    """
    global _trailing_stop_manager
    if _trailing_stop_manager is None:
        _trailing_stop_manager = TrailingStopLossManager()
    return _trailing_stop_manager


# ============================================================================
# 核心管理器
# ============================================================================


class TrailingStopLossManager:
    """追踪止损管理器。

    管理所有持仓的追踪止损功能，包括：
    - 定时监控持仓盈亏
    - 计算追踪止损价格
    - 调用交易所API设置止损
    - 记录执行统计
    """

    def __init__(self):
        """初始化追踪止损管理器。"""
        self.scheduler = AsyncIOScheduler()
        self.is_running = False
        self.last_update_time: dict[str, datetime] = {}  # 交易器ID -> 最后更新时间
        self._stats = {
            "total_updated": 0,
            "total_skipped": 0,
            "total_failed": 0,
        }
        # 注册的交易器-交易所映射: trader_id -> (exchange_instance, exchange_id, user_id)
        self._trader_exchanges: Dict[str, tuple[BaseExchange, str, str]] = {}

        logger.debug("追踪止损管理器初始化")

    # ========================================================================
    # 核心算法：追踪止损计算
    # ========================================================================

    async def calculate_trailing_stop_loss(
        self,
        entry_price: float,
        current_price: float,
        current_stop_loss: Optional[float],
        leverage: int,
        position_side: str,
    ) -> Optional[float]:
        """计算追踪止损价格。

        Args:
            entry_price: 入场价格
            current_price: 当前标记价格
            current_stop_loss: 当前止损价格（可选）
            leverage: 杠杆倍数
            position_side: 持仓方向 ("long" or "short")

        Returns:
            新止损价格 | None（不满足更新条件）
        """
        try:
            # 1. 计算当前杠杆盈亏
            if position_side == "long":
                price_change_pct = (current_price - entry_price) / entry_price
            else:  # short
                price_change_pct = (entry_price - current_price) / entry_price

            current_pnl_pct = price_change_pct * leverage

            # 2. 启动条件检查
            if current_pnl_pct < settings.TRAILING_STOP_START_PNL:
                logger.debug(
                    f"追踪止损未启动: {position_side} | "
                    f"当前盈亏 {current_pnl_pct:.2%} | "
                    f"启动阈值 {settings.TRAILING_STOP_START_PNL:.2%}"
                )
                return None  # 未达启动阈值，不追踪

            # 3. 计算追踪止损价格
            trailing_distance = settings.TRAILING_STOP_DISTANCE_PCT / leverage

            if position_side == "long":
                new_stop_loss = current_price * (1 - trailing_distance)
                # 单向保护：只能上移
                if current_stop_loss and new_stop_loss <= current_stop_loss:
                    logger.debug(
                        f"多仓止损不能下移: 当前 {current_stop_loss:.5f}, "
                        f"计算值 {new_stop_loss:.5f}"
                    )
                    return None
            else:  # short
                new_stop_loss = current_price * (1 + trailing_distance)
                # 单向保护：只能下移
                if current_stop_loss and new_stop_loss >= current_stop_loss:
                    logger.debug(
                        f"空仓止损不能上移: 当前 {current_stop_loss:.5f}, "
                        f"计算值 {new_stop_loss:.5f}"
                    )
                    return None

            # 4. 最小更新幅度检查
            if current_stop_loss:
                change_pct = abs(new_stop_loss - current_stop_loss) / current_stop_loss
                if change_pct < settings.TRAILING_STOP_MIN_UPDATE_PCT:
                    logger.debug(
                        f"更新幅度过小，跳过: 变动 {change_pct:.4%} | "
                        f"最小要求 {settings.TRAILING_STOP_MIN_UPDATE_PCT:.4%}"
                    )
                    return None

            logger.debug(
                f"追踪止损计算: {position_side} | "
                f"入场 {entry_price:.5f} | 当前 {current_price:.5f} | "
                f"当前盈亏 {current_pnl_pct:.2%} | "
                f"当前止损 {current_stop_loss or 'None'} | "
                f"新止损 {new_stop_loss:.5f}"
            )

            return new_stop_loss

        except Exception as e:
            logger.error(f"计算追踪止损失败: {e}", exc_info=True)
            return None

    # ========================================================================
    # 任务调度
    # ========================================================================

    async def start(self):
        """启动追踪止损监控任务。"""
        if self.is_running:
            logger.warning("追踪止损管理器已在运行")
            return

        interval = settings.TRAILING_STOP_CHECK_INTERVAL

        self.scheduler.add_job(
            self._monitor_all_positions,
            "interval",
            seconds=interval,
            id="trailing_stop_monitor",
            replace_existing=True,
        )

        self.scheduler.start()
        self.is_running = True

        logger.info(f"✅ 追踪止损监控已启动，间隔 {interval} 秒")

    async def stop(self):
        """停止追踪止损监控任务。"""
        if not self.is_running:
            logger.warning("追踪止损管理器未在运行")
            return

        self.scheduler.shutdown(wait=False)
        self.is_running = False

        logger.info("追踪止损监控已停止")

    # ========================================================================
    # 交易器注册管理
    # ========================================================================

    async def register_trader_exchange(
        self,
        trader_id: str,
        exchange: BaseExchange,
        exchange_id: str,
        user_id: str
    ):
        """注册交易器及其绑定的交易所。

        Args:
            trader_id: 交易器ID
            exchange: 交易所实例
            exchange_id: 交易所ID
            user_id: 用户ID
        """
        self._trader_exchanges[trader_id] = (exchange, exchange_id, user_id)
        logger.info(
            f"✅ 注册交易器交易所: {trader_id} -> {exchange_id} (用户: {user_id})"
        )

    async def unregister_trader_exchange(self, trader_id: str):
        """注销交易器的交易所绑定。

        Args:
            trader_id: 交易器ID
        """
        if trader_id in self._trader_exchanges:
            exchange_id, user_id = self._trader_exchanges[trader_id][1], self._trader_exchanges[trader_id][2]
            del self._trader_exchanges[trader_id]
            logger.info(
                f"✅ 注销交易器交易所: {trader_id} -> {exchange_id} (用户: {user_id})"
            )

    # ========================================================================
    # 数据库集成
    # ========================================================================

    async def get_trader_exchange_from_db(
        self,
        trader_id: str,
        user_id: str
    ) -> Optional[tuple[BaseExchange, str, str]]:
        """从数据库获取交易器绑定的 Hyperliquid 交易所配置。

        Args:
            trader_id: 交易器ID
            user_id: 用户ID

        Returns:
            (exchange_instance, exchange_id, user_id) or None
        """
        try:
            async with async_session_maker() as db:
                from sqlalchemy import and_

                # 查询交易器配置
                result = await db.execute(
                    select(ExchangeModel)
                    .where(
                        and_(
                            ExchangeModel.type == "hyperliquid",
                            ExchangeModel.enabled == True,
                            ExchangeModel.user_id == user_id,
                            ExchangeModel.secret_key.isnot(None),
                            ExchangeModel.secret_key != ""
                        )
                    )
                )
                exchange_model = result.scalar_one_or_none()

                if not exchange_model:
                    logger.warning(
                        f"⚠️ 用户 {user_id} 没有配置启用的 Hyperliquid 交易所"
                    )
                    return None

                # 创建交易所配置
                config = {
                    "private_key": exchange_model.secret_key,
                    "testnet": exchange_model.testnet or False
                }

                # 创建交易所实例
                exchange = ExchangeFactory.create("hyperliquid", config)

                logger.info(
                    f"✅ 为交易器 {trader_id} 加载交易所 {exchange_model.id}"
                )

                return (exchange, exchange_model.id, user_id)

        except Exception as e:
            logger.error(
                f"❌ 为交易器 {trader_id} 获取交易所配置失败: {e}",
                exc_info=True
            )
            return None

    # ========================================================================
    # 监控逻辑
    # ========================================================================

    async def _monitor_all_positions(self):
        """监控所有持仓的追踪止损（定时任务入口）。"""
        try:
            # 超时保护：整个任务不超过5分钟
            async with asyncio.timeout(300):
                logger.info("🔍 开始追踪止损监控周期")

                # 重置统计
                self._stats = {"total_updated": 0, "total_skipped": 0, "total_failed": 0}

                # 检查是否有注册的交易器
                if not self._trader_exchanges:
                    logger.info("ℹ️ 没有注册的交易器需要监控（请先启动一个使用 Hyperliquid 的交易器）")
                    return

                logger.info(f"🔍 监控 {len(self._trader_exchanges)} 个交易器的持仓")

                # 遍历每个已注册的交易器
                for trader_id, (exchange, exchange_id, user_id) in self._trader_exchanges.items():
                    try:
                        logger.info(
                            f"🔍 正在处理交易器 {trader_id} (交易所: {exchange_id}, 用户: {user_id})..."
                        )
                        await self._update_exchange_positions(exchange, trader_id)
                    except Exception as e:
                        logger.error(
                            f"❌ 交易器 {trader_id} 止损更新失败: {e}",
                            exc_info=True
                        )
                        # 继续处理下一个交易器，不中断整个任务

                # 记录统计信息
                logger.info(
                    f"追踪止损更新完成: 更新 {self._stats['total_updated']}, "
                    f"跳过 {self._stats['total_skipped']}, "
                    f"失败 {self._stats['total_failed']}"
                )

        except asyncio.TimeoutError:
            logger.error("追踪止损监控任务超时（5分钟）")
        except Exception as e:
            logger.error(f"追踪止损监控任务异常: {e}", exc_info=True)

    async def _update_exchange_positions(
        self,
        exchange: BaseExchange,
        trader_id: str
    ):
        """更新单个交易所的所有持仓追踪止损。

        Args:
            exchange: 交易所实例
            trader_id: 交易器ID
        """
        try:
            logger.info(f"🔍 [{trader_id}] 正在获取 {exchange.__class__.__name__} 的持仓...")
            # 获取持仓
            positions = await exchange.get_positions()

            if not positions:
                logger.info(f"ℹ️ [{trader_id}] 交易所 {exchange.__class__.__name__} 没有持仓")
                return

            logger.info(
                f"✅ [{trader_id}] 交易所 {exchange.__class__.__name__} 有 {len(positions)} 个持仓"
            )

            # 遍历每个持仓
            for position in positions:
                if position.position_amt == 0:
                    continue

                try:
                    # API调用超时保护
                    async with asyncio.timeout(10):
                        await self._update_position_stop_loss(exchange, position, trader_id)

                except asyncio.TimeoutError:
                    logger.warning(
                        f"⚠️ [{trader_id}] 持仓 {position.symbol} 止损更新超时，跳过"
                    )
                    self._stats["total_failed"] += 1
                except Exception as e:
                    logger.warning(
                        f"⚠️ [{trader_id}] 持仓 {position.symbol} 止损更新失败: {e}"
                    )
                    self._stats["total_failed"] += 1

        except Exception as e:
            logger.error(
                f"❌ [{trader_id}] 获取交易所 {exchange.__class__.__name__} 持仓失败: {e}",
                exc_info=True
            )

    async def _update_position_stop_loss(
        self,
        exchange: BaseExchange,
        position: PositionInfo,
        trader_id: str
    ):
        """更新单个持仓的追踪止损。

        Args:
            exchange: 交易所实例
            position: 持仓信息
            trader_id: 交易器ID
        """
        try:
            # 计算新的追踪止损
            new_stop_loss = await self.calculate_trailing_stop_loss(
                entry_price=position.entry_price,
                current_price=position.mark_price,
                current_stop_loss=position.stop_loss_price,
                leverage=position.leverage,
                position_side=position.side,
            )

            if new_stop_loss is None:
                # 不满足更新条件（未启动、变动过小、逆向移动）
                self._stats["total_skipped"] += 1
                return

            # 调用交易所API设置止损
            # 注意：这里使用交易所的 set_stop_loss 方法
            # Hyperliquid 的实现需要传入 symbol, position_side, quantity, stop_price
            is_long = position.position_amt > 0
            position_side = "LONG" if is_long else "SHORT"
            quantity = abs(position.position_amt)

            success = await exchange.set_stop_loss(
                symbol=position.symbol,
                position_side=position_side,
                quantity=quantity,
                stop_price=new_stop_loss,
            )

            if success:
                self._stats["total_updated"] += 1
                self.last_update_time[position.symbol] = datetime.now()

                logger.info(
                    f"✅ 追踪止损已更新: {position.symbol} | "
                    f"方向 {position.side} | "
                    f"新止损 {new_stop_loss:.5f}"
                )
            else:
                self._stats["total_failed"] += 1
                logger.warning(f"设置止损失败: {position.symbol}")

        except Exception as e:
            logger.error(
                f"更新持仓 {position.symbol} 追踪止损异常: {e}",
                exc_info=True
            )
            self._stats["total_failed"] += 1

    # ========================================================================
    # 手动触发
    # ========================================================================

    async def manual_trigger(self) -> dict:
        """手动触发一次追踪止损更新。

        Returns:
            执行结果统计
        """
        logger.info("手动触发追踪止损更新")

        await self._monitor_all_positions()

        return {
            "success": True,
            "stats": self._stats.copy(),
            "last_update_time": self.last_update_time.copy(),
        }

    # ========================================================================
    # 状态查询
    # ========================================================================

    def get_status(self) -> dict:
        """获取追踪止损系统状态。

        Returns:
            状态信息字典
        """
        return {
            "is_running": self.is_running,
            "last_update_time": self.last_update_time.copy(),
            "stats": self._stats.copy(),
            "config": {
                "start_pnl": settings.TRAILING_STOP_START_PNL,
                "distance": settings.TRAILING_STOP_DISTANCE_PCT,
                "min_update": settings.TRAILING_STOP_MIN_UPDATE_PCT,
                "check_interval": settings.TRAILING_STOP_CHECK_INTERVAL,
            },
        }
