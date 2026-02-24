"""交易数据同步 API 接口。

提供 Hyperliquid 交易数据同步的 RESTful API 端点。
"""

import logging
from datetime import datetime, timedelta
from typing import Optional, List

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas import APIResponse
from app.api.dependencies import get_current_user
from app.database import get_db
from app.models.database import User
from app.services.crud import get_hyperliquid_config_for_user, get_user_trades_with_filters
from app.tasks.scheduler import get_task_scheduler
from app.tasks.trade_sync_task import sync_hyperliquid_trades_task

router = APIRouter(prefix="/trades", tags=["trades"])
logger = logging.getLogger(__name__)


# ============================================================================
# 响应模型
# ============================================================================


class HistoricalPositionResponse(BaseModel):
    """历史仓位响应模型。"""
    id: str
    symbol: str
    side: str
    quantity: float
    leverage: int
    entry_price: float
    entry_time: datetime
    exit_price: float
    exit_time: datetime
    pnl: float
    pnl_pct: Optional[float]
    commission: float

    class Config:
        from_attributes = True


# ============================================================================
# 辅助函数
# ============================================================================


def calculate_time_range(time_range: str) -> tuple[datetime, datetime]:
    """计算时间范围的起止时间。

    Args:
        time_range: 时间范围 ("all"/"7d"/"30d")

    Returns:
        (start_time, end_time) 元组
    """
    end_time = datetime.now()
    if time_range == "7d":
        start_time = end_time - timedelta(days=7)
    elif time_range == "30d":
        start_time = end_time - timedelta(days=30)
    else:  # "all"
        start_time = datetime(2020, 1, 1)
    return start_time, end_time


