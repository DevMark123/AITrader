"""通用缓存工具类。

支持 TTL、线程安全、按 trader_id 隔离的内存缓存。
"""

import time
from dataclasses import dataclass
from typing import TypeVar, Generic, Optional, Dict, Callable, Awaitable
from threading import Lock

from app.utils.logger import logger


T = TypeVar('T')


@dataclass
class CacheEntry:
    """缓存条目。

    Attributes:
        data: 缓存数据
        timestamp: 缓存时间戳
    """
    data: T
    timestamp: float


class APICache(Generic[T]):
    """API 层缓存管理器。

    特性:
    - 按 trader_id 隔离缓存
    - TTL 自动过期
    - 线程安全（支持多线程读写）
    - 支持手动刷新
    - 支持缓存统计
    """

    def __init__(self, ttl_seconds: int = 30, name: str = "APICache"):
        """初始化缓存管理器。

        Args:
            ttl_seconds: 缓存生存时间（秒），默认 30 秒
            name: 缓存名称（用于日志）
        """
        self.ttl_seconds = ttl_seconds
        self.name = name

        # 缓存存储: {trader_id: CacheEntry}
        self._cache: Dict[str, CacheEntry] = {}

        # 线程锁（保护缓存读写）
        self._lock = Lock()

        # 统计信息
        self._stats = {
            "hits": 0,
            "misses": 0,
            "refreshes": 0,
            "evictions": 0
        }

        logger.info(f"缓存管理器初始化: {name}, TTL={ttl_seconds}秒")

    def _is_expired(self, entry: CacheEntry) -> bool:
        """检查缓存是否过期。

        Args:
            entry: 缓存条目

        Returns:
            bool: 是否过期
        """
        age = time.time() - entry.timestamp
        return age > self.ttl_seconds

    def get(self, trader_id: str) -> Optional[T]:
        """获取缓存数据。

        Args:
            trader_id: 交易员 ID

        Returns:
            T | None: 缓存数据，不存在或过期返回 None
        """
        with self._lock:
            if trader_id not in self._cache:
                self._stats["misses"] += 1
                logger.debug(f"缓存未命中: {trader_id}")
                return None

            entry = self._cache[trader_id]

            if self._is_expired(entry):
                # 清理过期缓存
                del self._cache[trader_id]
                self._stats["evictions"] += 1
                self._stats["misses"] += 1
                logger.debug(f"缓存过期: {trader_id}")
                return None

            self._stats["hits"] += 1
            age = time.time() - entry.timestamp
            logger.debug(f"缓存命中: {trader_id} (age={age:.1f}秒)")
            return entry.data

    def set(self, trader_id: str, data: T) -> None:
        """设置缓存数据。

        Args:
            trader_id: 交易员 ID
            data: 缓存数据
        """
        with self._lock:
            self._cache[trader_id] = CacheEntry(
                data=data,
                timestamp=time.time()
            )
            logger.debug(f"缓存更新: {trader_id}, 数据类型={type(data).__name__}")

    def invalidate(self, trader_id: str) -> bool:
        """手动清除缓存。

        Args:
            trader_id: 交易员 ID

        Returns:
            bool: 是否成功清除
        """
        with self._lock:
            if trader_id in self._cache:
                del self._cache[trader_id]
                logger.info(f"缓存已清除: {trader_id}")
                return True
            return False

    def invalidate_all(self) -> int:
        """清除所有缓存。

        Returns:
            int: 清除的缓存数量
        """
        with self._lock:
            count = len(self._cache)
            self._cache.clear()
            logger.info(f"已清除所有缓存: {count} 条")
            return count

    def get_stats(self) -> dict:
        """获取缓存统计信息。

        Returns:
            dict: 统计信息
        """
        with self._lock:
            total = self._stats["hits"] + self._stats["misses"]
            hit_rate = (self._stats["hits"] / total * 100) if total > 0 else 0

            return {
                "name": self.name,
                "ttl_seconds": self.ttl_seconds,
                "current_size": len(self._cache),
                "hits": self._stats["hits"],
                "misses": self._stats["misses"],
                "hit_rate": f"{hit_rate:.1f}%",
                "evictions": self._stats["evictions"],
                "refreshes": self._stats["refreshes"]
            }

    async def get_or_fetch(
        self,
        trader_id: str,
        fetch_func: Callable[[], Awaitable[T]],
        force_refresh: bool = False
    ) -> T:
        """获取缓存数据，如果不存在或过期则从 fetch_func 获取。

        Args:
            trader_id: 交易员 ID
            fetch_func: 异步获取数据的函数
            force_refresh: 是否强制刷新（忽略缓存）

        Returns:
            T: 缓存或新获取的数据
        """
        # 强制刷新模式
        if force_refresh:
            logger.info(f"强制刷新缓存: {trader_id}")
            data = await fetch_func()
            self.set(trader_id, data)
            self._stats["refreshes"] += 1
            return data

        # 尝试从缓存获取
        cached_data = self.get(trader_id)
        if cached_data is not None:
            return cached_data

        # 缓存未命中，调用 fetch_func
        logger.info(f"缓存未命中，从 SDK 获取数据: {trader_id}")
        data = await fetch_func()
        self.set(trader_id, data)
        return data

    def cleanup_expired(self) -> int:
        """清理所有过期缓存（手动触发）。

        Returns:
            int: 清理的缓存数量
        """
        with self._lock:
            expired_keys = [
                trader_id
                for trader_id, entry in self._cache.items()
                if self._is_expired(entry)
            ]

            for key in expired_keys:
                del self._cache[key]

            if expired_keys:
                self._stats["evictions"] += len(expired_keys)
                logger.info(f"清理过期缓存: {len(expired_keys)} 条")

            return len(expired_keys)
