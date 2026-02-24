"""交易相关API路由。"""

from fastapi import APIRouter, HTTPException, status, Query, Depends
from typing import List, Optional
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc
from sqlalchemy.orm import selectinload

from app.api.schemas import (
    APIResponse,
    TradingStatus,
    PositionInfo,
    BalanceInfo,
    TraderInfo,
    CreateTraderRequest,
    StartTradingRequest,
    DecisionDetail,
    DecisionRecord,
    EquityHistoryPoint,
    PerformanceMetrics,
)
from app.api.dependencies import UserDep, get_db
from app.services import crud
from app.utils.logger import logger
from app.models.database import Decision, Trader as TraderModel
from app.exchanges.base import PositionInfo as ExchangePositionInfo
from app.config import settings
import json


router = APIRouter()

# ===========================================================================
# API缓存初始化
# ===========================================================================
if settings.API_CACHE_ENABLED:
    from app.utils.cache import APICache

    _balance_cache = APICache(
        ttl_seconds=settings.API_CACHE_TTL_SECONDS,
        name="BalanceCache"
    )
    _positions_cache = APICache(
        ttl_seconds=settings.API_CACHE_TTL_SECONDS,
        name="PositionsCache"
    )
    logger.info(f"API缓存已启用，TTL={settings.API_CACHE_TTL_SECONDS}秒")
else:
    _balance_cache = None
    _positions_cache = None
    logger.warning("API缓存已禁用")


def format_position_data(pos: ExchangePositionInfo) -> dict:
    """
    统一的持仓数据格式化函数。

    使用交易所API返回的真实数据，不进行额外计算。

    Args:
        pos: 交易所返回的持仓信息

    Returns:
        dict: 格式化后的持仓数据
    """
    # 使用交易所返回的真实盈亏数据
    unrealized_pnl = pos.un_realized_profit

    # 优先使用API返回的保证金，如果没有则计算
    if pos.margin_used is not None:
        margin_used = pos.margin_used
    else:
        # 降级到手动计算
        position_value = pos.entry_price * pos.position_amt
        margin_used = position_value / pos.leverage if pos.leverage > 0 else 0

    # 计算盈亏百分比
    # 优先使用API返回的收益率
    if pos.return_on_equity is not None:
        unrealized_pnl_pct = pos.return_on_equity * 100
    else:
        # 降级到手动计算
        unrealized_pnl_pct = (unrealized_pnl / margin_used * 100) if margin_used > 0 else 0

    # 处理开仓时间和持仓时长
    open_time = pos.open_time if pos.open_time else 0

    # 计算持仓时长（分钟）
    holding_duration_minutes = 0
    if open_time > 0:
        import time
        current_time_ms = int(time.time() * 1000)
        holding_duration_ms = current_time_ms - open_time
        holding_duration_minutes = holding_duration_ms // 60000  # 转换为分钟

    # 构建止盈止损信息字符串（用于AI决策）
    tpsl_info = []
    if pos.take_profit_price:
        tpsl_info.append(f"TP={pos.take_profit_price:.2f}")
    if pos.stop_loss_price:
        tpsl_info.append(f"SL={pos.stop_loss_price:.2f}")
    tpsl_str = " | ".join(tpsl_info) if tpsl_info else "无"

    result = {
        "symbol": pos.symbol,
        "side": pos.side,
        "entry_price": pos.entry_price,
        "mark_price": pos.mark_price,
        "quantity": pos.position_amt,
        "leverage": pos.leverage,
        "profit_amount": unrealized_pnl,
        "unrealized_pnl": unrealized_pnl,
        "unrealized_pnl_pct": unrealized_pnl_pct,
        "margin_used": margin_used,
        "liquidation_price": pos.liquidation_price,
        "take_profit_price": pos.take_profit_price,
        "stop_loss_price": pos.stop_loss_price,
        "open_time": open_time,
        "holding_duration_minutes": holding_duration_minutes,  # 持仓时长（分钟）
        "update_time": open_time,  # 使用开仓时间作为更新时间
    }

    # logger.info(
    #     f"持仓数据格式化: {pos.symbol} {pos.side} | "
    #     f"入场价={pos.entry_price:.2f} | "
    #     f"标记价={pos.mark_price:.2f} | "
    #     f"数量={pos.position_amt:.4f} | "
    #     f"杠杆={pos.leverage}x | "
    #     f"保证金={margin_used:.2f} | "
    #     f"盈亏额={unrealized_pnl:.4f} | "
    #     f"盈亏%={unrealized_pnl_pct:.2f}% | "
    #     f"止盈止损={tpsl_str} | "
    #     f"持仓时长={holding_duration_minutes}分钟"
    # )

    return result


# ============================================================================
# 全局状态（实际使用时应替换为数据库或状态管理器）
# ============================================================================

# 模拟交易状态
_trading_state = {
    "is_running": False,
    "start_time": None,
    "cycle_count": 0,
    "last_decision_time": None,
}

# 模拟交易员列表
_traders = [
    {
        "id": "trader_001",
        "name": "默认交易员",
        "status": "active",
        "config": {
            "account_equity": 1000,
            "btc_eth_leverage": 20,
            "altcoin_leverage": 10,
        },
        "created_at": datetime.now(),
        "updated_at": None,
    }
]

# 模拟持仓数据
_mock_positions = [
    {
        "symbol": "ETHUSDT",
        "side": "long",
        "entry_price": 3200.0,
        "mark_price": 3250.0,
        "quantity": 3.125,
        "leverage": 10,
        "unrealized_pnl": 156.25,
        "unrealized_pnl_pct": 1.56,
        "margin_used": 1000.0,
        "liquidation_price": 2800.0,
        "update_time": int(datetime.now().timestamp() * 1000),
    }
]

# 模拟余额数据
_mock_balance = {
    "total_equity": 10000.0,
    "available_balance": 8500.0,
    "total_pnl": 156.25,
    "total_pnl_pct": 1.56,
    "margin_used": 1000.0,
    "margin_used_pct": 11.76,
    "position_count": 1,
}

# 模拟决策历史
_mock_decisions = [
    {
        "timestamp": datetime.now(),
        "cycle_number": 1,
        "decisions": [
            {
                "symbol": "ETHUSDT",
                "action": "open_long",
                "confidence": 0.85,
                "reason": "技术指标显示上涨趋势"
            }
        ],
        "raw_response": "基于当前市场分析，建议做多ETH..."
    }
]

