"""CRUD 操作服务。

NoFX AI Trading System 数据库 CRUD 操作。
提供用户、AI模型、交易所、交易员和系统配置的增删改查功能。
"""

import logging
from datetime import datetime
from typing import Dict, List, Optional
from uuid import uuid4

import bcrypt
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.database import AIModel, Exchange, SystemConfig, Trader, Trade, User
from app.models.schemas import (
    AIModelCreate,
    AIModelUpdate,
    ExchangeCreate,
    ExchangeUpdate,
    TraderCreate,
    TraderUpdate,
    UserCreate,
)

# 配置日志
logger = logging.getLogger(__name__)


# ============================================================================
# User CRUD
# ============================================================================


async def create_user(db: AsyncSession, user_data: UserCreate) -> User:
    """创建用户。

    Args:
        db: 数据库会话
        user_data: 用户创建数据

    Returns:
        User: 创建的用户对象

    Raises:
        ValueError: 如果邮箱已存在
    """
    # 检查邮箱是否已存在
    existing = await get_user_by_email(db, user_data.email)
    if existing:
        raise ValueError(f"Email already registered: {user_data.email}")

    # 哈希密码（bcrypt有72字节限制，确保不超过）
    password_bytes = user_data.password.encode('utf-8')[:72]  # 自动截断到72字节
    password_hash = bcrypt.hashpw(password_bytes, bcrypt.gensalt()).decode('utf-8')

    # 创建用户
    user = User(
        id=str(uuid4()),
        email=user_data.email,
        password_hash=password_hash,
        otp_verified=False,
    )

    db.add(user)
    await db.commit()
    await db.refresh(user)

    logger.info(f"User created: {user.id}")
    return user


async def get_user_by_id(db: AsyncSession, user_id: str) -> Optional[User]:
    """根据ID获取用户。

    Args:
        db: 数据库会话
        user_id: 用户ID

    Returns:
        User | None: 用户对象或None
    """
    result = await db.execute(select(User).where(User.id == user_id))
    return result.scalar_one_or_none()


async def get_user_by_email(db: AsyncSession, email: str) -> Optional[User]:
    """根据邮箱获取用户。

    Args:
        db: 数据库会话
        email: 用户邮箱

    Returns:
        User | None: 用户对象或None
    """
    result = await db.execute(select(User).where(User.email == email))
    return result.scalar_one_or_none()


async def verify_user_password(user: User, password: str) -> bool:
    """验证用户密码。

    Args:
        user: 用户对象
        password: 明文密码

    Returns:
        bool: 密码是否正确
    """
    return pwd_context.verify(password, user.password_hash)


# ============================================================================
# AIModel CRUD
# ============================================================================


async def get_user_ai_models(db: AsyncSession, user_id: str) -> List[AIModel]:
    """获取用户的所有AI模型。

    Args:
        db: 数据库会话
        user_id: 用户ID

    Returns:
        List[AIModel]: AI模型列表
    """
    result = await db.execute(
        select(AIModel)
        .where(AIModel.user_id == user_id)
        .order_by(AIModel.created_at.desc())
    )
    return list(result.scalars().all())


async def get_ai_model(db: AsyncSession, model_id: str, user_id: str) -> Optional[AIModel]:
    """获取指定的AI模型。

    Args:
        db: 数据库会话
        model_id: 模型ID
        user_id: 用户ID

    Returns:
        AIModel | None: AI模型对象或None
    """
    result = await db.execute(
        select(AIModel).where(AIModel.id == model_id, AIModel.user_id == user_id)
    )
    return result.scalar_one_or_none()


