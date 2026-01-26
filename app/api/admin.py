"""管理相关API路由。"""

from fastapi import APIRouter, HTTPException, status, Depends
from typing import List
from datetime import datetime
import os

from app.api.schemas import (
    APIResponse,
    ConfigInfo,
    UpdateConfigRequest,
    LogEntry,
    GetLogsRequest,
)
from app.api.auth import get_current_user
from app.models.database import User
from app.config import settings
from app.utils.logger import logger


router = APIRouter()


# ============================================================================
# 配置管理
# ============================================================================

@router.get("/config", response_model=APIResponse)
async def get_config():
    """获取系统配置。"""
    try:
        config = ConfigInfo(
            account_equity=settings.MAX_POSITION_SIZE_USD,
            btc_eth_leverage=settings.MAX_LEVERAGE_BTC_ETH,
            altcoin_leverage=settings.MAX_LEVERAGE_ALTCOIN,
            max_positions=settings.MAX_POSITIONS,
            cycle_interval_seconds=settings.TRADING_INTERVAL_MINUTES * 60,
            ai_provider=settings.DEFAULT_AI_PROVIDER,
            custom_strategy=None,
        )

        return APIResponse(
            success=True,
            message="获取配置成功",
            data=config.model_dump()
        )
    except Exception as e:
        logger.error(f"获取配置失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取配置失败: {str(e)}"
        )


@router.put("/config", response_model=APIResponse)
async def update_config(request: UpdateConfigRequest):
    """更新系统配置。

    注意：这是更新配置的示例，实际应用中应该持久化到数据库或配置文件。
    """
    try:
        # 构建更新数据（只包含非None的字段）
        update_data = {}
        if request.account_equity is not None:
            update_data["account_equity"] = request.account_equity
        if request.btc_eth_leverage is not None:
            update_data["btc_eth_leverage"] = request.btc_eth_leverage
        if request.altcoin_leverage is not None:
            update_data["altcoin_leverage"] = request.altcoin_leverage
        if request.max_positions is not None:
            update_data["max_positions"] = request.max_positions
        if request.cycle_interval_seconds is not None:
            update_data["cycle_interval_seconds"] = request.cycle_interval_seconds
        if request.ai_provider is not None:
            update_data["ai_provider"] = request.ai_provider
        if request.custom_strategy is not None:
            update_data["custom_strategy"] = request.custom_strategy

        # TODO: 实际应用中应该持久化配置
        # config_manager.update(update_data)
        logger.info(f"更新配置: {update_data}")

        return APIResponse(
            success=True,
            message="更新配置成功",
            data={
                "updated_fields": list(update_data.keys()),
                "updated_at": datetime.now()
            }
        )
    except Exception as e:
        logger.error(f"更新配置失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"更新配置失败: {str(e)}"
        )


# ============================================================================
# 日志管理
# ============================================================================

@router.get("/logs", response_model=APIResponse)
async def get_logs(
    level: str = None,
    limit: int = 100,
    module: str = None
):
    """获取系统日志。

    Args:
        level: 日志级别过滤 (DEBUG/INFO/WARNING/ERROR)
        limit: 返回数量 (1-1000)
        module: 模块名称过滤
    """
    try:
        # 限制返回数量
        limit = min(max(1, limit), 1000)

        # TODO: 从实际日志文件或数据库读取
        # 这里返回模拟数据
        mock_logs = [
            LogEntry(
                timestamp=datetime.now(),
                level="INFO",
                module="api",
                message="系统启动成功"
            ),
            LogEntry(
                timestamp=datetime.now(),
                level="INFO",
                module="trading",
                message="交易循环启动"
            ),
            LogEntry(
                timestamp=datetime.now(),
                level="WARNING",
                module="decision",
                message="决策验证发现1个错误"
            ),
        ]

        # 过滤日志
        filtered_logs = mock_logs
        if level:
            filtered_logs = [log for log in filtered_logs if log.level == level.upper()]
        if module:
            filtered_logs = [log for log in filtered_logs if log.module == module]

        # 限制数量
        filtered_logs = filtered_logs[:limit]

        return APIResponse(
            success=True,
            message=f"获取日志成功，共{len(filtered_logs)}条",
            data={
                "logs": [log.model_dump() for log in filtered_logs],
                "count": len(filtered_logs),
                "filters": {
                    "level": level,
                    "module": module,
                    "limit": limit
                }
            }
        )
    except Exception as e:
        logger.error(f"获取日志失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取日志失败: {str(e)}"
        )


