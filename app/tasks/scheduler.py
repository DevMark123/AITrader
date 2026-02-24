"""任务调度器 - 使用APScheduler管理定时任务。"""

from typing import Dict, Optional, Callable
from datetime import datetime
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from apscheduler.events import EVENT_JOB_EXECUTED, EVENT_JOB_ERROR
import asyncio

from app.utils.logger import logger


class TaskScheduler:
    """任务调度器 - 管理定时任务。"""

    def __init__(self):
        """初始化任务调度器。"""
        self.scheduler = AsyncIOScheduler()
        self._running = False
        self._setup_listeners()

        logger.info("任务调度器初始化")

    def _setup_listeners(self):
        """设置事件监听器。"""
        # 监听任务执行事件
        self.scheduler.add_listener(
            self._on_job_executed,
            EVENT_JOB_EXECUTED
        )

        # 监听任务错误事件
        self.scheduler.add_listener(
            self._on_job_error,
            EVENT_JOB_ERROR
        )

    def _on_job_executed(self, event):
        """任务执行完成回调。"""
        job_id = event.job_id
        logger.debug(f"任务执行完成: {job_id}")

    def _on_job_error(self, event):
        """任务执行错误回调。"""
        job_id = event.job_id
        exception = event.exception
        logger.error(f"任务执行失败: {job_id}, 异常: {exception}")

    def start(self):
        """启动调度器。"""
        if self._running:
            logger.warning("调度器已在运行")
            return

        self.scheduler.start()
        self._running = True

        logger.info("任务调度器启动")

    def shutdown(self):
        """关闭调度器。"""
        if not self._running:
            logger.warning("调度器未在运行")
            return

        self.scheduler.shutdown(wait=False)
        self._running = False

        logger.info("任务调度器关闭")

    def add_trader_task(
        self,
        trader_id: str,
        interval_seconds: int = 180,
        job_id: Optional[str] = None
    ) -> str:
        """为交易器添加定时任务。

        Args:
            trader_id: 交易器ID
            interval_seconds: 执行间隔(秒)
            job_id: 任务ID，不指定则自动生成

        Returns:
            任务ID
        """
        if job_id is None:
            job_id = f"trader_{trader_id}"

        # 定义任务函数（延迟导入避免循环依赖）
        async def trader_cycle_task():
            try:
                logger.debug(f"执行交易器任务: {trader_id}")
                from app.core.trader_manager import get_trader_manager
                manager = get_trader_manager()
                result = await manager.execute_cycle(trader_id)
                logger.info(f"交易器任务完成: {trader_id}, 决策数: {result.get('decisions_made', 0)}")
            except Exception as e:
                logger.error(f"交易器任务失败: {trader_id}, {e}")

        # 添加定时任务
        self.scheduler.add_job(
            trader_cycle_task,
            trigger=IntervalTrigger(seconds=interval_seconds),
            id=job_id,
            name=f"Trader Cycle: {trader_id}",
            replace_existing=True
        )

        logger.info(f"添加交易器任务: {job_id}, 间隔: {interval_seconds}秒")

        return job_id

    def add_position_monitor_task(
        self,
        trader_id: str,
        trader_instance,
        interval_seconds: int = 60,  # 默认1分钟
        job_id: Optional[str] = None
    ) -> str:
        """为交易器添加持仓监控任务。

        Args:
            trader_id: 交易器ID
            trader_instance: Trader实例
            interval_seconds: 执行间隔(秒)，默认60秒(1分钟)
            job_id: 任务ID，不指定则自动生成

        Returns:
            任务ID
        """
        if job_id is None:
            job_id = f"position_monitor_{trader_id}"

        # 定义持仓监控任务
        async def position_monitor_task():
            """持仓监控任务。"""
            try:
                from app.database import get_db

                # 使用正确的上下文管理器获取数据库会话
                async with get_db().__anext__() as db:
                    try:
                        # 调用Trader的持仓监控方法
                        await trader_instance._monitor_positions_and_orders(db)
                        logger.debug(f"持仓监控任务完成: {trader_id}")
                    except Exception as e:
                        logger.error(f"持仓监控任务失败: {trader_id}, {e}")
                    # 不需要break，上下文管理器会自动关闭连接

            except Exception as e:
                logger.error(f"持仓监控任务异常: {trader_id}, {e}")

        # 添加定时任务
        self.scheduler.add_job(
            position_monitor_task,
            trigger=IntervalTrigger(seconds=interval_seconds),
            id=job_id,
            name=f"Position Monitor: {trader_id}",
            replace_existing=True
        )

        logger.info(f"添加持仓监控任务: {job_id}, 间隔: {interval_seconds}秒")

        return job_id

    def remove_job(self, job_id: str) -> bool:
        """移除任务。

        Args:
            job_id: 任务ID

        Returns:
            是否成功移除
        """
        try:
            self.scheduler.remove_job(job_id)
            logger.info(f"移除任务: {job_id}")
            return True
        except Exception as e:
            logger.warning(f"移除任务失败: {job_id}, {e}")
            return False

    def pause_job(self, job_id: str) -> bool:
        """暂停任务。

        Args:
            job_id: 任务ID

        Returns:
            是否成功暂停
        """
        try:
            self.scheduler.pause_job(job_id)
            logger.info(f"暂停任务: {job_id}")
            return True
        except Exception as e:
            logger.warning(f"暂停任务失败: {job_id}, {e}")
            return False

    def resume_job(self, job_id: str) -> bool:
        """恢复任务。

        Args:
            job_id: 任务ID

        Returns:
            是否成功恢复
        """
        try:
            self.scheduler.resume_job(job_id)
            logger.info(f"恢复任务: {job_id}")
            return True
        except Exception as e:
            logger.warning(f"恢复任务失败: {job_id}, {e}")
            return False

    def get_job_info(self, job_id: str) -> Optional[Dict]:
        """获取任务信息。

        Args:
            job_id: 任务ID

        Returns:
            任务信息，不存在返回None
        """
        job = self.scheduler.get_job(job_id)
        if job:
            return {
                "id": job.id,
                "name": job.name,
                "next_run_time": job.next_run_time,
                "trigger": str(job.trigger)
            }
        return None

    def get_all_jobs(self) -> Dict[str, Dict]:
        """获取所有任务信息。

        Returns:
            任务信息字典
        """
        jobs = {}
        for job in self.scheduler.get_jobs():
            jobs[job.id] = {
                "id": job.id,
                "name": job.name,
                "next_run_time": job.next_run_time,
                "trigger": str(job.trigger)
            }
        return jobs

    def add_health_check_task(self, interval_seconds: int = 300) -> str:
        """添加系统健康检查任务。

        定期检查连接池状态和数据库连接，防止资源耗尽。

        Args:
            interval_seconds: 执行间隔(秒)，默认300秒(5分钟)

        Returns:
            任务ID
        """
        job_id = "health_check"

        async def health_check_task():
            """执行健康检查。"""
            try:
                from app.exchanges.connection_pool import get_connection_pool

                # 检查交易所连接池状态
                pool = get_connection_pool()
                stats = pool.get_stats()

                logger.info(
                    f"🔍 系统健康检查: "
                    f"交易所连接池连接数={stats['total_connections']}, "
                    f"数据库连接池状态=正常"
                )

                # 警告连接数过多
                if stats['total_connections'] > 30:
                    logger.warning(
                        f"⚠️ 交易所连接池连接数过多: {stats['total_connections']}，"
                        f"可能存在连接泄漏，建议检查"
                    )

                # 记录连接详情（仅在有连接时）
                if stats['total_connections'] > 0:
                    idle_count = sum(1 for c in stats['connections'] if c['idle_time'] > 600)
                    if idle_count > 0:
                        logger.info(f"空闲连接超过10分钟的连接数: {idle_count}/{stats['total_connections']}")

            except Exception as e:
                logger.error(f"健康检查失败: {e}")

        # 添加定时任务
        self.scheduler.add_job(
            health_check_task,
            trigger=IntervalTrigger(seconds=interval_seconds),
            id=job_id,
            name="System Health Check",
            replace_existing=True
        )

        logger.info(f"添加健康检查任务: {job_id}, 间隔: {interval_seconds}秒")

        return job_id

    def add_performance_snapshot_task(
        self,
        trader_id: str,
        executor,  # 传递executor实例
        interval_seconds: int = 600  # 默认10分钟
    ) -> str:
        """添加性能快照定时任务。

        Args:
            trader_id: 交易器ID
            executor: 执行器实例(LiveExecutor或PaperExecutor)
            interval_seconds: 执行间隔(秒)，默认600秒(10分钟)

        Returns:
            任务ID
        """
        job_id = f"performance_snapshot_{trader_id}"

        async def snapshot_task():
            """执行性能快照任务。"""
            try:
                from app.database import get_db
                from app.tasks.performance_snapshot import record_performance_snapshot

                async for db in get_db():
                    try:
                        await record_performance_snapshot(trader_id, executor, db)
                    except Exception as e:
                        logger.error(f"性能快照任务失败 {trader_id}: {e}")
                    finally:
                        break

            except Exception as e:
                logger.error(f"性能快照任务异常 {trader_id}: {e}")

        # 添加定时任务，并立即执行一次
        # 使用DateTrigger立即执行一次，然后添加循环任务
        from apscheduler.triggers.date import DateTrigger
        from datetime import datetime

        # 立即执行一次（使用DateTrigger，触发时间为当前时间）
        immediate_job_id = f"{job_id}_immediate"
        self.scheduler.add_job(
            snapshot_task,
            trigger=DateTrigger(run_date=datetime.now()),
            id=immediate_job_id,
            name=f"Performance Snapshot (Immediate) - {trader_id}",
            misfire_grace_time=60  # 允许60秒的延迟执行
        )

        logger.info(f"📸 已安排立即执行性能快照: {trader_id}")

        # 添加循环任务（interval_seconds后开始）
        self.scheduler.add_job(
            snapshot_task,
            trigger=IntervalTrigger(seconds=interval_seconds),
            id=job_id,
            name=f"Performance Snapshot - {trader_id}",
            replace_existing=True
        )

        logger.info(f"添加性能快照循环任务: {job_id}, 间隔: {interval_seconds}秒")

        return job_id

    def add_hyperliquid_trade_sync_task(
        self,
        user_id: str,
        trader_id: str,
        private_key: str,
        interval_minutes: int = 10,
        testnet: bool = False
    ) -> str:
        """注册 Hyperliquid 交易数据同步定时任务。

        Args:
            user_id: 用户ID
            trader_id: 交易器ID
            private_key: Hyperliquid 私钥
            interval_minutes: 同步间隔（分钟），默认10分钟
            testnet: 是否使用测试网

        Returns:
            任务ID
        """
        job_id = f"hl_trade_sync_{trader_id}"

        async def sync_task():
            """执行交易同步任务。"""
            try:
                from app.tasks.trade_sync_task import sync_hyperliquid_trades_task

                result = await sync_hyperliquid_trades_task(
                    user_id=user_id,
                    trader_id=trader_id,
                    private_key=private_key,
                    testnet=testnet
                )

                logger.info(
                    f"Hyperliquid 交易同步完成: trader_id={trader_id}, "
                    f"新增={result['new']}, 更新={result['updated']}, "
                    f"跳过={result['skipped']} 条未平仓"
                )
            except Exception as e:
                logger.error(f"Hyperliquid 交易同步失败: trader_id={trader_id}, {e}")

        # 添加定时任务
        self.scheduler.add_job(
            sync_task,
            trigger=IntervalTrigger(minutes=interval_minutes),
            id=job_id,
            name=f"Hyperliquid Trade Sync - {trader_id}",
            replace_existing=True,
            max_instances=1  # 防止重复执行
        )

        logger.info(f"添加 Hyperliquid 交易同步任务: {job_id}, 间隔: {interval_minutes}分钟")

        return job_id

    def get_running_status(self) -> Dict:
        """获取调度器运行状态。

        Returns:
            状态信息
        """
        jobs = self.get_all_jobs()

        return {
            "running": self._running,
            "job_count": len(jobs),
            "jobs": jobs
        }