async def create_ai_model(db: AsyncSession, user_id: str, model_data: AIModelCreate) -> AIModel:
    """创建AI模型。

    Args:
        db: 数据库会话
        user_id: 用户ID
        model_data: AI模型创建数据

    Returns:
        AIModel: 创建的AI模型对象

    Raises:
        ValueError: 如果模型ID已存在
    """
    # 检查模型ID是否已存在
    existing = await get_ai_model(db, model_data.id, user_id)
    if existing:
        raise ValueError(f"AI Model already exists: {model_data.id}")

    # 创建新模型
    model = AIModel(
        id=model_data.id,
        user_id=user_id,
        name=model_data.name,
        provider=model_data.provider,
        enabled=model_data.enabled,
        api_key=model_data.api_key,
    )
    db.add(model)
    await db.commit()
    await db.refresh(model)

    logger.info(f"AIModel created: {model_data.id}")
    return model


async def update_ai_model(
    db: AsyncSession, user_id: str, model_id: str, update_data: AIModelUpdate
) -> AIModel:
    """更新AI模型配置。

    如果模型不存在则创建，存在则更新。

    Args:
        db: 数据库会话
        user_id: 用户ID
        model_id: 模型ID（如 "deepseek", "qwen"）
        update_data: 更新数据

    Returns:
        AIModel: 更新后的AI模型对象
    """
    # 尝试获取现有模型
    model = await get_ai_model(db, model_id, user_id)

    if model:
        # 更新现有模型
        model.enabled = update_data.enabled
        if update_data.api_key is not None:
            model.api_key = update_data.api_key
        logger.info(f"AIModel updated: {model_id}")
    else:
        # 创建新模型
        model = AIModel(
            id=model_id,
            user_id=user_id,
            name=model_id.upper(),
            provider=model_id,
            enabled=update_data.enabled,
            api_key=update_data.api_key,
        )
        db.add(model)
        logger.info(f"AIModel created: {model_id}")

    await db.commit()
    await db.refresh(model)
    return model


async def delete_ai_model(db: AsyncSession, model_id: str, user_id: str) -> bool:
    """删除AI模型。

    Args:
        db: 数据库会话
        model_id: 模型ID
        user_id: 用户ID

    Returns:
        bool: 是否删除成功
    """
    model = await get_ai_model(db, model_id, user_id)
    if not model:
        return False

    await db.delete(model)
    await db.commit()
    logger.info(f"AIModel deleted: {model_id}")
    return True


async def get_ai_api_key(db: AsyncSession, user_id: str, provider: str) -> str:
    """获取指定provider的API密钥。

    Args:
        db: 数据库会话
        user_id: 用户ID
        provider: AI提供商 (deepseek/qwen/openai/anthropic/volcengine)

    Returns:
        API密钥字符串

    Raises:
        ValueError: 未找到对应provider的配置
    """
    models = await get_user_ai_models(db, user_id)
    for model in models:
        if model.provider == provider and model.enabled:
            # 注意：数据库中的 api_key 是普通字符串，不是 SecretStr
            return model.api_key
    raise ValueError(f"未找到 {provider} 的API配置，请先在设置页面配置")


# ============================================================================
# Exchange CRUD
# ============================================================================


async def get_user_exchanges(db: AsyncSession, user_id: str) -> List[Exchange]:
    """获取用户的所有交易所配置。

    Args:
        db: 数据库会话
        user_id: 用户ID

    Returns:
        List[Exchange]: 交易所配置列表
    """
    result = await db.execute(
        select(Exchange)
        .where(Exchange.user_id == user_id)
        .order_by(Exchange.created_at.desc())
    )
    return list(result.scalars().all())


async def get_exchange(
    db: AsyncSession, exchange_id: str, user_id: str
) -> Optional[Exchange]:
    """获取指定的交易所配置。

    Args:
        db: 数据库会话
        exchange_id: 交易所ID
        user_id: 用户ID

    Returns:
        Exchange | None: 交易所配置对象或None
    """
    result = await db.execute(
        select(Exchange).where(
            Exchange.id == exchange_id, Exchange.user_id == user_id
        )
    )
    return result.scalar_one_or_none()