# 模拟权益历史
_mock_equity_history = [
    {
        "timestamp": int(datetime.now().timestamp() * 1000) - 3600000,
        "equity": 9843.75,
        "pnl": -156.25,
        "pnl_pct": -1.56
    },
    {
        "timestamp": int(datetime.now().timestamp() * 1000),
        "equity": 10000.0,
        "pnl": 0.0,
        "pnl_pct": 0.0
    }
]

# 模拟性能指标
_mock_performance = {
    "total_cycles": 10,
    "total_decisions": 15,
    "total_trades": 8,
    "winning_trades": 5,
    "losing_trades": 3,
    "win_rate": 62.5,
    "total_pnl": 156.25,
    "total_pnl_pct": 1.56,
    "max_drawdown": -250.0,
    "max_drawdown_pct": -2.5,
    "sharpe_ratio": 1.2,
    "avg_holding_time": 4.5,
    "start_time": datetime.now(),
    "end_time": None
}


# ============================================================================
# 交易状态和操作
# ============================================================================

@router.get("/status", response_model=APIResponse)
async def get_trading_status():
    """获取交易状态。"""
    try:
        start_time = _trading_state["start_time"]
        uptime = None
        if start_time:
            uptime = (datetime.now() - start_time).total_seconds()

        status_data = TradingStatus(
            is_running=_trading_state["is_running"],
            start_time=start_time,
            uptime_seconds=uptime,
            cycle_count=_trading_state["cycle_count"],
            last_decision_time=_trading_state["last_decision_time"],
        )

        return APIResponse(
            success=True,
            message="获取交易状态成功",
            data=status_data.model_dump()
        )
    except Exception as e:
        logger.error(f"获取交易状态失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取交易状态失败: {str(e)}"
        )


@router.post("/start", response_model=APIResponse)
async def start_trading(request: StartTradingRequest):
    """启动交易。"""
    try:
        if _trading_state["is_running"]:
            return APIResponse(
                success=False,
                message="交易已在运行中"
            )

        # 更新状态
        _trading_state["is_running"] = True
        _trading_state["start_time"] = datetime.now()
        _trading_state["cycle_count"] = 0

        logger.info(f"启动交易: trader_id={request.trader_id}")

        # TODO: 实际启动交易循环
        # await trading_engine.start(trader_id=request.trader_id, config=request.config)

        return APIResponse(
            success=True,
            message="交易启动成功",
            data={
                "start_time": _trading_state["start_time"],
                "trader_id": request.trader_id
            }
        )
    except Exception as e:
        logger.error(f"启动交易失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"启动交易失败: {str(e)}"
        )


@router.post("/stop", response_model=APIResponse)
async def stop_trading():
    """停止交易。"""
    try:
        if not _trading_state["is_running"]:
            return APIResponse(
                success=False,
                message="交易未在运行"
            )

        # 更新状态
        _trading_state["is_running"] = False

        logger.info("停止交易")

        # TODO: 实际停止交易循环
        # await trading_engine.stop()

        return APIResponse(
            success=True,
            message="交易停止成功",
            data={
                "stop_time": datetime.now(),
                "cycle_count": _trading_state["cycle_count"]
            }
        )
    except Exception as e:
        logger.error(f"停止交易失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"停止交易失败: {str(e)}"
        )


# ============================================================================
# 持仓和余额
# ============================================================================

@router.get("/positions", response_model=APIResponse)
async def get_positions(
    trader_id: Optional[str] = None,
    current_user: UserDep = None,
    db: AsyncSession = Depends(get_db)
):
    """获取当前用户的交易员持仓列表。"""
    try:
        # 如果提供了trader_id，从交易所获取真实持仓
        if trader_id:
            trader = await crud.get_trader(db, trader_id, current_user.id)

            if not trader or not trader.exchange:
                return APIResponse(
                    success=False,
                    message=f"交易员不存在或未配置交易所: {trader_id}"
                )

            # 从交易所获取真实持仓数据
            try:
                from app.exchanges.connection_pool import get_connection_pool
                import asyncio

                # 准备交易所配置
                if trader.exchange.type == "hyperliquid":
                    config = {
                        "private_key": trader.exchange.secret_key,
                        "testnet": trader.exchange.testnet
                    }
                else:
                    # 其他交易所类型的配置
                    config = {
                        "api_key": trader.exchange.api_key,
                        "secret_key": trader.exchange.secret_key,
                        "testnet": trader.exchange.testnet
                    }

                # 使用连接池获取或创建交易所实例
                pool = get_connection_pool()
                exchange = await pool.get_or_create(trader_id, trader.exchange.type, config)

                # 查询持仓，带重试机制
                max_retries = 2
                positions_data = []

                for attempt in range(max_retries):
                    try:
                        positions_data = await exchange.get_positions()
                        pool.update_last_used(trader_id)
                        break  # 成功则退出重试循环
                    except Exception as e:
                        logger.warning(f"获取持仓失败 (尝试 {attempt + 1}/{max_retries}): {e}")
                        if attempt < max_retries - 1:
                            await asyncio.sleep(1)  # 等待1秒后重试
                            # 刷新连接
                            await pool.refresh(trader_id)
                        else:
                            raise  # 最后一次尝试失败则抛出异常

                # 使用统一的格式化函数
                positions = [format_position_data(pos) for pos in positions_data]

                return APIResponse(
                    success=True,
                    message=f"获取持仓成功，共{len(positions)}个",
                    data={
                        "positions": positions,
                        "count": len(positions)
                    }
                )

            except Exception as e:
                logger.error(f"从交易所获取持仓失败: {e}")
                # 如果交易所查询失败，返回空列表
                return APIResponse(
                    success=True,
                    message="交易所连接失败，返回空持仓列表",
                    data={
                        "positions": [],
                        "count": 0
                    }
                )
        else:
            # 没有提供trader_id，返回空列表
            return APIResponse(
                success=True,
                message=f"获取持仓成功，共0个",
                data={
                    "positions": [],
                    "count": 0
                }
            )
    except Exception as e:
        logger.error(f"获取持仓失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取持仓失败: {str(e)}"
        )


