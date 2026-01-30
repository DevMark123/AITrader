"""交易所连接池管理器。

实现 SDK 实例的复用，避免频繁创建和销毁连接。
"""

import asyncio
from typing import Dict, Optional
from app.exchanges.base import BaseExchange
from app.utils.logger import logger


class ExchangeConnectionPool:
    """交易所连接池。

    管理 SDK 实例的生命周期，支持连接复用和自动清理。
    """

    def __init__(self):
        # 连接池: {trader_id: {"exchange": exchange_instance, "last_used": timestamp}}
        self._pool: Dict[str, Dict] = {}

        # 清理配置
        self._idle_timeout = 1800.0  # 空闲超时时间（秒）- 30分钟（原1小时太长）
        self._cleanup_interval = 60.0  # 清理检查间隔（秒）- 1分钟（原5分钟太长）
        self._max_connections = 50  # 最大连接数限制（新增）
        self._cleanup_task: Optional[asyncio.Task] = None

        # 并发控制：防止多个协程同时创建同一个连接
        self._creation_locks: Dict[str, asyncio.Lock] = {}  # 每个trader_id一个锁
        self._global_lock = asyncio.Lock()  # 全局锁，用于管理creation_locks

        # 启动后台清理任务
        self._start_cleanup_task()

    def _start_cleanup_task(self):
        """启动后台清理任务。"""
        if self._cleanup_task is None or self._cleanup_task.done():
            self._cleanup_task = asyncio.create_task(self._cleanup_loop())
            logger.debug("连接池清理任务已启动")

    async def _cleanup_loop(self):
        """后台清理循环。"""
        while True:
            try:
                await asyncio.sleep(self._cleanup_interval)
                await self._cleanup_idle_connections()
            except asyncio.CancelledError:
                logger.debug("连接池清理任务已取消")
                break
            except Exception as e:
                logger.error(f"连接池清理任务出错: {e}")

    async def _cleanup_idle_connections(self):
        """清理空闲连接。"""
        import time
        current_time = time.time()
        idle_traders = []

        for trader_id, conn_info in self._pool.items():
            idle_time = current_time - conn_info["last_used"]
            if idle_time > self._idle_timeout:
                idle_traders.append(trader_id)

        if idle_traders:
            logger.info(f"清理 {len(idle_traders)} 个空闲连接: {idle_traders}")
            for trader_id in idle_traders:
                await self.remove(trader_id)

    async def get_or_create(
        self,
        trader_id: str,
        exchange_type: str,
        config: dict
    ) -> BaseExchange:
        """获取或创建交易所实例。

        Args:
            trader_id: 交易员ID
            exchange_type: 交易所类型
            config: 交易所配置

        Returns:
            交易所实例

        Raises:
            RuntimeError: 连接池已满时抛出异常
        """
        import time

        # 检查是否已存在（快速路径，无锁）
        if trader_id in self._pool:
            conn_info = self._pool[trader_id]
            conn_info["last_used"] = time.time()
            logger.debug(f"✅ 复用现有连接: {trader_id}")
            return conn_info["exchange"]

        # 获取或创建该trader_id的专用锁
        async with self._global_lock:
            if trader_id not in self._creation_locks:
                self._creation_locks[trader_id] = asyncio.Lock()
            lock = self._creation_locks[trader_id]

        # 使用专用锁，确保同一trader_id只有一个协程在创建连接
        async with lock:
            # 再次检查，可能在等待锁的过程中已被其他协程创建
            if trader_id in self._pool:
                conn_info = self._pool[trader_id]
                conn_info["last_used"] = time.time()
                logger.debug(f"✅ 复用现有连接（等待后）: {trader_id}")
                return conn_info["exchange"]

            # 检查连接池是否已满
            if len(self._pool) >= self._max_connections:
                logger.warning(
                    f"连接池已满 ({len(self._pool)}/{self._max_connections})，"
                    f"尝试清理空闲连接"
                )
                await self._cleanup_idle_connections()

                # 如果清理后仍然满了，拒绝创建新连接
                if len(self._pool) >= self._max_connections:
                    error_msg = (
                        f"连接池已满，无法创建新连接: {trader_id} "
                        f"(当前连接数: {len(self._pool)}/{self._max_connections})"
                    )
                    logger.error(error_msg)
                    raise RuntimeError(error_msg)

            # 创建新连接
            logger.info(f"🔄 创建新连接: {trader_id} (exchange_type={exchange_type})")

            from app.exchanges.factory import ExchangeFactory
            exchange = ExchangeFactory.create(exchange_type, config)

            # 先连接
            await exchange.connect()

            # 存入连接池
            self._pool[trader_id] = {
                "exchange": exchange,
                "last_used": time.time(),
                "exchange_type": exchange_type
            }

            logger.info(
                f"✅ 连接已创建并加入池: {trader_id} "
                f"(池连接数: {len(self._pool)}/{self._max_connections})"
            )
            return exchange

    async def remove(self, trader_id: str):
        """移除并关闭连接。

        Args:
            trader_id: 交易员ID
        """
        if trader_id in self._pool:
            conn_info = self._pool[trader_id]
            exchange = conn_info["exchange"]

            try:
                await exchange.disconnect()
                logger.debug(f"连接已关闭: {trader_id}")
            except Exception as e:
                logger.warning(f"关闭连接时出错 ({trader_id}): {e}")

            del self._pool[trader_id]

    async def refresh(self, trader_id: str):
        """刷新连接（重新连接）。

        Args:
            trader_id: 交易员ID
        """
        if trader_id in self._pool:
            conn_info = self._pool[trader_id]
            exchange = conn_info["exchange"]

            # 断开旧连接
            try:
                await exchange.disconnect()
            except Exception as e:
                logger.warning(f"断开旧连接时出错 ({trader_id}): {e}")

            # 重新连接
            await exchange.connect()
            import time
            conn_info["last_used"] = time.time()

            logger.info(f"连接已刷新: {trader_id}")

    def update_last_used(self, trader_id: str):
        """更新最后使用时间。

        Args:
            trader_id: 交易员ID
        """
        import time
        if trader_id in self._pool:
            self._pool[trader_id]["last_used"] = time.time()

    def get_stats(self) -> dict:
        """获取连接池统计信息。

        Returns:
            统计信息字典
        """
        import time
        current_time = time.time()

        stats = {
            "total_connections": len(self._pool),
            "connections": []
        }

        for trader_id, conn_info in self._pool.items():
            idle_time = current_time - conn_info["last_used"]
            stats["connections"].append({
                "trader_id": trader_id,
                "exchange_type": conn_info["exchange_type"],
                "idle_time": round(idle_time, 1)
            })

        return stats

    async def close_all(self):
        """关闭所有连接。"""
        logger.info(f"关闭所有连接（共 {len(self._pool)} 个）")

        # 取消清理任务
        if self._cleanup_task and not self._cleanup_task.done():
            self._cleanup_task.cancel()
            try:
                await self._cleanup_task
            except asyncio.CancelledError:
                pass

        # 关闭所有连接
        for trader_id in list(self._pool.keys()):
            await self.remove(trader_id)


# 全局连接池实例
_global_pool: Optional[ExchangeConnectionPool] = None


def get_connection_pool() -> ExchangeConnectionPool:
    """获取全局连接池实例。"""
    global _global_pool
    if _global_pool is None:
        _global_pool = ExchangeConnectionPool()
    return _global_pool