async def create_exchange(db: AsyncSession, user_id: str, exchange_data: ExchangeCreate) -> Exchange:
    """创建交易所配置。

    Args:
        db: 数据库会话
        user_id: 用户ID
        exchange_data: 交易所创建数据

    Returns:
        Exchange: 创建的交易所配置对象

    Raises:
        ValueError: 如果交易所ID已存在
    """
    # 检查交易所ID是否已存在
    existing = await get_exchange(db, exchange_data.id, user_id)
    if existing:
        raise ValueError(f"Exchange already exists: {exchange_data.id}")

    # 创建新交易所配置
    exchange = Exchange(
        id=exchange_data.id,
        user_id=user_id,
        name=exchange_data.name,
        type=exchange_data.type,
        enabled=exchange_data.enabled,
        api_key=exchange_data.api_key,
        secret_key=exchange_data.secret_key,
        testnet=exchange_data.testnet,
        hyperliquid_wallet_addr=exchange_data.hyperliquid_wallet_addr,
        aster_user=exchange_data.aster_user,
        aster_signer=exchange_data.aster_signer,
        aster_private_key=exchange_data.aster_private_key,
    )
    db.add(exchange)
    await db.commit()
    await db.refresh(exchange)

    logger.info(f"Exchange created: {exchange_data.id}")
    return exchange


async def update_exchange(
    db: AsyncSession, user_id: str, exchange_id: str, update_data: ExchangeUpdate
) -> Exchange:
    """更新交易所配置。

    Args:
        db: 数据库会话
        user_id: 用户ID
        exchange_id: 交易所ID
        update_data: 更新数据

    Returns:
        Exchange: 更新后的交易所配置对象
    """
    # 获取现有配置
    exchange = await get_exchange(db, exchange_id, user_id)

    if exchange:
        # 更新现有配置
        exchange.enabled = update_data.enabled
        if update_data.api_key is not None:
            exchange.api_key = update_data.api_key
        if update_data.secret_key is not None:
            exchange.secret_key = update_data.secret_key
        if update_data.testnet is not None:
            exchange.testnet = update_data.testnet
        if update_data.hyperliquid_wallet_addr is not None:
            exchange.hyperliquid_wallet_addr = update_data.hyperliquid_wallet_addr
        if update_data.aster_user is not None:
            exchange.aster_user = update_data.aster_user
        if update_data.aster_signer is not None:
            exchange.aster_signer = update_data.aster_signer
        if update_data.aster_private_key is not None:
            exchange.aster_private_key = update_data.aster_private_key

        logger.info(f"Exchange updated: {exchange_id}")
    else:
        # 创建新配置
        from app.models.enums import ExchangeType

        exchange = Exchange(
            id=exchange_id,
            user_id=user_id,
            name=exchange_id.upper(),
            type=exchange_id,
            enabled=update_data.enabled,
            api_key=update_data.api_key,
            secret_key=update_data.secret_key,
            testnet=update_data.testnet if update_data.testnet is not None else False,
            hyperliquid_wallet_addr=update_data.hyperliquid_wallet_addr,
            aster_user=update_data.aster_user,
            aster_signer=update_data.aster_signer,
            aster_private_key=update_data.aster_private_key,
        )
        db.add(exchange)
        logger.info(f"Exchange created: {exchange_id}")

    await db.commit()
    await db.refresh(exchange)
    return exchange


async def delete_exchange(db: AsyncSession, exchange_id: str, user_id: str) -> bool:
    """删除交易所配置。

    Args:
        db: 数据库会话
        exchange_id: 交易所ID
        user_id: 用户ID

    Returns:
        bool: 是否删除成功
    """
    exchange = await get_exchange(db, exchange_id, user_id)
    if not exchange:
        return False

    await db.delete(exchange)
    await db.commit()
    logger.info(f"Exchange deleted: {exchange_id}")
    return True


# ============================================================================
# Trader CRUD
# ============================================================================


async def get_user_traders(db: AsyncSession, user_id: str) -> List[Trader]:
    """获取用户的所有交易员。

    Args:
        db: 数据库会话
        user_id: 用户ID

    Returns:
        List[Trader]: 交易员列表
    """
    result = await db.execute(
        select(Trader)
        .where(Trader.user_id == user_id)
        .options(
            selectinload(Trader.ai_model),
            selectinload(Trader.exchange),
        )
        .order_by(Trader.created_at.desc())
    )
    return list(result.scalars().all())