# ============================================================================
# 系统信息
# ============================================================================

@router.get("/system/info", response_model=APIResponse)
async def get_system_info():
    """获取系统信息。"""
    try:
        import sys
        import platform

        info = {
            "python_version": sys.version,
            "platform": platform.system(),
            "platform_release": platform.release(),
            "platform_version": platform.version(),
            "architecture": platform.machine(),
            "processor": platform.processor(),
            "environment": settings.ENV,
            "debug_mode": settings.DEBUG,
        }

        return APIResponse(
            success=True,
            message="获取系统信息成功",
            data=info
        )
    except Exception as e:
        logger.error(f"获取系统信息失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取系统信息失败: {str(e)}"
        )


@router.post("/system/cleanup", response_model=APIResponse)
async def system_cleanup():
    """系统清理（清理缓存、临时文件等）。"""
    try:
        # TODO: 实现实际的清理逻辑
        # - 清理日志文件
        # - 清理缓存
        # - 清理临时文件

        logger.info("执行系统清理")

        return APIResponse(
            success=True,
            message="系统清理成功",
            data={
                "cleaned_at": datetime.now(),
                "items_cleaned": ["cache", "temp_files"]
            }
        )
    except Exception as e:
        logger.error(f"系统清理失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"系统清理失败: {str(e)}"
        )


@router.get("/metrics")
async def get_metrics():
    """获取Prometheus格式的监控指标。"""
    try:
        from app.monitoring.metrics import get_metrics_text

        metrics_text = get_metrics_text()

        from fastapi.responses import Response
        return Response(
            content=metrics_text,
            media_type="text/plain"
        )
    except Exception as e:
        logger.error(f"获取指标失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取指标失败: {str(e)}"
        )


@router.get("/monitoring-status", response_model=APIResponse)
async def get_monitoring_status(
    trader_id: str,
    current_user: User = Depends(get_current_user)
):
    """获取交易器监控状态。

    Args:
        trader_id: 交易器ID
        current_user: 当前用户（需要认证）

    Returns:
        监控状态信息
    """
    try:
        from app.tasks.scheduler import get_task_scheduler
        from app.config import settings

        scheduler = get_task_scheduler()

        # 检查持仓监控任务
        pos_job_id = f"position_monitor_{trader_id}"
        pos_job = scheduler.scheduler.get_job(pos_job_id)

        # 检查止损监控任务
        sl_job_id = f"stoploss_monitor_{trader_id}"
        sl_job = scheduler.scheduler.get_job(sl_job_id)

        status = {
            "trader_id": trader_id,
            "scheduler_running": scheduler._running,
            "position_monitor": {
                "enabled": settings.ENABLE_POSITION_MONITOR,
                "job_registered": pos_job is not None,
                "next_run_time": pos_job.next_run_time.isoformat() if pos_job else None,
                "interval_seconds": settings.POSITION_MONITOR_INTERVAL_SECONDS
            },
            "stop_loss_monitor": {
                "job_registered": sl_job is not None,
                "next_run_time": sl_job.next_run_time.isoformat() if sl_job else None
            }
        }

        return APIResponse(
            success=True,
            message="获取监控状态成功",
            data=status
        )

    except Exception as e:
        logger.error(f"获取监控状态失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取监控状态失败: {str(e)}"
        )
