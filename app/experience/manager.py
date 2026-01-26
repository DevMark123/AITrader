"""经验学习系统管理器。

统一管理交易数据获取、AI分析和本地存储。
对外提供简洁的接口获取交易经验。
"""

import asyncio
from typing import Optional

from app.config import settings
from app.utils.logger import logger

from .storage import ExperienceStorage
from .fetcher import HyperliquidTradeFetcher
from .analyzer import ExperienceAnalyzer


class ExperienceManager:
    """经验管理器。

    协调各组件，提供统一的经验获取接口。
    """

    def __init__(
        self,
        storage: ExperienceStorage = None,
        fetcher: HyperliquidTradeFetcher = None,
        analyzer: ExperienceAnalyzer = None
    ):
        """初始化管理器。

        Args:
            storage: 存储管理器，如果为 None 则创建新实例
            fetcher: 交易获取器，如果为 None 则创建新实例
            analyzer: AI分析器，如果为 None 则创建新实例
        """
        self.storage = storage or ExperienceStorage()
        self.fetcher = fetcher or HyperliquidTradeFetcher()
        self.analyzer = analyzer or ExperienceAnalyzer()

        # 并发控制
        self._update_locks = {}  # {address: asyncio.Lock}
        self._updating = set()  # 正在更新的地址集合

        logger.info("ExperienceManager 初始化完成")

    def _get_lock(self, address: str) -> asyncio.Lock:
        """获取指定地址的更新锁。

        Args:
            address: 钱包地址

        Returns:
            asyncio.Lock: 更新锁
        """
        if address not in self._update_locks:
            self._update_locks[address] = asyncio.Lock()
        return self._update_locks[address]

    async def get_experience(
        self,
        address: str,
        force_refresh: bool = False
    ) -> str:
        """获取交易经验（对外主接口）。

        实现逻辑：
        1. 检查本地是否有经验缓存
        2. 如果有缓存，先返回内容（无延迟）
        3. 后台检查是否过期
        4. 如果过期或 force_refresh=True，触发异步更新

        Args:
            address: Hyperliquid 钱包地址
            force_refresh: 是否强制刷新

        Returns:
            str: 经验内容文本
        """
        if not address:
            return "错误：钱包地址不能为空"

        try:
            # 1. 尝试加载缓存的经验
            exp_data = self.storage.load_experience(address)

            if exp_data and not force_refresh:
                # 2. 有缓存，先返回内容
                content = exp_data.get("content", "")

                # 3. 后台检查是否过期
                if self.storage.is_experience_expired(
                    address,
                    settings.EXPERIENCE_UPDATE_INTERVAL_HOURS
                ):
                    # 触发后台更新（不等待）
                    logger.info("经验已过期，触发后台更新")
                    asyncio.create_task(self._update_experience(address))

                return content
            else:
                # 4. 没有缓存或强制刷新，同步更新
                logger.info("无缓存或强制刷新，开始同步更新")
                return await self.refresh_now(address)

        except Exception as e:
            logger.error(f"获取经验失败: {e}")
            return f"获取经验失败: {str(e)}"

    async def refresh_now(self, address: str) -> str:
        """立即刷新经验（同步接口）。

        强制立即从 Hyperliquid 获取最新数据并分析，
        阻塞直到新经验生成完成。

        Args:
            address: Hyperliquid 钱包地址

        Returns:
            str: 新生成的经验内容
        """
        if not address:
            return "错误：钱包地址不能为空"

        lock = self._get_lock(address)

        try:
            # 获取锁，防止并发更新
            await lock.acquire()

            logger.info(f"开始刷新经验: address={address}")

            # 1. 从 Hyperliquid 获取最新交易
            if not self.fetcher.info:
                return "错误：Hyperliquid Info 实例未设置，请先调用 set_hyperliquid_info()"

            trades = await self.fetcher.fetch_recent_trades(address)

            if not trades:
                return f"未获取到交易数据（地址: {address}）"

            # 2. 保存交易数据
            self.storage.save_trades(trades, address)

            # 3. AI 分析生成经验
            experience = await self.analyzer.analyze_trades(trades)

            # 4. 保存经验
            self.storage.save_experience(experience, address)

            logger.info(f"经验刷新完成: address={address}")

            return experience

        except Exception as e:
            logger.error(f"刷新经验失败: {e}")
            # 如果刷新失败，尝试返回旧经验
            exp_data = self.storage.load_experience(address)
            if exp_data:
                logger.warning("刷新失败，返回旧经验")
                return exp_data.get("content", "")
            else:
                return f"刷新经验失败: {str(e)}"

        finally:
            lock.release()

    async def _update_experience(self, address: str):
        """后台更新经验（内部方法）。

        不阻塞主流程，在后台异步执行。

        Args:
            address: 钱包地址
        """
        # 防止重复更新
        if address in self._updating:
            logger.debug(f"地址 {address} 正在更新中，跳过")
            return

        self._updating.add(address)

        try:
            await self.refresh_now(address)
        except Exception as e:
            logger.error(f"后台更新经验失败: {e}")
        finally:
            self._updating.discard(address)

    def set_hyperliquid_info(self, info):
        """设置 Hyperliquid Info 实例。

        Args:
            info: Hyperliquid Info 实例（SDK的查询接口）
        """
        self.fetcher.set_info(info)
        logger.info("Hyperliquid Info 实例已设置")

    async def get_trades_summary(self, address: str) -> dict:
        """获取交易数据摘要。

        Args:
            address: 钱包地址

        Returns:
            dict: 交易统计信息
        """
        trades = self.storage.load_trades(address)

        if not trades:
            return {
                "total_trades": 0,
                "message": "暂无交易数据"
            }

        return self.fetcher.calculate_statistics(trades)

    def get_storage_info(self) -> dict:
        """获取存储信息。

        Returns:
            dict: 存储统计信息
        """
        return self.storage.get_storage_info()

    async def cleanup(self):
        """清理过期文件。

        删除超过保留天数的旧文件。
        """
        self.storage.cleanup_expired_files()
        logger.info("过期文件清理完成")

    async def close(self):
        """关闭管理器，释放资源。"""
        await self.analyzer.close()
        logger.info("ExperienceManager 已关闭")


# =============================================================================
# 工厂函数
# =============================================================================

def create_experience_manager(
    storage: ExperienceStorage = None,
    fetcher: HyperliquidTradeFetcher = None,
    analyzer: ExperienceAnalyzer = None
) -> ExperienceManager:
    """创建经验管理器实例（工厂函数）。

    Args:
        storage: 存储管理器（可选）
        fetcher: 交易获取器（可选）
        analyzer: AI分析器（可选）

    Returns:
        ExperienceManager: 管理器实例

    Examples:
        >>> from app.experience import create_experience_manager
        >>> manager = create_experience_manager()
        >>> experience = await manager.get_experience(address="0x...")
    """
    return ExperienceManager(
        storage=storage,
        fetcher=fetcher,
        analyzer=analyzer
    )