async def get_trader(
    db: AsyncSession, trader_id: str, user_id: str
) -> Optional[Trader]:
    """获取指定的交易员。

    Args:
        db: 数据库会话
        trader_id: 交易员ID
        user_id: 用户ID

    Returns:
        Trader | None: 交易员对象或None
    """
    result = await db.execute(
        select(Trader)
        .options(
            selectinload(Trader.ai_model),
            selectinload(Trader.exchange),
        )
        .where(Trader.id == trader_id, Trader.user_id == user_id)
    )
    return result.scalar_one_or_none()


async def update_trader_running_status(
    db: AsyncSession, trader_id: str, is_running: bool
) -> bool:
    """更新交易员运行状态。

    Args:
        db: 数据库会话
        trader_id: 交易员ID
        is_running: 运行状态

    Returns:
        bool: 是否更新成功
    """
    try:
        result = await db.execute(
            update(Trader)
            .where(Trader.id == trader_id)
            .values(is_running=is_running, updated_at=datetime.now())
        )
        await db.commit()
        return result.rowcount > 0
    except Exception as e:
        await db.rollback()
        logger.error(f"更新交易员运行状态失败: {e}")
        return False


async def create_trader(
    db: AsyncSession, user_id: str, trader_data: TraderCreate
) -> Trader:
    """创建交易员。

    Args:
        db: 数据库会话
        user_id: 用户ID
        trader_data: 交易员创建数据

    Returns:
        Trader: 创建的交易员对象

    Raises:
        ValueError: 如果AI模型或交易所不存在
    """
    # 验证AI模型存在
    ai_model = await get_ai_model(db, trader_data.ai_model_id, user_id)
    if not ai_model:
        raise ValueError(f"AIModel not found: {trader_data.ai_model_id}")

    # 验证交易所存在
    exchange = await get_exchange(db, trader_data.exchange_id, user_id)
    if not exchange:
        raise ValueError(f"Exchange not found: {trader_data.exchange_id}")

    # 创建交易员
    trader = Trader(
        id=str(uuid4()),
        user_id=user_id,
        name=trader_data.name,
        ai_model_id=trader_data.ai_model_id,
        exchange_id=trader_data.exchange_id,
        initial_balance=trader_data.initial_balance,
        scan_interval_minutes=trader_data.scan_interval_minutes,
        custom_prompt=trader_data.custom_prompt,
        override_base_prompt=trader_data.override_base_prompt,
        is_running=False,
    )

    db.add(trader)
    await db.commit()
    await db.refresh(trader)

    # 重新加载关联数据
    trader = await get_trader(db, trader.id, user_id)

    logger.info(f"Trader created: {trader.id}")
    return trader


async def update_trader(
    db: AsyncSession, trader_id: str, user_id: str, update_data: TraderUpdate
) -> Trader:
    """更新交易员配置。

    Args:
        db: 数据库会话
        trader_id: 交易员ID
        user_id: 用户ID
        update_data: 更新数据

    Returns:
        Trader: 更新后的交易员对象

    Raises:
        ValueError: 如果交易员不存在
    """
    trader = await get_trader(db, trader_id, user_id)
    if not trader:
        raise ValueError(f"Trader not found: {trader_id}")

    # 更新字段
    if update_data.name is not None:
        trader.name = update_data.name
    if update_data.ai_model_id is not None:
        # 验证AI模型存在
        ai_model = await get_ai_model(db, update_data.ai_model_id, user_id)
        if not ai_model:
            raise ValueError(f"AIModel not found: {update_data.ai_model_id}")
        trader.ai_model_id = update_data.ai_model_id
    if update_data.exchange_id is not None:
        # 验证交易所存在
        exchange = await get_exchange(db, update_data.exchange_id, user_id)
        if not exchange:
            raise ValueError(f"Exchange not found: {update_data.exchange_id}")
        trader.exchange_id = update_data.exchange_id
    if update_data.initial_balance is not None:
        trader.initial_balance = update_data.initial_balance
    if update_data.scan_interval_minutes is not None:
        trader.scan_interval_minutes = update_data.scan_interval_minutes
    if update_data.custom_prompt is not None:
        trader.custom_prompt = update_data.custom_prompt
    if update_data.override_base_prompt is not None:
        trader.override_base_prompt = update_data.override_base_prompt

    await db.commit()
    await db.refresh(trader)

    # 重新加载关联数据
    trader = await get_trader(db, trader_id, user_id)

    logger.info(f"Trader updated: {trader_id}")
    return trader


