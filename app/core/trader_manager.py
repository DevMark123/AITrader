"""交易器管理器 - 管理多个交易器实例。"""

from typing import Dict, List, Optional
from datetime import datetime
import asyncio

from app.core.trader import Trader, TraderConfig
from app.tasks.scheduler import get_task_scheduler
from app.utils.logger import logger
from app.config import settings


class TraderManager:
    """交易器管理器 - 负责创建、启动、停止和管理交易器实例。"""

    def __init__(self):
        """初始化交易器管理器。"""
        self.traders: Dict[str, Trader] = {}
        self._initialized = False

        logger.info("交易器管理器初始化")

    async def initialize(self):
        """初始化管理器。"""
        if self._initialized:
            logger.warning("交易器管理器已初始化")
            return

        self._initialized = True
        logger.info("交易器管理器初始化完成")

    async def create_trader(
        self,
        trader_id: str,
        name: str,
        account_equity: float = 10000.0,
        btc_eth_leverage: int = 20,
        altcoin_leverage: int = 10,
        max_positions: Optional[int] = None,
        cycle_interval_seconds: int = 180,
        ai_provider: Optional[str] = None,
        ai_api_key: Optional[str] = None,
        custom_strategy: Optional[str] = None
    ) -> Trader:
        """创建交易器实例。

        Args:
            trader_id: 交易器ID
            name: 交易器名称
            account_equity: 账户净值
            btc_eth_leverage: BTC/ETH杠杆上限
            altcoin_leverage: 山寨币杠杆上限
            max_positions: 最大持仓数
            cycle_interval_seconds: 交易周期间隔(秒)
            ai_provider: AI提供商（默认从settings读取）
            ai_api_key: AI API密钥
            custom_strategy: 自定义策略

        Returns:
            创建的交易器实例

        Raises:
            ValueError: 如果交易器ID已存在
        """
        if trader_id in self.traders:
            raise ValueError(f"交易器ID已存在: {trader_id}")

        # 如果未指定ai_provider，使用默认配置（现在从数据库读取）
        if ai_provider is None:
            ai_provider = "deepseek"  # 默认使用 deepseek

        # 创建配置
        config = TraderConfig(
            trader_id=trader_id,
            name=name,
            account_equity=account_equity,
            btc_eth_leverage=btc_eth_leverage,
            altcoin_leverage=altcoin_leverage,
            max_positions=max_positions,
            cycle_interval_seconds=cycle_interval_seconds,
            ai_provider=ai_provider,
            ai_api_key=ai_api_key,
            custom_strategy=custom_strategy
        )

        # 创建交易器
        trader = Trader(config)
        await trader.initialize()

        # 注册
        self.traders[trader_id] = trader

        logger.info(f"创建交易器: {trader_id} - {name}")

        return trader

    async def start_trader(
        self,
        trader_id: str,
        enable_stop_loss_monitor: bool = True,
        enable_position_monitor: bool = True
    ) -> bool:
        """启动交易器。

        Args:
            trader_id: 交易器ID
            enable_stop_loss_monitor: 是否启用止损监控（默认True）
            enable_position_monitor: 是否启用持仓监控（默认True）

        Returns:
            是否成功启动

        Raises:
            ValueError: 如果交易器不存在
        """
        if trader_id not in self.traders:
            raise ValueError(f"交易器不存在: {trader_id}")

        trader = self.traders[trader_id]
        await trader.start()

        scheduler = get_task_scheduler()

        # 确保调度器正在运行
        if not scheduler._running:
            logger.warning("任务调度器未运行，正在启动...")
            scheduler.start()
            logger.info("✅ 任务调度器已启动")

        # 启动止损监控任务（根据配置决定是否启用）
        # 只有当 ENABLE_DYNAMIC_STOP_LOSS=true 且 enable_stop_loss_monitor=true 时才启动
        if enable_stop_loss_monitor and settings.ENABLE_DYNAMIC_STOP_LOSS:
            sl_job_id = f"stoploss_monitor_{trader_id}"
            scheduler.add_stop_loss_monitor_task(
                trader_id=trader_id,
                exchange=trader.executor.exchange,
                interval_seconds=180  # 3分钟（调试用）
            )
            logger.info(f"✅ 启动止损监控: {trader_id} (job_id={sl_job_id})")

            # 验证任务已注册
            sl_job = scheduler.scheduler.get_job(sl_job_id)
            if sl_job:
                logger.info(f"✅ 止损监控任务已注册: next_run_time={sl_job.next_run_time}")
            else:
                logger.error(f"❌ 止损监控任务注册失败: {sl_job_id}")
        else:
            if not settings.ENABLE_DYNAMIC_STOP_LOSS:
                logger.info(f"⏸️ 动态止损已禁用（ENABLE_DYNAMIC_STOP_LOSS=false），AI将提供止损/止盈价格")

        # 启动性能快照任务
        ps_job_id = f"performance_snapshot_{trader_id}"
        scheduler.add_performance_snapshot_task(
            trader_id=trader_id,
            executor=trader.executor,
            interval_seconds=600  # 10分钟
        )
        logger.info(f"✅ 启动性能快照: {trader_id} (job_id={ps_job_id})")

        # 验证任务已注册
        ps_job = scheduler.scheduler.get_job(ps_job_id)
        if ps_job:
            logger.info(f"✅ 性能快照任务已注册: next_run_time={ps_job.next_run_time}")
        else:
            logger.error(f"❌ 性能快照任务注册失败: {ps_job_id}")

        # 启动持仓监控任务（使用配置的间隔）
        if enable_position_monitor and settings.ENABLE_POSITION_MONITOR:
            pos_job_id = f"position_monitor_{trader_id}"
            scheduler.add_position_monitor_task(
                trader_id=trader_id,
                trader_instance=trader,
                interval_seconds=settings.POSITION_MONITOR_INTERVAL_SECONDS
            )
            logger.info(
                f"✅ 启动持仓监控: {trader_id} "
                f"(job_id={pos_job_id}, 间隔={settings.POSITION_MONITOR_INTERVAL_SECONDS}秒)"
            )

            # 验证任务已注册
            pos_job = scheduler.scheduler.get_job(pos_job_id)
            if pos_job:
                logger.info(
                    f"✅ 持仓监控任务已注册: "
                    f"next_run_time={pos_job.next_run_time}"
                )
            else:
                logger.error(f"❌ 持仓监控任务注册失败: {pos_job_id}")

        # 启动 Hyperliquid 交易同步任务（如果使用 Hyperliquid 交易所）
        # 注意：自动同步任务已禁用，改为手动触发
        # 原因：交易记录已在执行引擎中实时记录，无需定时同步
        # 如需同步历史数据，请使用 /api/trades/sync/full-history API 端点
        if trader.config.exchange_name.lower() == "hyperliquid":
            try:
                # 直接使用 trader.config.exchange_config 中的私钥
                private_key = trader.config.exchange_config.get("private_key") if trader.config.exchange_config else None
                if not private_key:
                    logger.warning(f"⚠️ Trader {trader_id} 的 Hyperliquid 配置缺少私钥")
                else:
                    # 自动同步任务已禁用
                    # sync_job_id = scheduler.add_hyperliquid_trade_sync_task(
                    #     user_id=trader.user_id,
                    #     trader_id=trader_id,
                    #     private_key=private_key,
                    #     interval_minutes=10,
                    #     testnet=trader.config.exchange_config.get("testnet", False) if trader.config.exchange_config else False
                    # )
                    # logger.info(f"✅ 启动 Hyperliquid 交易同步: {trader_id} (job_id={sync_job_id})")
                    logger.info(f"ℹ️ Trader {trader_id} 交易同步改为手动触发模式")
                    logger.info(f"ℹ️ 使用 POST /api/trades/sync/full-history 手动同步历史数据")

                    # 验证任务已注册
                    # sync_job = scheduler.scheduler.get_job(sync_job_id)
                    if sync_job:
                        logger.info(f"✅ 交易同步任务已注册: next_run_time={sync_job.next_run_time}")
                    else:
                        logger.error(f"❌ 交易同步任务注册失败: {sync_job_id}")
            except Exception as e:
                logger.error(f"❌ 启动 Hyperliquid 交易同步任务失败: {trader_id}, {e}")

        logger.info(f"✅ 启动交易器: {trader_id}")

        return True

    async def stop_trader(self, trader_id: str) -> bool:
        """停止交易器。

        Args:
            trader_id: 交易器ID

        Returns:
            是否成功停止

        Raises:
            ValueError: 如果交易器不存在
        """
        if trader_id not in self.traders:
            raise ValueError(f"交易器不存在: {trader_id}")

        trader = self.traders[trader_id]
        await trader.stop()

        # 停止所有监控任务
        scheduler = get_task_scheduler()

        # 移除止损监控任务
        sl_monitor_job_id = f"stoploss_monitor_{trader_id}"
        scheduler.remove_job(sl_monitor_job_id)

        # 移除持仓监控任务
        pos_monitor_job_id = f"position_monitor_{trader_id}"
        scheduler.remove_job(pos_monitor_job_id)

        # 移除性能快照任务
        ps_job_id = f"performance_snapshot_{trader_id}"
        scheduler.remove_job(ps_job_id)
        logger.info(f"✅ 移除性能快照任务: {trader_id}")

        # 移除 Hyperliquid 交易同步任务（如果存在）
        sync_job_id = f"hl_trade_sync_{trader_id}"
        if scheduler.remove_job(sync_job_id):
            logger.info(f"✅ 移除 Hyperliquid 交易同步任务: {trader_id}")

        logger.info(f"停止所有监控任务: {trader_id}")
        logger.info(f"停止交易器: {trader_id}")

        return True

    async def execute_cycle(self, trader_id: str) -> Dict:
        """执行交易器的一个周期。

        Args:
            trader_id: 交易器ID

        Returns:
            周期执行结果

        Raises:
            ValueError: 如果交易器不存在
        """
        if trader_id not in self.traders:
            raise ValueError(f"交易器不存在: {trader_id}")

        trader = self.traders[trader_id]

        # 执行周期
        result = await trader.run_cycle()

        return result

    def get_trader(self, trader_id: str) -> Optional[Trader]:
        """获取交易器实例。

        Args:
            trader_id: 交易器ID

        Returns:
            交易器实例，不存在返回None
        """
        return self.traders.get(trader_id)

    def get_trader_status(self, trader_id: str) -> Optional[Dict]:
        """获取交易器状态。

        Args:
            trader_id: 交易器ID

        Returns:
            状态信息，不存在返回None
        """
        trader = self.get_trader(trader_id)
        if trader:
            return trader.get_status()
        return None

    def get_all_traders(self) -> List[str]:
        """获取所有交易器ID列表。

        Returns:
            交易器ID列表
        """
        return list(self.traders.keys())

    def get_all_statuses(self) -> Dict[str, Dict]:
        """获取所有交易器状态。

        Returns:
            状态字典 {trader_id: status}
        """
        statuses = {}
        for trader_id, trader in self.traders.items():
            statuses[trader_id] = trader.get_status()
        return statuses

    async def delete_trader(self, trader_id: str) -> bool:
        """删除交易器。

        Args:
            trader_id: 交易器ID

        Returns:
            是否成功删除

        Raises:
            ValueError: 如果交易器不存在或正在运行
        """
        if trader_id not in self.traders:
            raise ValueError(f"交易器不存在: {trader_id}")

        trader = self.traders[trader_id]

        # 检查是否在运行
        if trader.status.is_running:
            raise ValueError(f"交易器正在运行，无法删除: {trader_id}")

        # 清理资源
        await trader.cleanup()

        # 删除
        del self.traders[trader_id]

        logger.info(f"删除交易器: {trader_id}")

        return True

    async def cleanup(self):
        """清理所有交易器资源。"""
        logger.info("清理交易器管理器")

        # 停止所有交易器
        for trader_id, trader in self.traders.items():
            try:
                if trader.status.is_running:
                    await trader.stop()
                await trader.cleanup()
            except Exception as e:
                logger.error(f"清理交易器失败: {trader_id}, {e}")

        # 清空列表
        self.traders.clear()

        self._initialized = False

        logger.info("交易器管理器清理完成")


# ============================================================================
# 全局单例
# ============================================================================

_trader_manager: Optional[TraderManager] = None


def get_trader_manager() -> TraderManager:
    """获取交易器管理器单例。

    Returns:
        交易器管理器实例
    """
    global _trader_manager
    if _trader_manager is None:
        _trader_manager = TraderManager()
    return _trader_manager