# ============================================================================
# 全局单例
# ============================================================================

_task_scheduler: Optional[TaskScheduler] = None


def get_task_scheduler() -> TaskScheduler:
    """获取任务调度器单例。

    Returns:
        任务调度器实例
    """
    global _task_scheduler
    if _task_scheduler is None:
        _task_scheduler = TaskScheduler()
    return _task_scheduler


# ============================================================================
# 便捷函数
# ============================================================================

async def start_trader_with_schedule(
    trader_id: str,
    interval_seconds: int = 180
) -> str:
    """启动交易器并添加到调度器。

    Args:
        trader_id: 交易器ID
        interval_seconds: 执行间隔(秒)

    Returns:
        任务ID
    """
    # 延迟导入避免循环依赖
    from app.core.trader_manager import get_trader_manager

    # 启动交易器
    manager = get_trader_manager()
    await manager.start_trader(trader_id)

    # 添加定时任务
    scheduler = get_task_scheduler()
    job_id = scheduler.add_trader_task(trader_id, interval_seconds)

    # 启动性能快照任务(每10分钟记录一次)
    trader = manager.get_trader(trader_id)
    if trader and trader.executor:
        scheduler.add_performance_snapshot_task(
            trader_id=trader_id,
            executor=trader.executor,
            interval_seconds=600  # 10分钟
        )
        logger.info(f"已启动性能快照任务: {trader_id}")

    return job_id


async def stop_trader_with_schedule(trader_id: str):
    """停止交易器并移除调度任务。

    Args:
        trader_id: 交易器ID
    """
    # 延迟导入避免循环依赖
    from app.core.trader_manager import get_trader_manager

    # 停止交易器
    manager = get_trader_manager()
    await manager.stop_trader(trader_id)

    # 移除定时任务
    scheduler = get_task_scheduler()
    job_id = f"trader_{trader_id}"
    scheduler.remove_job(job_id)

    # 移除性能快照任务
    snapshot_job_id = f"performance_snapshot_{trader_id}"
    scheduler.remove_job(snapshot_job_id)
    logger.info(f"已移除性能快照任务: {trader_id}")
