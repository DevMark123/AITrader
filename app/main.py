"""FastAPI主应用。"""

import os
import platform
import asyncio

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager
import logging

from app.api.schemas import APIResponse, ErrorResponse
from app.api import api_router
from app.config import settings
from app.utils.logger import setup_logger, logger

# ============================================================================
# 清除代理环境变量（避免连接错误）
# ============================================================================
# 如果 .env 文件中设置了空值（HTTP_PROXY=），则清除系统环境变量
# 这样可以防止 httpx/requests 等库自动使用代理
proxy_vars = ['HTTP_PROXY', 'HTTPS_PROXY', 'http_proxy', 'https_proxy']
for var in proxy_vars:
    if var in os.environ:
        del os.environ[var]
        print(f"✅ 已清除环境变量: {var}")

# Windows 专用事件循环配置
if platform.system() == "Windows":
    try:
        # WindowsSelectorEventLoopPolicy 在 Windows 3.8+ 上更稳定
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
        logger.info("Windows 事件循环策略已配置: WindowsSelectorEventLoopPolicy")
    except AttributeError:
        # 旧版本 Python 的回退方案
        logger.debug("使用默认事件循环策略")

# 设置API日志（使用配置文件中的设置）
setup_logger()


# ============================================================================
# 生命周期管理
# ============================================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理。"""
    # 启动时执行
    logger.info("=" * 80)
    logger.info("AI-TRADER API启动")
    logger.info("=" * 80)
    logger.info(f"环境: {settings.ENVIRONMENT}")
    logger.info(f"调试模式: {settings.DEBUG}")
    logger.info("AI API配置：请通过前端设置页面配置（/settings）")

    # 清理运行中的交易员状态（服务器重启后状态不一致问题）
    from app.services.crud import cleanup_running_traders_on_startup
    await cleanup_running_traders_on_startup()

    # 初始化交易器管理器
    from app.core.trader_manager import get_trader_manager
    trader_manager = get_trader_manager()
    await trader_manager.initialize()
    logger.info("交易器管理器初始化完成")

    # 启动任务调度器
    from app.tasks.scheduler import get_task_scheduler
    task_scheduler = get_task_scheduler()
    task_scheduler.start()
    logger.info("任务调度器启动完成")

    # 启动追踪止损管理器（如果配置启用）
    if settings.ENABLE_TRAILING_STOP_LOSS:
        from app.services.trailing_stop_loss_manager import get_trailing_stop_manager
        trailing_stop_manager = get_trailing_stop_manager()
        await trailing_stop_manager.start()
        logger.info("追踪止损管理器启动完成")
    else:
        logger.info("追踪止损功能未启用")

    yield

    # 关闭时执行
    logger.info("正在关闭AI Trading System API...")

    # 关闭追踪止损管理器
    if settings.ENABLE_TRAILING_STOP_LOSS:
        from app.services.trailing_stop_loss_manager import get_trailing_stop_manager
        trailing_stop_manager = get_trailing_stop_manager()
        await trailing_stop_manager.stop()
        logger.info("追踪止损管理器已关闭")

    # 关闭任务调度器
    task_scheduler.shutdown()
    logger.info("任务调度器已关闭")

    # 清理交易器管理器
    await trader_manager.cleanup()
    logger.info("交易器管理器已清理")

    logger.info("AI Trading System API关闭")
    logger.info("=" * 80)


# ============================================================================
# 创建FastAPI应用
# ============================================================================

app = FastAPI(
    title="NoFX AI Trading System API",
    description="AI驱动的加密货币交易系统API",
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    lifespan=lifespan
)


# ============================================================================
# CORS中间件
# ============================================================================

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://localhost:8000",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:8000",
    ],  # 允许的前端域名
    allow_credentials=True,
    allow_methods=["*"],  # 允许所有HTTP方法
    allow_headers=["*"],  # 允许所有请求头
)


# ============================================================================
# 全局异常处理
# ============================================================================

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """全局异常处理器。"""
    logger.error(f"未处理的异常: {exc}", exc_info=True)

    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "success": False,
            "message": "服务器内部错误",
            "error_code": "INTERNAL_SERVER_ERROR",
            "details": {"detail": str(exc)} if settings.DEBUG else None
        }
    )


@app.exception_handler(status.HTTP_404_NOT_FOUND)
async def not_found_handler(request: Request, exc: Exception):
    """404错误处理器。"""
    return JSONResponse(
        status_code=status.HTTP_404_NOT_FOUND,
        content={
            "success": False,
            "message": "请求的资源不存在",
            "error_code": "NOT_FOUND"
        }
    )


@app.exception_handler(status.HTTP_422_UNPROCESSABLE_ENTITY)
async def validation_error_handler(request: Request, exc: Exception):
    """参数验证错误处理器。"""
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "success": False,
            "message": "请求参数验证失败",
            "error_code": "VALIDATION_ERROR"
        }
    )


# ============================================================================
# 根路径
# ============================================================================

@app.get("/", tags=["root"])
async def root():
    """根路径，返回API信息。"""
    return APIResponse(
        success=True,
        message="NoFX AI Trading System API",
        data={
            "version": "0.1.0",
            "docs": "/docs",
            "redoc": "/redoc",
            "openapi": "/openapi.json"
        }
    )


@app.get("/health", tags=["health"])
async def health_check():
    """健康检查端点。"""
    return APIResponse(
        success=True,
        message="系统运行正常",
        data={"status": "healthy"}
    )


# ============================================================================
# 注册路由
# ============================================================================

app.include_router(api_router, prefix="/api")


# ============================================================================
# 启动说明
# ============================================================================

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.DEBUG,
        log_level="info"
    )