@router.get("/balance", response_model=APIResponse)
async def get_balance(
    trader_id: Optional[str] = None,
    current_user: UserDep = None,
    db: AsyncSession = Depends(get_db),
    force_refresh: bool = Query(False, description="强制刷新缓存")
):
    """获取当前用户的交易员余额信息（支持缓存）。"""
    try:
        # 如果提供了trader_id，从数据库获取交易员的交易所配置
        if trader_id:
            trader = await crud.get_trader(db, trader_id, current_user.id)

            if not trader or not trader.exchange:
                return APIResponse(
                    success=False,
                    message=f"交易员不存在或未配置交易所: {trader_id}"
                )

            # 从交易所获取真实余额
            try:
                from app.exchanges.connection_pool import get_connection_pool

                # 准备交易所配置
                if trader.exchange.type == "hyperliquid":
                    config = {
                        "private_key": trader.exchange.secret_key,
                        "testnet": trader.exchange.testnet
                    }
                else:
                    # 其他交易所类型的配置
                    config = {
                        "api_key": trader.exchange.api_key,
                        "secret_key": trader.exchange.secret_key,
                        "testnet": trader.exchange.testnet
                    }

                # 使用连接池获取或创建交易所实例
                pool = get_connection_pool()
                exchange = await pool.get_or_create(trader_id, trader.exchange.type, config)

                # 定义获取余额的函数
                async def fetch_balance():
                    balance_info = await exchange.get_balance()
                    pool.update_last_used(trader_id)
                    return balance_info

                # 使用缓存或直接获取
                if _balance_cache:
                    balance_info = await _balance_cache.get_or_fetch(
                        trader_id,
                        fetch_balance,
                        force_refresh=force_refresh
                    )
                else:
                    balance_info = await fetch_balance()

                # 转换为响应格式
                balance = {
                    "total_equity": balance_info.total_wallet_balance if hasattr(balance_info, 'total_wallet_balance') else trader.initial_balance,
                    "available_balance": balance_info.withdrawable if hasattr(balance_info, 'withdrawable') else trader.initial_balance,
                    "total_pnl": 0.0,  # TODO: 从历史记录计算
                    "total_pnl_pct": 0.0,  # TODO: 从历史记录计算
                    "margin_used": balance_info.total_margin_used if hasattr(balance_info, 'total_margin_used') else 0.0,
                    "margin_used_pct": 0.0,  # TODO: 计算
                    "position_count": 0  # TODO: 从positions获取
                }

                return APIResponse(
                    success=True,
                    message="获取余额成功",
                    data=balance
                )

            except Exception as e:
                logger.error(f"从交易所获取余额失败: {e}")
                # 如果交易所查询失败，返回初始余额
                balance = {
                    "total_equity": trader.initial_balance,
                    "available_balance": trader.initial_balance,
                    "total_pnl": 0.0,
                    "total_pnl_pct": 0.0,
                    "margin_used": 0.0,
                    "margin_used_pct": 0.0,
                    "position_count": 0
                }
                return APIResponse(
                    success=True,
                    message="交易所连接失败，显示初始余额",
                    data=balance
                )
        else:
            # 没有提供trader_id，返回默认余额
            balance = {
                "total_equity": 0.0,
                "available_balance": 0.0,
                "total_pnl": 0.0,
                "total_pnl_pct": 0.0,
                "margin_used": 0.0,
                "margin_used_pct": 0.0,
                "position_count": 0
            }

            return APIResponse(
                success=True,
                message="获取余额成功",
                data=balance
            )
    except Exception as e:
        logger.error(f"获取余额失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取余额失败: {str(e)}"
        )


# ============================================================================
# 交易员管理
# ============================================================================

@router.get("/traders", response_model=APIResponse)
async def get_traders(
    current_user: UserDep = None,
    db: AsyncSession = Depends(get_db)
):
    """获取当前用户的交易员列表。"""
    try:
        # 从数据库获取当前用户的交易员
        traders = await crud.get_user_traders(db, current_user.id)

        # 获取所有AI模型以查询provider
        from app.models.database import AIModel, PerformanceSnapshot
        from sqlalchemy import select

        ai_models_result = await db.execute(select(AIModel))
        ai_models = {m.id: m for m in ai_models_result.scalars().all()}

        # 转换为字典列表
        trader_dicts = []
        for t in traders:
            # 从AI模型获取provider
            ai_model = ai_models.get(t.ai_model_id)
            ai_provider = getattr(ai_model, 'provider', 'Unknown') if ai_model else 'Unknown'

            # 从最新的 PerformanceSnapshot 获取实际数据
            snapshot_result = await db.execute(
                select(PerformanceSnapshot)
                .where(PerformanceSnapshot.trader_id == t.id)
                .order_by(PerformanceSnapshot.snapshot_time.desc())
                .limit(1)
            )
            latest_snapshot = snapshot_result.scalar_one_or_none()

            if latest_snapshot:
                account_equity = latest_snapshot.total_equity
                total_pnl = latest_snapshot.total_pnl
                total_pnl_pct = (total_pnl / t.initial_balance * 100) if t.initial_balance > 0 else 0.0
            else:
                account_equity = t.initial_balance
                total_pnl = 0.0
                total_pnl_pct = 0.0

            trader_dicts.append({
                "id": t.id,
                "name": t.name,
                "ai_model_id": t.ai_model_id,
                "exchange_id": t.exchange_id,
                "initial_balance": t.initial_balance,
                "scan_interval_minutes": t.scan_interval_minutes,
                "is_running": t.is_running,
                "account_equity": account_equity,
                "total_pnl": total_pnl,
                "total_pnl_pct": total_pnl_pct,
                "cycle_count": 0,  # TODO: 从决策记录统计
                "ai_provider": ai_provider,
                "created_at": t.created_at.isoformat() if t.created_at else None,
                "updated_at": t.updated_at.isoformat() if t.updated_at else None
            })

        return APIResponse(
            success=True,
            message=f"获取交易员列表成功，共{len(trader_dicts)}个",
            data={
                "traders": trader_dicts,
                "count": len(trader_dicts)
            }
        )
    except Exception as e:
        logger.error(f"获取交易员列表失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取交易员列表失败: {str(e)}"
        )


