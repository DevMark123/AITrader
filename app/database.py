"""Database Connection and Session Management.

NoFX AI Trading System 数据库管理器。
提供异步连接池、会话管理和数据库初始化功能。
"""

import logging
from contextlib import asynccontextmanager
from typing import AsyncGenerator, Optional

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import declarative_base
from sqlalchemy.pool import NullPool

from app.config import settings

# 配置日志
logger = logging.getLogger(__name__)

# 创建异步引擎
engine: AsyncEngine = create_async_engine(
    settings.DATABASE_URL,
    echo=False,  # 关闭SQL日志输出
    future=True,
    pool_pre_ping=True,  # 连接前检查有效性
    pool_recycle=1800,  # 30分钟后回收连接（避免1小时集中回收导致连接池耗尽）
    pool_size=5,  # 核心连接池大小
    max_overflow=10,  # 额外溢出连接数
    pool_timeout=30,  # 获取连接超时时间（秒）
)

# 创建异步会话工厂
async_session_maker = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)

# Base class for models
Base = declarative_base()


class DatabaseManager:
    """数据库管理器。

    提供数据库初始化、连接管理和会话创建功能。
    """

    def __init__(self, db_url: str = settings.DATABASE_URL):
        """初始化数据库管理器。

        Args:
            db_url: 数据库连接URL
        """
        self.db_url = db_url
        self._engine: Optional[AsyncEngine] = None
        self._session_factory: Optional[async_sessionmaker] = None

    async def initialize(self):
        """初始化数据库连接池。"""
        if self._engine is not None:
            return

        self._engine = create_async_engine(
            self.db_url,
            echo=False,
            future=True,
            pool_pre_ping=True,
            pool_recycle=1800,  # 30分钟后回收连接
            pool_size=5,  # 核心连接池大小
            max_overflow=10,  # 额外溢出连接数
            pool_timeout=30,  # 获取连接超时时间（秒）
        )

        self._session_factory = async_sessionmaker(
            self._engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autocommit=False,
            autoflush=False,
        )



    async def close(self):
        """关闭数据库连接池。"""
        if self._engine is not None:
            await self._engine.dispose()
            self._engine = None
            self._session_factory = None


    @asynccontextmanager
    async def get_session(self) -> AsyncGenerator[AsyncSession, None]:
        """获取数据库会话（上下文管理器）。

        Yields:
            AsyncSession: 数据库会话
        """
        if self._session_factory is None:
            raise RuntimeError("数据库未初始化，请先调用 initialize()")

        async with self._session_factory() as session:
            try:
                yield session
            except Exception:
                await session.rollback()
                raise

    async def create_tables(self):
        """创建所有表。"""
        if self._engine is None:
            raise RuntimeError("数据库未初始化")

        async with self._engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)



    async def drop_tables(self):
        """删除所有表。"""
        if self._engine is None:
            raise RuntimeError("数据库未初始化")

        async with self._engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)




# 全局数据库管理器实例
db_manager = DatabaseManager()


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """获取数据库会话（FastAPI依赖）。

    Yields:
        AsyncSession: 数据库会话
    """
    async with async_session_maker() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


async def init_db():
    """初始化数据库。"""
    # 全局引擎已经初始化，只需要创建表
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)




async def close_db():
    """关闭数据库连接。"""
    await engine.dispose()