async def delete_trader(db: AsyncSession, trader_id: str, user_id: str) -> bool:
    """删除交易员。

    Args:
        db: 数据库会话
        trader_id: 交易员ID
        user_id: 用户ID

    Returns:
        bool: 是否删除成功
    """
    trader = await get_trader(db, trader_id, user_id)
    if not trader:
        return False

    await db.delete(trader)
    await db.commit()
    logger.info(f"Trader deleted: {trader_id}")
    return True


async def update_trader_status(
    db: AsyncSession, trader_id: str, user_id: str, is_running: bool
) -> Trader:
    """更新交易员运行状态。

    Args:
        db: 数据库会话
        trader_id: 交易员ID
        user_id: 用户ID
        is_running: 是否正在运行

    Returns:
        Trader: 更新后的交易员对象

    Raises:
        ValueError: 如果交易员不存在
    """
    trader = await get_trader(db, trader_id, user_id)
    if not trader:
        raise ValueError(f"Trader not found: {trader_id}")

    trader.is_running = is_running
    await db.commit()
    await db.refresh(trader)

    logger.info(f"Trader status updated: {trader_id} -> is_running={is_running}")
    return trader


# ============================================================================
# SystemConfig CRUD
# ============================================================================


async def get_system_config(db: AsyncSession, key: str) -> Optional[str]:
    """获取系统配置。

    Args:
        db: 数据库会话
        key: 配置键

    Returns:
        str | None: 配置值或None
    """
    result = await db.execute(select(SystemConfig).where(SystemConfig.key == key))
    config = result.scalar_one_or_none()
    return config.value if config else None


async def set_system_config(db: AsyncSession, key: str, value: str) -> SystemConfig:
    """设置系统配置。

    Args:
        db: 数据库会话
        key: 配置键
        value: 配置值

    Returns:
        SystemConfig: 配置对象
    """
    # 尝试获取现有配置
    result = await db.execute(select(SystemConfig).where(SystemConfig.key == key))
    config = result.scalar_one_or_none()

    if config:
        # 更新现有配置
        config.value = value
        logger.info(f"SystemConfig updated: {key}")
    else:
        # 创建新配置
        config = SystemConfig(key=key, value=value)
        db.add(config)
        logger.info(f"SystemConfig created: {key}")

    await db.commit()
    await db.refresh(config)
    return config


async def get_all_system_configs(db: AsyncSession) -> dict[str, str]:
    """获取所有系统配置。

    Args:
        db: 数据库会话

    Returns:
        dict[str, str]: 配置字典
    """
    result = await db.execute(select(SystemConfig))
    configs = result.scalars().all()
    return {config.key: config.value for config in configs}


# ============================================================================
# 状态清理函数
# ============================================================================

