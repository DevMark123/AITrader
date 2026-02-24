"""交易员后台任务管理器。

负责管理交易员的后台交易循环，包括启动、停止、监控交易任务。
"""

import asyncio
import json
from datetime import datetime
from typing import Dict, Optional
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.trader import Trader, TraderConfig
from app.models.database import Decision, Trader as TraderModel
from app.utils.logger import logger


class TraderWorkerManager:
    """交易员工作器管理器。

    管理所有交易员的后台任务，负责启动、停止和监控交易循环。
    使用单例模式确保全局只有一个管理器实例。
    """

    _instance: Optional['TraderWorkerManager'] = None
    _lock = asyncio.Lock()

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return

        # 存储活跃的交易器实例
        self._traders: Dict[str, Trader] = {}

        # 存储活跃的后台任务
        self._tasks: Dict[str, asyncio.Task] = {}

        # 数据库会话（需要在运行时注入）
        self._db_factory = None

        self._initialized = True
        logger.info("TraderWorkerManager 初始化")

    @classmethod
    async def get_instance(cls) -> 'TraderWorkerManager':
        """获取管理器单例实例。"""
        if cls._instance is None:
            async with cls._lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance

    def set_db_factory(self, db_factory):
        """设置数据库工厂函数。"""
        self._db_factory = db_factory

    async def start_trader(
        self,
        trader_model: TraderModel,
        ai_api_key: str,
        exchange_config: dict,
        db: "AsyncSession" = None  # 新增：数据库会话
    ):
        """启动交易员的后台交易循环。

        Args:
            trader_model: 数据库中的交易员模型
            ai_api_key: AI API密钥（已废弃，保留兼容性）
            exchange_config: 交易所配置
            db: 数据库会话（用于获取AI API配置）
        """
        trader_id = trader_model.id

        # 检查是否已在运行
        if trader_id in self._traders:
            logger.warning(f"交易器已在运行: {trader_id}")
            return

        try:
            # 1. 创建Trader实例
            # 对于Hyperliquid等DEX，直接使用live模式以获取真实持仓数据
            # testnet字段仅用于表示是否连接测试网络
            execution_mode = "live"  # 真实交易模式，连接真实交易所获取数据

            # 监控币种列表
            watch_symbols = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "HYPEUSDT"]

            # 候选币种列表（可以添加更多信号源）
            candidate_coins = [
                {"symbol": "BTCUSDT", "sources": ["ai500"]},
                {"symbol": "ETHUSDT", "sources": ["ai500"]},
                {"symbol": "SOLUSDT", "sources": ["ai500", "oi_top"]},
                {"symbol": "BNBUSDT", "sources": ["ai500"]},
                {"symbol": "HYPEUSDT", "sources": ["ai500"]},
            ]

            config = TraderConfig(
                trader_id=trader_model.id,
                name=trader_model.name,
                account_equity=trader_model.initial_balance,
                btc_eth_leverage=settings.MAX_LEVERAGE_BTC_ETH,  # 从配置读取
                altcoin_leverage=settings.MAX_LEVERAGE_ALTCOIN,  # 从配置读取
                max_positions=settings.MAX_POSITIONS,  # 从配置读取
                cycle_interval_seconds=trader_model.scan_interval_minutes * 60,
                ai_provider=trader_model.ai_model.provider,
                ai_api_key=ai_api_key,  # 保留以兼容，但不再使用
                custom_strategy=trader_model.custom_prompt,
                execution_mode=execution_mode,
                exchange_name=trader_model.exchange.type,
                exchange_config=exchange_config,
                watch_symbols=watch_symbols,  # 新增：监控币种列表
                candidate_coins=candidate_coins  # 新增：候选币种列表
            )

            trader = Trader(config, db=db, user_id=trader_model.user_id)
            await trader.initialize()

            # 启动交易器（设置is_running标志）
            await trader.start()

            self._traders[trader_id] = trader

            # 2. 启动交易循环（后台任务）
            task = asyncio.create_task(
                self._trading_loop(trader_id, trader_model.user_id),
                name=f"trading_loop_{trader_id}"
            )

            self._tasks[trader_id] = task

            logger.info(f"交易员后台任务启动成功: {trader_id} - {trader_model.name}")

        except Exception as e:
            logger.error(f"启动交易员失败: {trader_id}, {e}")
            # 清理已创建的资源
            if trader_id in self._traders:
                del self._traders[trader_id]
            raise

    async def _trading_loop(self, trader_id: str, user_id: str):
        """交易循环。

        持续运行，每隔N分钟执行一次交易周期。

        Args:
            trader_id: 交易员ID
            user_id: 用户ID
        """
        trader = self._traders.get(trader_id)
        if not trader:
            logger.error(f"交易器实例不存在: {trader_id}")
            return

        logger.info(f"交易循环开始: {trader_id}")

        try:
            while trader.status.is_running:
                try:
                    # 执行交易周期
                    logger.info(f"执行交易周期: {trader_id} #{trader.status.cycle_count + 1}")

                    result = await trader.run_cycle()

                    # 保存决策到数据库
                    await self._save_decision(
                        trader_id=trader_id,
                        user_id=user_id,
                        cycle_number=trader.status.cycle_count,
                        result=result
                    )

                    logger.info(
                        f"交易周期完成: {trader_id} #{trader.status.cycle_count}, "
                        f"决策数: {result.get('decisions_made', 0)}, "
                        f"执行数: {result.get('executed_count', 0)}"
                    )

                    # 等待下一个周期
                    await asyncio.sleep(trader.config.cycle_interval_seconds)

                except asyncio.CancelledError:
                    logger.info(f"交易循环被取消: {trader_id}")
                    break
                except Exception as e:
                    logger.error(f"交易周期异常: {trader_id}, {e}")
                    trader.status.total_errors += 1
                    trader.status.last_error = str(e)

                    # 错误后等待1分钟再重试
                    await asyncio.sleep(60)

        except asyncio.CancelledError:
            logger.info(f"交易循环被取消: {trader_id}")
        except Exception as e:
            logger.error(f"交易循环异常退出: {trader_id}, {e}")
        finally:
            logger.info(f"交易循环结束: {trader_id}")

    async def _save_decision(
        self,
        trader_id: str,
        user_id: str,
        cycle_number: int,
        result: dict
    ):
        """保存决策到数据库。

        Args:
            trader_id: 交易员ID
            user_id: 用户ID
            cycle_number: 周期编号（忽略，将从数据库自动计算）
            result: 交易周期结果
        """
        if not self._db_factory:
            logger.warning("数据库工厂未设置，无法保存决策")
            return

        try:
            # 创建新的数据库session
            db_gen = self._db_factory()
            db = await db_gen.__anext__()

            try:
                # 从数据库查询该交易员的最大周期号
                from sqlalchemy import func, select
                from app.models.database import Decision as DecisionModel

                max_cycle_result = await db.execute(
                    select(func.max(DecisionModel.cycle_number))
                    .where(DecisionModel.trader_id == trader_id)
                )
                max_cycle = max_cycle_result.scalar() or 0

                # 自动递增周期号
                new_cycle_number = max_cycle + 1

                # 判断决策状态
                if result.get("skipped"):
                    status = "skipped"
                elif result.get("success"):
                    status = "executed"
                else:
                    status = "failed"

                # 创建决策记录
                decision = DecisionModel(
                    id=str(uuid4()),
                    trader_id=trader_id,
                    user_id=user_id,
                    cycle_number=new_cycle_number,
                    timestamp=datetime.now(),
                    decisions=json.dumps(result.get("decisions", []), ensure_ascii=False),
                    raw_response=result.get("raw_response", ""),
                    executed_count=result.get("executed_count", 0),
                    status=status,
                    error_message=result.get("error")
                )

                db.add(decision)
                await db.commit()

                logger.info(
                    f"决策已保存: trader_id={trader_id}, cycle={new_cycle_number}, "
                    f"status={decision.status}"
                )
            finally:
                await db.close()

        except Exception as e:
            logger.error(f"保存决策失败: {e}")

    async def stop_trader(self, trader_id: str):
        """停止交易员的后台交易循环。

        Args:
            trader_id: 交易员ID
        """
        # 停止交易器
        if trader_id in self._traders:
            trader = self._traders[trader_id]
            await trader.stop()

            # 清理资源
            await trader.cleanup()

            # 移除交易器实例
            del self._traders[trader_id]

        # 取消后台任务
        if trader_id in self._tasks:
            task = self._tasks[trader_id]
            task.cancel()

            try:
                await task
            except asyncio.CancelledError:
                pass

            del self._tasks[trader_id]

        logger.info(f"交易员后台任务已停止: {trader_id}")

    def is_running(self, trader_id: str) -> bool:
        """检查交易员是否正在运行。

        Args:
            trader_id: 交易员ID

        Returns:
            是否正在运行
        """
        return trader_id in self._traders

    def get_trader_status(self, trader_id: str) -> Optional[dict]:
        """获取交易器状态。

        Args:
            trader_id: 交易员ID

        Returns:
            交易器状态信息
        """
        trader = self._traders.get(trader_id)
        if trader:
            return trader.get_status()
        return None

    async def stop_all(self):
        """停止所有交易员。"""
        logger.info("停止所有交易员...")

        # 复制一份key列表，避免在迭代时修改字典
        trader_ids = list(self._traders.keys())

        for trader_id in trader_ids:
            await self.stop_trader(trader_id)

        logger.info("所有交易员已停止")


# 全局单例实例
_worker_manager: Optional[TraderWorkerManager] = None


def get_worker_manager() -> TraderWorkerManager:
    """获取交易员工作器管理器单例。

    Returns:
        TraderWorkerManager实例
    """
    global _worker_manager
    if _worker_manager is None:
        _worker_manager = TraderWorkerManager()
    return _worker_manager