@router.post("/traders", response_model=APIResponse)
async def create_trader(request: CreateTraderRequest):
    """创建新交易员。"""
    try:
        # 生成新ID
        new_id = f"trader_{len(_traders) + 1:03d}"

        # 创建交易员
        new_trader = TraderInfo(
            id=new_id,
            name=request.name,
            status="active",
            config=request.config or {},
            created_at=datetime.now(),
            updated_at=None,
        )

        _traders.append(new_trader.model_dump())

        logger.info(f"创建交易员: {new_id} - {request.name}")

        return APIResponse(
            success=True,
            message="创建交易员成功",
            data=new_trader.model_dump()
        )
    except Exception as e:
        logger.error(f"创建交易员失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"创建交易员失败: {str(e)}"
        )


@router.delete("/traders/{trader_id}", response_model=APIResponse)
async def delete_trader(trader_id: str):
    """删除交易员。"""
    try:
        # 查找交易员
        trader_index = None
        for i, trader in enumerate(_traders):
            if trader["id"] == trader_id:
                trader_index = i
                break

        if trader_index is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"交易员不存在: {trader_id}"
            )

        # 删除交易员
        deleted_trader = _traders.pop(trader_index)

        logger.info(f"删除交易员: {trader_id}")

        return APIResponse(
            success=True,
            message="删除交易员成功",
            data={"deleted_trader_id": trader_id}
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除交易员失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"删除交易员失败: {str(e)}"
        )


# ============================================================================
# 新增：特定交易员的端点
# ============================================================================

@router.get("/status/{trader_id}", response_model=APIResponse)
async def get_trader_status(
    trader_id: str,
    current_user: UserDep = None,
    db: AsyncSession = Depends(get_db),
    force_refresh: bool = Query(False, description="强制刷新缓存")
):
    """获取特定交易员的状态（支持缓存）。"""
    try:
        # 从数据库获取交易员
        trader = await crud.get_trader(db, trader_id, current_user.id)

        if not trader or not trader.exchange:
            # 交易员不存在，返回默认状态
            default_status = {
                "total_equity": 0.0,
                "available_balance": 0.0,
                "total_unrealized_pnl": 0.0,
                "margin_used_pct": 0.0,
                "position_count": 0,
                "cycle_count": 0,
                "is_running": False,
                "last_update": datetime.now().isoformat(),
                "account_state": {
                    "total_equity": 0.0,
                    "available_balance": 0.0,
                    "margin_used": 0.0,
                    "unrealized_pnl": 0.0,
                    "position_count": 0,
                    "timestamp": datetime.now().isoformat()
                }
            }
            return APIResponse(
                success=True,
                message=f"交易员不存在，返回默认状态: {trader_id}",
                data=default_status
            )

        # 从交易所获取真实余额
        try:
            from app.exchanges.connection_pool import get_connection_pool

            # 准备交易所配置
            if trader.exchange.type == "hyperliquid":
                config = {
                    "private_key": trader.exchange.secret_key,
                    "testnet": trader.exchange.testnet
                }
            else:
                config = {
                    "api_key": trader.exchange.api_key,
                    "secret_key": trader.exchange.secret_key,
                    "testnet": trader.exchange.testnet
                }

            # 使用连接池获取或创建交易所实例
            pool = get_connection_pool()
            exchange = await pool.get_or_create(trader_id, trader.exchange.type, config)

            # 定义获取余额和持仓的函数
            async def fetch_balance_and_positions():
                balance_info = await exchange.get_balance()
                positions = await exchange.get_positions()
                pool.update_last_used(trader_id)
                return balance_info, positions

            # 检查是否使用缓存
            was_cached = False
            cache_expires_at = None

            # 使用缓存或直接获取
            if _balance_cache:
                # 先检查是否有有效缓存
                cached_data = _balance_cache.get(trader_id)
                was_cached = cached_data is not None

                balance_info, positions = await _balance_cache.get_or_fetch(
                    trader_id,
                    fetch_balance_and_positions,
                    force_refresh=force_refresh
                )

                # 计算缓存过期时间
                if was_cached and not force_refresh:
                    import time
                    cache_entry = _balance_cache._cache.get(trader_id)
                    if cache_entry:
                        expires_timestamp = cache_entry.timestamp + _balance_cache.ttl_seconds
                        cache_expires_at = datetime.fromtimestamp(expires_timestamp).isoformat()
                        remaining_seconds = int(expires_timestamp - time.time())
                        logger.info(f"返回缓存数据: {trader_id}, 剩余 {remaining_seconds} 秒")
                else:
                    logger.info(f"返回新数据: {trader_id}")
            else:
                balance_info, positions = await fetch_balance_and_positions()

            position_count = len(positions)

            # 构造完整的系统状态（包含account_state）
            status_data = {
                "total_equity": balance_info.total_wallet_balance if hasattr(balance_info, 'total_wallet_balance') else trader.initial_balance,
                "available_balance": balance_info.withdrawable if hasattr(balance_info, 'withdrawable') else trader.initial_balance,
                "total_unrealized_pnl": balance_info.total_unrealized_profit if hasattr(balance_info, 'total_unrealized_profit') else 0.0,
                "margin_used_pct": 0.0,  # TODO: 计算
                "position_count": position_count,
                "cycle_count": 0,  # TODO: 从决策记录统计
                "is_running": trader.is_running,
                "last_update": datetime.now().isoformat(),
                "account_state": {
                    "total_equity": balance_info.total_wallet_balance if hasattr(balance_info, 'total_wallet_balance') else trader.initial_balance,
                    "available_balance": balance_info.withdrawable if hasattr(balance_info, 'withdrawable') else trader.initial_balance,
                    "margin_used": balance_info.total_margin_used if hasattr(balance_info, 'total_margin_used') else 0.0,
                    "unrealized_pnl": balance_info.total_unrealized_profit if hasattr(balance_info, 'total_unrealized_profit') else 0.0,
                    "position_count": position_count,
                    "timestamp": datetime.now().isoformat()
                },
                # 添加缓存状态信息
                "cached": was_cached,
                "cache_expires_at": cache_expires_at,
                "cache_ttl_seconds": settings.API_CACHE_TTL_SECONDS if _balance_cache else None
            }

            return APIResponse(
                success=True,
                message=f"获取交易员状态成功: {trader.name}",
                data=status_data
            )

        except Exception as e:
            logger.error(f"从交易所获取状态失败: {e}")
            # 如果交易所查询失败，返回初始余额
            status_data = {
                "total_equity": trader.initial_balance,
                "available_balance": trader.initial_balance,
                "total_unrealized_pnl": 0.0,
                "margin_used_pct": 0.0,
                "position_count": 0,
                "cycle_count": 0,
                "is_running": trader.is_running,
                "last_update": datetime.now().isoformat(),
                "account_state": {
                    "total_equity": trader.initial_balance,
                    "available_balance": trader.initial_balance,
                    "margin_used": 0.0,
                    "unrealized_pnl": 0.0,
                    "position_count": 0,
                    "timestamp": datetime.now().isoformat()
                }
            }
            return APIResponse(
                success=True,
                message="交易所连接失败，显示初始状态",
                data=status_data
            )
    except Exception as e:
        logger.error(f"获取交易员状态失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取交易员状态失败: {str(e)}"
        )