async def cleanup_running_traders_on_startup():
    """应用启动时清理所有运行中的交易员状态。

    服务器重启后，内存中的交易循环会丢失，但数据库中is_running状态可能仍为True。
    为避免状态不一致，启动时将所有trader重置为停止状态。

    此函数会在应用启动时自动调用，确保前后端状态一致。
    """
    from app.database import get_db
    from app.utils.logger import logger

    async for db in get_db():
        try:
            # 查询所有运行中的trader
            result = await db.execute(
                select(Trader).where(Trader.is_running == True)
            )
            running_traders = result.scalars().all()

            if running_traders:
                logger.warning(f"检测到 {len(running_traders)} 个运行中的trader "
                             f"(可能是服务器重启导致)，将全部重置为停止状态")

                for trader in running_traders:
                    logger.info(f"重置trader状态: {trader.id} ({trader.name}) "
                              f"从运行中 → 已停止")

                # 批量更新状态
                await db.execute(
                    update(Trader).where(Trader.is_running == True)
                    .values(is_running=False)
                )
                await db.commit()

                logger.info("✅ 交易员状态清理完成")
            else:
                logger.info("✅ 启动时检测：无运行中的trader")

        except Exception as e:
            logger.error(f"清理交易员状态失败: {e}")
        finally:
            break


# ============================================================================
# Trade CRUD
# ============================================================================


async def create_trade_from_fill(
    db: AsyncSession,
    trade_data: dict,
    user_id: str,
    trader_id: str
) -> Trade:
    """从成交数据创建 Trade 记录。

    Args:
        db: 数据库会话
        trade_data: 交易数据字典（来自交易所 API）
        user_id: 用户ID
        trader_id: 交易员ID

    Returns:
        Trade: 创建的交易记录
    """
    from datetime import datetime

    trade = Trade(
        id=trade_data.get('id', str(uuid4())),
        trader_id=trader_id,
        user_id=user_id,
        symbol=trade_data['symbol'],
        side=trade_data['side'],
        entry_price=trade_data['entry_price'],
        entry_time=datetime.fromisoformat(trade_data['entry_time']) if isinstance(trade_data['entry_time'], str) else trade_data['entry_time'],
        quantity=trade_data['quantity'],
        leverage=trade_data.get('leverage', 1),
        exit_price=trade_data.get('exit_price'),
        exit_time=datetime.fromisoformat(trade_data['exit_time']) if isinstance(trade_data.get('exit_time'), str) else trade_data.get('exit_time'),
        exit_reason=trade_data.get('exit_reason'),
        pnl=trade_data.get('pnl'),
        pnl_pct=trade_data.get('pnl_pct'),
        commission=trade_data.get('commission', 0),
    )

    db.add(trade)
    await db.commit()
    await db.refresh(trade)

    logger.info(f"Trade created: {trade.id} - {trade.symbol} {trade.side}")
    return trade


async def bulk_upsert_trades(
    db: AsyncSession,
    trades: List[dict],
    user_id: str,
    trader_id: str
) -> dict:
    """批量插入或更新交易记录。

    去重策略：基于 (user_id, symbol, entry_time, entry_price, quantity, side)

    Args:
        db: 数据库会话
        trades: 交易数据列表
        user_id: 用户ID
        trader_id: 交易员ID

    Returns:
        dict: 统计信息 {new, updated, total}
    """
    from datetime import datetime
    from sqlalchemy import insert

    new_count = 0
    updated_count = 0

    for trade_data in trades:
        # 检查是否已存在
        result = await db.execute(
            select(Trade).where(
                Trade.user_id == user_id,
                Trade.symbol == trade_data['symbol'],
                Trade.entry_time == datetime.fromisoformat(trade_data['entry_time']) if isinstance(trade_data['entry_time'], str) else trade_data['entry_time'],
                Trade.entry_price == trade_data['entry_price'],
                Trade.quantity == trade_data['quantity'],
                Trade.side == trade_data['side']
            )
        )
        existing = result.scalar_one_or_none()

        if existing:
            # 更新现有记录
            existing.exit_price = trade_data.get('exit_price')
            existing.exit_time = datetime.fromisoformat(trade_data['exit_time']) if isinstance(trade_data.get('exit_time'), str) else trade_data.get('exit_time')
            existing.exit_reason = trade_data.get('exit_reason')
            existing.pnl = trade_data.get('pnl')
            existing.pnl_pct = trade_data.get('pnl_pct')
            existing.commission = trade_data.get('commission', 0)
            existing.updated_at = datetime.now()
            updated_count += 1
        else:
            # 创建新记录
            await create_trade_from_fill(db, trade_data, user_id, trader_id)
            new_count += 1

    await db.commit()

    logger.info(f"Trades bulk upsert: {new_count} new, {updated_count} updated")

    return {
        'new': new_count,
        'updated': updated_count,
        'total': len(trades)
    }


