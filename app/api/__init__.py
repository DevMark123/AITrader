"""API路由包初始化。"""

from fastapi import APIRouter

# 创建主路由
api_router = APIRouter()

# 注册子路由
from app.api import trading, market, admin, auth, settings, trades

api_router.include_router(
    auth.router,
    tags=["authentication"]
)

api_router.include_router(
    trading.router,
    prefix="/trading",
    tags=["trading"]
)

api_router.include_router(
    market.router,
    prefix="/market",
    tags=["market"]
)

api_router.include_router(
    admin.router,
    prefix="/admin",
    tags=["admin"]
)

api_router.include_router(
    settings.router,
    prefix="/settings",
    tags=["settings"]
)

api_router.include_router(
    trades.router,
    tags=["trades"]
)

__all__ = ["api_router"]