@router.get("/positions/{trader_id}", response_model=APIResponse)
async def get_trader_positions(
    trader_id: str,
    current_user: UserDep = None,
    db: AsyncSession = Depends(get_db),
    force_refresh: bool = Query(False, description="强制刷新缓存")
):
    """获取当前用户特定交易员的持仓列表（支持缓存）。"""
    try:
        # 验证交易员是否属于当前用户
        trader = await crud.get_trader(db, trader_id, current_user.id)

        if not trader:
            # 交易员不存在或不属于当前用户，返回空持仓
            return APIResponse(
                success=True,
                message=f"交易员不存在或无权访问: {trader_id}",
                data={
                    "positions": [],
                    "count": 0
                }
            )

        # 从交易所获取真实持仓数据
        try:
            from app.exchanges.connection_pool import get_connection_pool
            import asyncio

            # 准备交易所配置
            if trader.exchange.type == "hyperliquid":
                config = {
                    "private_key": trader.exchange.secret_key,
                    "testnet": trader.exchange.testnet
                }
            else:
                # 其他交易所类型的配置
                config = {
                    "api_key": trader.exchange.api_key,
                    "secret_key": trader.exchange.secret_key,
                    "testnet": trader.exchange.testnet
                }

            # 使用连接池获取或创建交易所实例
            pool = get_connection_pool()
            exchange = await pool.get_or_create(trader_id, trader.exchange.type, config)

            # 定义获取持仓的函数（带重试）
            async def fetch_positions():
                max_retries = 2
                positions_data = []

                for attempt in range(max_retries):
                    try:
                        positions_data = await exchange.get_positions()
                        pool.update_last_used(trader_id)
                        break  # 成功则退出重试循环
                    except Exception as e:
                        logger.warning(f"获取持仓失败 (尝试 {attempt + 1}/{max_retries}): {e}")
                        if attempt < max_retries - 1:
                            await asyncio.sleep(1)  # 等待1秒后重试
                            # 刷新连接
                            await pool.refresh(trader_id)
                        else:
                            # 最后一次尝试失败，记录日志但继续返回空列表
                            logger.error(f"获取持仓最终失败: {e}")
                            positions_data = []  # 确保返回空列表

                return positions_data

            # 使用缓存或直接获取
            if _positions_cache:
                positions_data = await _positions_cache.get_or_fetch(
                    trader_id,
                    fetch_positions,
                    force_refresh=force_refresh
                )
            else:
                positions_data = await fetch_positions()

            # 使用统一的格式化函数处理持仓数据
            positions = [format_position_data(pos) for pos in positions_data]

            return APIResponse(
                success=True,
                message=f"获取持仓成功，共{len(positions)}个",
                data={
                    "positions": positions,
                    "count": len(positions)
                }
            )

        except Exception as e:
            logger.error(f"从交易所获取持仓失败: {e}")
            # 如果交易所查询失败，返回空列表
            return APIResponse(
                success=True,
                message="交易所连接失败，返回空持仓列表",
                data={
                    "positions": [],
                    "count": 0
                }
            )
    except Exception as e:
        logger.error(f"获取持仓失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取持仓失败: {str(e)}"
        )


@router.get("/decisions/{trader_id}", response_model=APIResponse)
async def get_trader_decisions(
    trader_id: str,
    limit: int = Query(10, ge=1, le=100, description="返回数量限制"),
    current_user: UserDep = None,
    db: AsyncSession = Depends(get_db)
):
    """获取当前用户特定交易员的决策历史。"""
    try:
        # 验证交易员是否属于当前用户
        trader = await crud.get_trader(db, trader_id, current_user.id)

        if not trader:
            # 交易员不存在或不属于当前用户，返回空决策列表
            return APIResponse(
                success=True,
                message=f"交易员不存在或无权访问: {trader_id}",
                data={
                    "decisions": [],
                    "count": 0
                }
            )

        # 从数据库获取决策历史
        result = await db.execute(
            select(Decision)
            .where(Decision.trader_id == trader_id)
            .order_by(desc(Decision.timestamp))
            .limit(limit)
        )
        decision_records = result.scalars().all()

        # 转换为响应格式
        decisions = []
        for record in decision_records:
            try:
                decisions_list = json.loads(record.decisions)
            except:
                decisions_list = []

            decision_dict = {
                "timestamp": record.timestamp.isoformat(),
                "cycle_number": record.cycle_number,
                "decisions": decisions_list,
                "raw_response": record.raw_response or "",
                "executed_count": record.executed_count,
                "status": record.status,
                "error_message": record.error_message
            }
            decisions.append(decision_dict)

        return APIResponse(
            success=True,
            message=f"获取决策历史成功，共{len(decisions)}条",
            data={
                "decisions": decisions,
                "count": len(decisions)
            }
        )
    except Exception as e:
        logger.error(f"获取决策历史失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取决策历史失败: {str(e)}"
        )