async def bulk_upsert_trades_optimized(
    db: AsyncSession,
    trades: List[dict],
    user_id: str,
    trader_id: str
) -> Dict[str, int]:
    """批量插入或更新交易记录（优化版 - SQLite兼容）。

    使用批量删除+批量插入策略，避免 N+1 查询问题。
    适用于 SQLite 和其他不支持 ON CONFLICT 的数据库。

    去重策略：基于 (user_id, symbol, entry_time, entry_price, quantity, side)

    Args:
        db: 数据库会话
        trades: 交易数据列表
        user_id: 用户ID
        trader_id: 交易员ID

    Returns:
        统计信息 {new, updated, total}
    """
    from datetime import datetime
    from sqlalchemy import delete, or_, and_

    if not trades:
        return {"new": 0, "updated": 0, "total": 0}

    # 准备数据
    values = []
    for trade_data in trades:
        entry_time = trade_data.get('entry_time')
        if isinstance(entry_time, str):
            entry_time = datetime.fromisoformat(entry_time)

        exit_time = trade_data.get('exit_time')
        if exit_time and isinstance(exit_time, str):
            exit_time = datetime.fromisoformat(exit_time)

        values.append({
            "id": trade_data.get("id"),
            "user_id": user_id,
            "trader_id": trader_id,
            "symbol": trade_data.get("symbol"),
            "side": trade_data.get("side"),
            "entry_price": trade_data.get("entry_price"),
            "entry_time": entry_time,
            "exit_price": trade_data.get("exit_price"),
            "exit_time": exit_time,
            "quantity": trade_data.get("quantity"),
            "leverage": trade_data.get("leverage", 1),
            "pnl": trade_data.get("pnl"),
            "pnl_pct": trade_data.get("pnl_pct"),
            "commission": trade_data.get("commission", 0),
            "exit_reason": trade_data.get("exit_reason"),
        })

    # 批量删除已存在的记录（一次性操作）
    # 构建删除条件
    delete_conditions = []
    for trade_data in trades:
        entry_time = trade_data.get('entry_time')
        if isinstance(entry_time, str):
            entry_time = datetime.fromisoformat(entry_time)

        delete_conditions.append(and_(
            Trade.user_id == user_id,
            Trade.symbol == trade_data.get("symbol"),
            Trade.entry_time == entry_time,
            Trade.entry_price == trade_data.get("entry_price"),
            Trade.quantity == trade_data.get("quantity"),
            Trade.side == trade_data.get("side")
        ))

    if delete_conditions:
        # 使用 OR 连接所有删除条件（一次性删除）
        delete_stmt = delete(Trade).where(or_(*delete_conditions))
        await db.execute(delete_stmt)

    # 批量插入新记录（一次性操作）
    db.add_all([Trade(**value) for value in values])
    await db.commit()

    logger.info(f"Trades bulk upsert (optimized): {len(trades)} processed")

    return {"new": len(trades), "updated": 0, "total": len(trades)}


async def get_user_trades_with_filters(
    db: AsyncSession,
    user_id: str,
    trader_id: str = None,
    symbol: str = None,
    start_time: datetime = None,
    end_time: datetime = None,
    exit_reason: str = None,
    limit: int = 100
) -> List[Trade]:
    """查询用户交易记录（支持多种筛选）。

    Args:
        db: 数据库会话
        user_id: 用户ID
        trader_id: 可选，交易员ID
        symbol: 可选，交易对筛选
        start_time: 可选，开始时间
        end_time: 可选，结束时间
        exit_reason: 可选，平仓原因筛选
        limit: 返回记录数量限制

    Returns:
        List[Trade]: 交易记录列表
    """
    query = select(Trade).where(Trade.user_id == user_id)

    # 添加筛选条件
    if trader_id:
        query = query.where(Trade.trader_id == trader_id)

    if symbol:
        query = query.where(Trade.symbol == symbol)

    if start_time:
        query = query.where(Trade.entry_time >= start_time)

    if end_time:
        query = query.where(Trade.entry_time <= end_time)

    if exit_reason:
        query = query.where(Trade.exit_reason == exit_reason)

    # 排序和限制
    query = query.order_by(Trade.entry_time.desc()).limit(limit)

    result = await db.execute(query)
    return list(result.scalars().all())