@router.post("/sync/start")
async def start_trade_sync(
    trader_id: str,
    interval_minutes: int = 10,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """启动 Hyperliquid 交易数据同步定时任务。

    Args:
        trader_id: 交易器ID（用于关联交易记录）
        interval_minutes: 同步间隔（分钟），默认10分钟

    Returns:
        APIResponse: 包含任务ID的响应
    """
    # 1. 获取 Hyperliquid 配置
    config = await get_hyperliquid_config_for_user(db, current_user.id)
    if not config:
        raise HTTPException(
            status_code=400,
            detail="未配置 Hyperliquid 交易所，请在设置页面添加"
        )

    # 2. 注册定时任务
    # 注意：自动同步任务已禁用，改为手动触发
    # 原因：交易记录已在执行引擎中实时记录，无需定时同步
    # 如需同步历史数据，请使用 POST /api/trades/sync/full-history API 端点
    scheduler = get_task_scheduler()

    try:
        # 自动同步任务已禁用
        # job_id = scheduler.add_hyperliquid_trade_sync_task(
        #     user_id=current_user.id,
        #     trader_id=trader_id,
        #     private_key=config["private_key"],
        #     interval_minutes=interval_minutes,
        #     testnet=config["testnet"]
        # )

        logger.info("ℹ️ 交易同步改为手动触发模式")
        logger.info("ℹ️ 使用 POST /api/trades/sync/full-history 手动同步历史数据")

        return APIResponse(
            success=True,
            message="交易同步已改为手动触发模式，请使用 POST /api/trades/sync/full-history 进行手动同步",
            data={"mode": "manual", "endpoint": "/api/trades/sync/full-history"}
        )
    except Exception as e:
        logger.error(f"交易同步任务配置失败: {e}")
        raise HTTPException(status_code=500, detail=f"配置失败: {str(e)}")


@router.post("/sync/stop")
async def stop_trade_sync(
    trader_id: str,
    current_user: User = Depends(get_current_user)
):
    """停止交易数据同步定时任务。

    Args:
        trader_id: 交易器ID

    Returns:
        APIResponse: 停止确认
    """
    scheduler = get_task_scheduler()

    job_id = f"hl_trade_sync_{trader_id}"

    try:
        scheduler.remove_job(job_id)

        return APIResponse(
            success=True,
            message="交易同步任务已停止"
        )
    except Exception as e:
        logger.error(f"停止交易同步任务失败: {e}")
        raise HTTPException(status_code=500, detail=f"停止任务失败: {str(e)}")


@router.post("/sync/trigger")
async def trigger_trade_sync(
    trader_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """手动触发一次交易数据同步。

    Args:
        trader_id: 交易器ID

    Returns:
        APIResponse: 同步结果统计
    """
    # 1. 获取 Hyperliquid 配置
    config = await get_hyperliquid_config_for_user(db, current_user.id)
    if not config:
        raise HTTPException(
            status_code=400,
            detail="未配置 Hyperliquid 交易所，请在设置页面添加"
        )

    # 2. 执行同步任务
    try:
        result = await sync_hyperliquid_trades_task(
            user_id=current_user.id,
            trader_id=trader_id,
            private_key=config["private_key"],
            testnet=config["testnet"]
        )

        return APIResponse(
            success=True,
            message=f"同步完成: 新增 {result['new']} 条, 更新 {result['updated']} 条",
            data=result
        )
    except Exception as e:
        logger.error(f"手动触发同步失败: {e}")
        raise HTTPException(status_code=500, detail=f"同步失败: {str(e)}")


@router.get("/sync/status")
async def get_sync_status(
    trader_id: str,
    current_user: User = Depends(get_current_user)
):
    """获取交易同步任务状态。

    Args:
        trader_id: 交易器ID

    Returns:
        APIResponse: 任务状态信息
    """
    scheduler = get_task_scheduler()
    job_id = f"hl_trade_sync_{trader_id}"

    job = scheduler.scheduler.get_job(job_id)

    if job:
        return APIResponse(
            success=True,
            data={
                "running": True,
                "job_id": job_id,
                "name": job.name,
                "next_run_time": job.next_run_time.isoformat() if job.next_run_time else None
            }
        )
    else:
        return APIResponse(
            success=True,
            data={
                "running": False,
                "job_id": job_id,
                "name": None,
                "next_run_time": None
            }
        )


@router.post("/sync/full-history")
async def sync_full_history(
    trader_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """同步完整历史数据(用于迁移)。

    清空该trader的所有历史记录并重新获取全部历史数据。

    警告: 此操作会删除现有历史记录!
    """
    from sqlalchemy import delete
    from app.tasks.trade_sync_task import sync_hyperliquid_trades_task_with_full_history

    # 1. 获取 Hyperliquid 配置
    config = await get_hyperliquid_config_for_user(db, current_user.id)
    if not config:
        raise HTTPException(
            status_code=400,
            detail="未配置 Hyperliquid 交易所,请在设置页面添加"
        )

    # 2. 清空现有历史记录
    try:
        from app.models.database import Trade

        await db.execute(
            delete(Trade).where(
                Trade.user_id == current_user.id,
                Trade.trader_id == trader_id
            )
        )
        await db.commit()
        logger.info(f"已清空用户 {current_user.id} trader {trader_id} 的历史记录")
    except Exception as e:
        await db.rollback()
        logger.error(f"清空历史记录失败: {e}")
        raise HTTPException(status_code=500, detail=f"清空历史记录失败: {str(e)}")

    # 3. 同步完整历史
    try:
        result = await sync_hyperliquid_trades_task_with_full_history(
            user_id=current_user.id,
            trader_id=trader_id,
            private_key=config["private_key"],
            testnet=config["testnet"]
        )

        return APIResponse(
            success=True,
            message=f"完整历史同步完成: 新增 {result['new']} 条",
            data=result
        )
    except Exception as e:
        logger.error(f"完整历史同步失败: {e}")
        raise HTTPException(status_code=500, detail=f"同步失败: {str(e)}")


# ============================================================================
# 历史仓位查询 API
# ============================================================================


@router.get("/history/{trader_id}", response_model=APIResponse)
async def get_historical_positions(
    trader_id: str,
    time_range: str = "30d",
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """获取交易员的历史仓位记录（已平仓）。

    Args:
        trader_id: 交易员ID
        time_range: 时间范围 (all/7d/30d)，默认30d
        limit: 返回记录数，默认50，最大100

    Returns:
        APIResponse: 包含历史仓位列表的响应
    """
    # 1. 参数验证
    if time_range not in ["all", "7d", "30d"]:
        raise HTTPException(
            status_code=400,
            detail=f"无效的 time_range 参数: {time_range}，必须是 all/7d/30d 之一"
        )

    if limit < 1 or limit > 100:
        raise HTTPException(
            status_code=400,
            detail=f"无效的 limit 参数: {limit}，必须在 1-100 之间"
        )

    # 2. 计算时间范围
    start_time, end_time = calculate_time_range(time_range)

    # 3. 查询历史仓位
    trades = await get_user_trades_with_filters(
        db=db,
        user_id=current_user.id,
        trader_id=trader_id,
        start_time=start_time,
        end_time=end_time,
        limit=limit
    )

    # 4. 过滤已平仓的记录
    closed_trades = [trade for trade in trades if trade.exit_price is not None]

    # 5. 转换为响应模型
    result = [
        HistoricalPositionResponse(
            id=trade.id,
            symbol=trade.symbol,
            side=trade.side,
            quantity=trade.quantity,
            leverage=trade.leverage,
            entry_price=trade.entry_price,
            entry_time=trade.entry_time,
            exit_price=trade.exit_price,
            exit_time=trade.exit_time,
            pnl=trade.pnl or 0,
            pnl_pct=trade.pnl_pct,
            commission=trade.commission
        )
        for trade in closed_trades
    ]

    return APIResponse(
        success=True,
        message=f"找到 {len(result)} 条历史仓位记录",
        data={"positions": result}
    )