@router.get("/equity-history/{trader_id}", response_model=APIResponse)
async def get_trader_equity_history(
    trader_id: str,
    current_user: UserDep = None,
    db: AsyncSession = Depends(get_db)
):
    """获取当前用户特定交易员的收益曲线数据。"""
    try:
        # 验证交易员是否属于当前用户
        trader = await crud.get_trader(db, trader_id, current_user.id)

        if not trader:
            # 交易员不存在或不属于当前用户，返回空历史
            return APIResponse(
                success=True,
                message=f"交易员不存在或无权访问: {trader_id}",
                data={
                    "history": [],
                    "count": 0
                }
            )

        # 从数据库获取快照数据(最近10天,每6小时一个点)
        from app.models.database import PerformanceSnapshot
        from sqlalchemy import select
        from datetime import datetime, timedelta

        # 计算10天前的时间
        ten_days_ago = datetime.utcnow() - timedelta(days=10)

        # 获取最近10天的所有快照
        result = await db.execute(
            select(
                PerformanceSnapshot.snapshot_time,
                PerformanceSnapshot.total_pnl,
            )
            .where(
                PerformanceSnapshot.trader_id == trader_id,
                PerformanceSnapshot.snapshot_time >= ten_days_ago
            )
            .order_by(PerformanceSnapshot.snapshot_time.asc())
        )
        all_snapshots = result.all()

        # 每6小时采样一次
        sampled_snapshots = []
        last_sample_time = None

        for snapshot in all_snapshots:
            # 如果是第一个,或者距离上次采样超过6小时(21600秒)
            if last_sample_time is None or (snapshot.snapshot_time - last_sample_time).total_seconds() >= 6 * 3600:
                sampled_snapshots.append(snapshot)
                last_sample_time = snapshot.snapshot_time

        # 确保最新记录被包含(如果距离上次采样不足6小时)
        if all_snapshots and (sampled_snapshots[-1] != all_snapshots[-1] if sampled_snapshots else True):
            if sampled_snapshots:
                sampled_snapshots[-1] = all_snapshots[-1]
            elif all_snapshots:
                sampled_snapshots = [all_snapshots[-1]]

        history = [
            {
                "timestamp": snapshot.snapshot_time.isoformat(),
                "equity": snapshot.total_pnl,  # 显示总盈亏
            }
            for snapshot in sampled_snapshots
        ]

        return APIResponse(
            success=True,
            message=f"获取收益历史成功，共{len(history)}条",
            data={
                "history": history,
                "count": len(history)
            }
        )
    except Exception as e:
        logger.error(f"获取收益历史失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取收益历史失败: {str(e)}"
        )


@router.get("/performance/{trader_id}", response_model=APIResponse)
async def get_trader_performance(
    trader_id: str,
    current_user: UserDep = None,
    db: AsyncSession = Depends(get_db)
):
    """获取当前用户特定交易员的性能指标。"""
    try:
        # 验证交易员是否属于当前用户
        trader = await crud.get_trader(db, trader_id, current_user.id)

        if not trader:
            # 交易员不存在或不属于当前用户，返回默认性能指标
            default_performance = {
                "total_trades": 0,
                "winning_trades": 0,
                "losing_trades": 0,
                "win_rate": 0.0,
                "avg_win": 0.0,
                "avg_loss": 0.0,
                "profit_factor": 0.0,
                "max_drawdown": 0.0,
                "max_drawdown_pct": 0.0,
                "sharpe_ratio": 0.0,
                "expectancy": 0.0,
                "best_trade": 0.0,
                "worst_trade": 0.0
            }
            return APIResponse(
                success=True,
                message=f"交易员不存在或无权访问: {trader_id}",
                data=default_performance
            )

        # TODO: 从数据库计算实际性能指标
        # 目前返回默认值
        performance = {
            "total_trades": 0,
            "winning_trades": 0,
            "losing_trades": 0,
            "win_rate": 0.0,
            "avg_win": 0.0,
            "avg_loss": 0.0,
            "profit_factor": 0.0,
            "max_drawdown": 0.0,
            "max_drawdown_pct": 0.0,
            "sharpe_ratio": 0.0,
            "expectancy": 0.0,
            "best_trade": 0.0,
            "worst_trade": 0.0
        }

        return APIResponse(
            success=True,
            message="获取性能指标成功",
            data=performance
        )
    except Exception as e:
        logger.error(f"获取性能指标失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取性能指标失败: {str(e)}"
        )