async def get_recent_trades_for_prompt(
    db: AsyncSession,
    user_id: str,
    trader_id: str,
    limit: int = 5
) -> List[dict]:
    """获取最近的交易记录用于AI提示词。

    只返回已平仓的交易记录，用于AI决策参考。

    Args:
        db: 数据库会话
        user_id: 用户ID
        trader_id: 交易员ID
        limit: 返回记录数量（默认5条）

    Returns:
        List[dict]: 交易记录字典列表，包含关键字段
        [
            {
                "symbol": "BTCUSDC",
                "side": "long",
                "entry_price": 50000.0,
                "exit_price": 51500.0,
                "pnl": 150.0,
                "pnl_pct": 3.0,
                "exit_reason": "take_profit",
                "entry_time": datetime,
                "exit_time": datetime
            },
            ...
        ]
    """
    # 只查询已平仓的交易（exit_time IS NOT NULL）
    query = select(Trade).where(
        Trade.user_id == user_id,
        Trade.trader_id == trader_id,
        Trade.exit_time.isnot(None)
    ).order_by(
        Trade.exit_time.desc()
    ).limit(limit)

    result = await db.execute(query)
    trades = result.scalars().all()

    # 转换为简化字典
    simplified_trades = []
    for trade in trades:
        simplified_trades.append({
            "symbol": trade.symbol,
            "side": trade.side,
            "entry_price": trade.entry_price,
            "exit_price": trade.exit_price,
            "pnl": trade.pnl,
            "pnl_pct": trade.pnl_pct,
            "exit_reason": trade.exit_reason,
            "entry_time": trade.entry_time,
            "exit_time": trade.exit_time
        })

    return simplified_trades


async def get_trade_by_order_id(
    db: AsyncSession,
    order_id: str,
    user_id: str
) -> Optional[Trade]:
    """根据订单ID查找交易记录。

    Args:
        db: 数据库会话
        order_id: 订单ID
        user_id: 用户ID

    Returns:
        Trade | None: 交易记录或None
    """
    # 注意：当前 Trade 模型没有存储 order_id 字段
    # 如果需要此功能，应该在 Trade 模型中添加 entry_order_id 和 exit_order_id 字段
    # 这里返回 None 作为占位符
    logger.warning(f"get_trade_by_order_id not implemented: order_id={order_id}")
    return None


async def get_hyperliquid_config_for_user(
    db: AsyncSession,
    user_id: str
) -> Optional[dict]:
    """获取用户的 Hyperliquid 配置。

    Args:
        db: 数据库会话
        user_id: 用户ID

    Returns:
        配置字典 {"private_key": str, "testnet": bool} 或 None
    """
    from app.models.database import Exchange

    result = await db.execute(
        select(Exchange).where(
            Exchange.user_id == user_id,
            Exchange.type == "hyperliquid",
            Exchange.enabled == True
        )
    )
    exchange = result.scalar_one_or_none()

    if not exchange:
        logger.warning(f"用户 {user_id} 未配置 Hyperliquid 交易所")
        return None

    if not exchange.hyperliquid_wallet_addr:
        logger.warning(f"用户 {user_id} 的 Hyperliquid 配置缺少钱包地址")
        return None

    # Hyperliquid 的私钥存储在 secret_key 字段中
    private_key = exchange.secret_key
    if not private_key:
        logger.warning(f"用户 {user_id} 的 Hyperliquid 配置缺少私钥")
        return None

    return {
        "private_key": private_key,
        "testnet": exchange.testnet or False
    }