@router.post("/start/{trader_id}", response_model=APIResponse)
async def start_trader_by_id(
    trader_id: str,
    current_user: UserDep = None,
    db: AsyncSession = Depends(get_db)
):
    """启动特定交易员。"""
    try:
        # 1. 从数据库获取交易员（包含关联数据）
        result = await db.execute(
            select(TraderModel)
            .options(
                selectinload(TraderModel.ai_model),
                selectinload(TraderModel.exchange),
                selectinload(TraderModel.user)
            )
            .where(TraderModel.id == trader_id, TraderModel.user_id == current_user.id)
        )
        trader = result.scalar_one_or_none()

        if not trader:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"交易员不存在: {trader_id}"
            )

        # 2. 检查交易员是否已在运行
        if trader.is_running:
            return APIResponse(
                success=False,
                message="交易员已在运行中"
            )

        # 3. 准备配置
        ai_api_key = trader.ai_model.api_key

        if trader.exchange.type == "hyperliquid":
            exchange_config = {
                "private_key": trader.exchange.secret_key,  # Hyperliquid SDK 需要私钥
                "testnet": trader.exchange.testnet
            }
        else:
            exchange_config = {
                "api_key": trader.exchange.api_key,
                "secret_key": trader.exchange.secret_key,
                "testnet": trader.exchange.testnet
            }

        # 4. 启动后台交易循环
        # ==================== 重要说明 ====================
        # API层使用 TraderWorkerManager (app/services/trader_worker.py)
        # 而不是 TraderManager (app/core/trader_manager.py)
        # 两者是不同的管理器,用于不同的场景
        # ================================================
        from app.services.trader_worker import get_worker_manager
        from app.tasks.scheduler import get_task_scheduler
        from app.exchanges.factory import ExchangeFactory

        logger.info("准备启动后台任务...")
        worker_manager = get_worker_manager()
        worker_manager.set_db_factory(get_db)  # 用于后台任务保存决策

        await worker_manager.start_trader(
            trader_model=trader,
            ai_api_key=ai_api_key,
            exchange_config=exchange_config,
            db=db  # 传入当前数据库会话用于初始化
        )

        # 4.5. 初始化任务调度器
        scheduler = get_task_scheduler()

        # 4.6. 注册追踪止损管理器（如果启用）
        if settings.ENABLE_TRAILING_STOP_LOSS and trader.exchange.type.lower() == "hyperliquid":
            try:
                from app.services.trailing_stop_loss_manager import get_trailing_stop_manager

                trailing_stop_manager = get_trailing_stop_manager()

                # 从数据库获取交易所配置并注册
                exchange_data = await trailing_stop_manager.get_trader_exchange_from_db(
                    trader_id=trader_id,
                    user_id=current_user.id
                )

                if exchange_data:
                    exchange, exchange_id, user_id = exchange_data
                    await trailing_stop_manager.register_trader_exchange(
                        trader_id=trader_id,
                        exchange=exchange,
                        exchange_id=exchange_id,
                        user_id=user_id
                    )
                    logger.info(f"✅ 已注册交易器 {trader_id} 到追踪止损管理器")
                else:
                    logger.warning(f"⚠️ 交易器 {trader_id} 未配置 Hyperliquid 交易所，跳过追踪止损注册")

            except Exception as e:
                logger.error(f"❌ 注册追踪止损失败: {e}", exc_info=True)
        elif settings.ENABLE_TRAILING_STOP_LOSS:
            logger.info(f"ℹ️ 交易器 {trader_id} 非 Hyperliquid 交易所，不支持追踪止损")
        else:
            logger.info(f"⏸️ 追踪止损功能未启用（ENABLE_TRAILING_STOP_LOSS=false）")

        # 4.7. 启动性能快照任务
        # 注意: 使用 worker_manager._traders 而不是 TraderManager.traders
        logger.info(f"🔍 检查worker_manager: trader_id={trader_id}, in traders={trader_id in worker_manager._traders}")

        if trader_id in worker_manager._traders:
            executor = worker_manager._traders[trader_id].executor
            logger.info(f"🔍 找到executor: {executor is not None}")
            if executor:
                scheduler.add_performance_snapshot_task(
                    trader_id=trader_id,
                    executor=executor,
                    interval_seconds=600  # 10分钟
                )
                logger.info(f"✅ 启动性能快照任务: {trader_id}")
            else:
                logger.warning(f"⚠️ executor为None，无法启动性能快照任务")
        else:
            logger.warning(f"⚠️ trader_id不在worker_manager._traders中，无法启动性能快照任务")

        # 4.7. 启动 Hyperliquid 交易同步任务（如果使用 Hyperliquid 交易所）
        # 注意：自动同步任务已禁用，改为手动触发
        # 原因：交易记录已在执行引擎中实时记录，无需定时同步
        # 如需同步历史数据，请使用 /api/trades/sync/full-history API 端点
        if trader.exchange.type.lower() == "hyperliquid":
            try:
                # 直接使用 trader 关联的交易所配置
                private_key = trader.exchange.secret_key
                if not private_key:
                    logger.warning(f"⚠️ Trader {trader_id} 的 Hyperliquid 配置缺少私钥，跳过交易同步任务")
                else:
                    # 自动同步任务已禁用，改为手动触发
                    # sync_job_id = scheduler.add_hyperliquid_trade_sync_task(
                    #     user_id=current_user.id,
                    #     trader_id=trader_id,
                    #     private_key=private_key,
                    #     interval_minutes=10,  # 每10分钟同步一次
                    #     testnet=trader.exchange.testnet or False
                    # )
                    logger.info(f"ℹ️ Trader {trader_id} 交易同步改为手动触发模式")
                    logger.info(f"ℹ️ 使用 POST /api/trades/sync/full-history 手动同步历史数据")
            except Exception as e:
                logger.error(f"❌ Hyperliquid 交易同步任务配置失败: {trader_id}, {e}")

        # 5. 更新数据库状态
        await crud.update_trader_running_status(db, trader_id, True)

        logger.info(f"交易员启动成功: {trader_id} - {trader.name}")

        return APIResponse(
            success=True,
            message=f"交易员启动成功: {trader.name}",
            data={
                "trader_id": trader_id,
                "trader_name": trader.name,
                "start_time": datetime.now().isoformat(),
                "scan_interval_minutes": trader.scan_interval_minutes
            }
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"启动交易员失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"启动交易员失败: {str(e)}"
        )


@router.post("/stop/{trader_id}", response_model=APIResponse)
async def stop_trader_by_id(
    trader_id: str,
    current_user: UserDep = None,
    db: AsyncSession = Depends(get_db)
):
    """停止特定交易员。"""
    try:
        # 1. 从数据库获取交易员
        trader = await crud.get_trader(db, trader_id, current_user.id)

        if not trader:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"交易员不存在: {trader_id}"
            )

        # 2. 检查交易员是否在运行
        if not trader.is_running:
            return APIResponse(
                success=False,
                message="交易员未在运行"
            )

        # 3. 停止后台交易循环
        from app.services.trader_worker import get_worker_manager
        from app.tasks.scheduler import get_task_scheduler

        worker_manager = get_worker_manager()

        if worker_manager.is_running(trader_id):
            await worker_manager.stop_trader(trader_id)
            logger.info(f"后台交易循环已停止: {trader_id}")

        # 3.5. 移除 Hyperliquid 交易同步任务（如果存在）
        scheduler = get_task_scheduler()
        sync_job_id = f"hl_trade_sync_{trader_id}"
        if scheduler.remove_job(sync_job_id):
            logger.info(f"✅ 移除 Hyperliquid 交易同步任务: {trader_id}")

        # 3.6. 注销追踪止损管理器（如果启用）
        if settings.ENABLE_TRAILING_STOP_LOSS:
            try:
                from app.services.trailing_stop_loss_manager import get_trailing_stop_manager

                trailing_stop_manager = get_trailing_stop_manager()
                await trailing_stop_manager.unregister_trader_exchange(trader_id)
                logger.info(f"✅ 已从追踪止损管理器注销交易器 {trader_id}")

            except Exception as e:
                logger.error(f"❌ 注销追踪止损失败: {e}", exc_info=True)

        # 4. 更新数据库状态
        await crud.update_trader_running_status(db, trader_id, False)

        logger.info(f"交易员停止成功: {trader_id} - {trader.name}")

        return APIResponse(
            success=True,
            message=f"交易员停止成功: {trader.name}",
            data={
                "trader_id": trader_id,
                "trader_name": trader.name,
                "stop_time": datetime.now().isoformat()
            }
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"停止交易员失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"停止交易员失败: {str(e)}"
        )


@router.post("/execute/{trader_id}", response_model=APIResponse)
async def execute_trader_cycle(trader_id: str):
    """执行特定交易员的一个交易周期。"""
    try:
        # 验证交易员是否存在
        trader_exists = any(t["id"] == trader_id for t in _traders)

        if not trader_exists:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"交易员不存在: {trader_id}"
            )

        # 增加周期计数
        _trading_state["cycle_count"] += 1
        _trading_state["last_decision_time"] = datetime.now()

        logger.info(f"执行交易周期: {trader_id}, 周期数: {_trading_state['cycle_count']}")

        # TODO: 实际执行交易逻辑
        # result = await trader_manager.execute_cycle(trader_id)

        # 交易执行完成后，清除缓存以获取最新数据
        if _balance_cache:
            _balance_cache.invalidate(trader_id)
        if _positions_cache:
            _positions_cache.invalidate(trader_id)
        logger.info(f"交易执行完成，已清除缓存: {trader_id}")

        return APIResponse(
            success=True,
            message=f"交易周期执行成功: {trader_id}",
            data={
                "trader_id": trader_id,
                "cycle_count": _trading_state["cycle_count"],
                "decision_time": _trading_state["last_decision_time"]
            }
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"执行交易周期失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"执行交易周期失败: {str(e)}"
        )


# ===========================================================================
# 缓存管理API
# ===========================================================================

@router.get("/cache/stats", response_model=APIResponse)
async def get_cache_stats(current_user: UserDep = None):
    """获取缓存统计信息（需要认证）。"""
    try:
        if not _balance_cache or not _positions_cache:
            return APIResponse(
                success=True,
                message="缓存未启用",
                data={"enabled": False}
            )

        stats = {
            "enabled": True,
            "balance_cache": _balance_cache.get_stats(),
            "positions_cache": _positions_cache.get_stats()
        }

        return APIResponse(
            success=True,
            message="获取缓存统计成功",
            data=stats
        )
    except Exception as e:
        logger.error(f"获取缓存统计失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取缓存统计失败: {str(e)}"
        )


@router.post("/cache/invalidate/{trader_id}", response_model=APIResponse)
async def invalidate_trader_cache(
    trader_id: str,
    current_user: UserDep = None
):
    """手动清除指定 trader 的缓存（需要认证）。

    用途:
    - 用户手动刷新时调用
    - 交易执行后强制刷新数据
    """
    try:
        if not _balance_cache or not _positions_cache:
            return APIResponse(
                success=True,
                message="缓存未启用",
                data={"enabled": False}
            )

        balance_cleared = _balance_cache.invalidate(trader_id)
        positions_cleared = _positions_cache.invalidate(trader_id)

        return APIResponse(
            success=True,
            message=f"缓存清除成功: balance={balance_cleared}, positions={positions_cleared}",
            data={
                "trader_id": trader_id,
                "balance_cleared": balance_cleared,
                "positions_cleared": positions_cleared
            }
        )
    except Exception as e:
        logger.error(f"清除缓存失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"清除缓存失败: {str(e)}"
        )


@router.post("/cache/invalidate-all", response_model=APIResponse)
async def invalidate_all_cache(current_user: UserDep = None):
    """清除所有缓存（需要认证，仅管理员）。

    用途:
    - 系统维护时清空缓存
    - 数据一致性修复
    """
    try:
        # 检查是否为管理员
        if current_user and hasattr(current_user, 'is_admin') and current_user.is_admin:
            pass  # 管理员可以执行
        elif settings.ADMIN_MODE:
            pass  # 管理员模式下可以执行
        else:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="需要管理员权限"
            )

        if not _balance_cache or not _positions_cache:
            return APIResponse(
                success=True,
                message="缓存未启用",
                data={"enabled": False}
            )

        balance_count = _balance_cache.invalidate_all()
        positions_count = _positions_cache.invalidate_all()

        return APIResponse(
            success=True,
            message=f"已清除所有缓存: balance={balance_count}条, positions={positions_count}条",
            data={
                "balance_count": balance_count,
                "positions_count": positions_count
            }
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"清除所有缓存失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"清除所有缓存失败: {str(e)}"
        )


# ============================================================================
# 追踪止损管理API
# ============================================================================

@router.post("/admin/trailing-stop/update", response_model=APIResponse)
async def manual_trigger_trailing_stop(
    current_user: UserDep = None
):
    """手动触发追踪止损更新（需要管理员权限）。

    用途:
    - 测试追踪止损功能
    - 强制立即更新所有持仓的追踪止损
    """
    try:
        # 检查是否为管理员
        if current_user and hasattr(current_user, 'is_admin') and current_user.is_admin:
            pass  # 管理员可以执行
        elif settings.ADMIN_MODE:
            pass  # 管理员模式下可以执行
        else:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="需要管理员权限"
            )

        from app.services.trailing_stop_loss_manager import get_trailing_stop_manager

        manager = get_trailing_stop_manager()
        result = await manager.manual_trigger()

        logger.info(f"手动触发追踪止损更新: {result}")

        return APIResponse(
            success=True,
            message="手动触发完成",
            data=result
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"手动触发追踪止损失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"手动触发追踪止损失败: {str(e)}"
        )


@router.get("/admin/trailing-stop/status", response_model=APIResponse)
async def get_trailing_stop_status(
    current_user: UserDep = None
):
    """查询追踪止损运行状态（需要管理员权限）。

    返回:
    - is_running: 是否正在运行
    - last_update_time: 最后更新时间
    - stats: 执行统计
    - config: 配置参数
    """
    try:
        # 检查是否为管理员
        if current_user and hasattr(current_user, 'is_admin') and current_user.is_admin:
            pass  # 管理员可以执行
        elif settings.ADMIN_MODE:
            pass  # 管理员模式下可以执行
        else:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="需要管理员权限"
            )

        from app.services.trailing_stop_loss_manager import get_trailing_stop_manager

        manager = get_trailing_stop_manager()
        status = manager.get_status()

        return APIResponse(
            success=True,
            message="获取状态成功",
            data=status
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取追踪止损状态失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取追踪止损状态失败: {str(e)}"
        )


