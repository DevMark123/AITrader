"""设置管理API路由。

提供AI模型、交易所和交易员的CRUD操作。
"""

from fastapi import APIRouter, HTTPException, status, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List

from app.api.schemas import APIResponse
from app.api.dependencies import UserDep, get_db
from app.models.database import AIModel, Exchange, Trader, User
from app.models.schemas import (
    AIModelCreate,
    AIModelUpdate,
    ExchangeCreate,
    ExchangeUpdate,
    TraderCreate,
    TraderUpdate,
)
from app.services import crud
from app.utils.logger import logger


router = APIRouter()


# ============================================================================
# AI模型管理
# ============================================================================

@router.get("/ai-models", response_model=APIResponse)
async def get_ai_models(
    current_user: UserDep,
    db: AsyncSession = Depends(get_db)
):
    """获取当前用户的所有AI模型。"""
    try:
        # 从认证用户获取user_id
        user_id = current_user.id

        # 从数据库获取AI模型
        models = await crud.get_user_ai_models(db, user_id)

        # 转换为字典列表
        model_dicts = []
        for m in models:
            # 脱敏API Key：显示前4位和后4位，中间用星号
            masked_key = None
            if m.api_key and len(m.api_key) > 8:
                masked_key = f"{m.api_key[:4]}...{m.api_key[-4:]}"
            elif m.api_key:
                masked_key = "****"

            model_dicts.append({
                "id": m.id,
                "name": m.name,
                "provider": m.provider,
                "enabled": m.enabled,
                "api_key": masked_key,  # 会显示为null或脱敏值
                "has_api_key": bool(m.api_key),  # 额外标识是否有API Key
                "created_at": m.created_at.isoformat() if m.created_at else None,
                "updated_at": m.updated_at.isoformat() if m.updated_at else None
            })

        # 处理空数据
        if not model_dicts:
            return APIResponse(
                success=True,
                message="暂无AI模型",
                data={
                    "models": [],
                    "count": 0
                }
            )

        return APIResponse(
            success=True,
            message=f"获取AI模型成功，共{len(model_dicts)}个",
            data={
                "models": model_dicts,
                "count": len(model_dicts)
            }
        )
    except Exception as e:
        logger.error(f"获取AI模型失败: {e}")
        # 发生错误时返回空数据，而不是抛出异常
        return APIResponse(
            success=True,
            message="获取AI模型失败",
            data={
                "models": [],
                "count": 0
            }
        )


@router.post("/ai-models", response_model=APIResponse)
async def create_ai_model(
    model_data: AIModelCreate,
    current_user: UserDep,
    db: AsyncSession = Depends(get_db)
):
    """创建AI模型。"""
    try:
        # 从认证用户获取user_id
        user_id = current_user.id

        # 生成唯一的 UUID 作为模型 ID
        from uuid import uuid4
        unique_id = str(uuid4())

        # 创建新的模型数据，使用自动生成的 ID
        from app.models.schemas import AIModelCreate
        model_data_with_id = AIModelCreate(
            id=unique_id,
            name=model_data.name,
            provider=model_data.provider,
            enabled=model_data.enabled,
            api_key=model_data.api_key
        )

        # 创建模型
        new_model = await crud.create_ai_model(db, user_id, model_data_with_id)

        return APIResponse(
            success=True,
            message="AI模型创建成功",
            data={
                "id": new_model.id,
                "name": new_model.name,
                "provider": new_model.provider,
                "enabled": new_model.enabled
            }
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"创建AI模型失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"创建AI模型失败: {str(e)}"
        )


@router.put("/ai-models/{model_id}", response_model=APIResponse)
async def update_ai_model(
    model_id: str,
    model_data: AIModelUpdate,
    current_user: UserDep,
    db: AsyncSession = Depends(get_db)
):
    """更新AI模型。"""
    try:
        # 从认证用户获取user_id
        user_id = current_user.id

        # 更新模型
        updated_model = await crud.update_ai_model(db, model_id, user_id, model_data)

        if not updated_model:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"AI模型不存在: {model_id}"
            )

        return APIResponse(
            success=True,
            message="AI模型更新成功",
            data={
                "id": updated_model.id,
                "name": updated_model.name,
                "provider": updated_model.provider,
                "enabled": updated_model.enabled
            }
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新AI模型失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"更新AI模型失败: {str(e)}"
        )


@router.delete("/ai-models/{model_id}", response_model=APIResponse)
async def delete_ai_model(
    model_id: str,
    current_user: UserDep,
    db: AsyncSession = Depends(get_db)
):
    """删除AI模型。"""
    try:
        # 从认证用户获取user_id
        user_id = current_user.id

        # 删除模型
        deleted = await crud.delete_ai_model(db, model_id, user_id)

        if not deleted:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"AI模型不存在: {model_id}"
            )

        return APIResponse(
            success=True,
            message="AI模型删除成功",
            data={"deleted_model_id": model_id}
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除AI模型失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"删除AI模型失败: {str(e)}"
        )


# ============================================================================
# 交易所管理
# ============================================================================

@router.get("/exchanges", response_model=APIResponse)
async def get_exchanges(
    current_user: UserDep,
    db: AsyncSession = Depends(get_db)
):
    """获取所有交易所。"""
    try:
        user_id = current_user.id

        exchanges = await crud.get_user_exchanges(db, user_id)

        # 转换为字典列表，包含脱敏的敏感信息
        exchange_dicts = []
        for e in exchanges:
            exchange_dict = {
                "id": e.id,
                "name": e.name,
                "type": e.type,
                "enabled": e.enabled,
                "testnet": e.testnet,
                "created_at": e.created_at.isoformat() if e.created_at else None,
                "updated_at": e.updated_at.isoformat() if e.updated_at else None
            }

            # 根据交易所类型添加特定字段
            if e.type == "hyperliquid":
                # 脱敏显示钱包地址（只显示前6后4位）
                if e.hyperliquid_wallet_addr:
                    addr = e.hyperliquid_wallet_addr
                    exchange_dict["hyperliquid_wallet_addr"] = f"{addr[:6]}...{addr[-4:]}"
                # 私钥不返回，只标识是否存在
                exchange_dict["has_secret_key"] = bool(e.secret_key)

            elif e.type == "binance":
                # API Key 脱敏显示
                if e.api_key:
                    key = e.api_key
                    exchange_dict["api_key"] = f"{key[:4]}...{key[-4:]}"
                exchange_dict["has_api_secret"] = bool(e.secret_key)

            exchange_dicts.append(exchange_dict)

        # 处理空数据
        if not exchange_dicts:
            return APIResponse(
                success=True,
                message="暂无交易所",
                data={
                    "exchanges": [],
                    "count": 0
                }
            )

        return APIResponse(
            success=True,
            message=f"获取交易所成功，共{len(exchange_dicts)}个",
            data={
                "exchanges": exchange_dicts,
                "count": len(exchange_dicts)
            }
        )
    except Exception as e:
        logger.error(f"获取交易所失败: {e}")
        # 发生错误时返回空数据，而不是抛出异常
        return APIResponse(
            success=True,
            message="获取交易所失败",
            data={
                "exchanges": [],
                "count": 0
            }
        )


@router.post("/exchanges", response_model=APIResponse)
async def create_exchange(
    exchange_data: ExchangeCreate,
    current_user: UserDep,
    db: AsyncSession = Depends(get_db)
):
    """创建交易所。"""
    try:
        user_id = current_user.id

        # 创建交易所
        new_exchange = await crud.create_exchange(db, user_id, exchange_data)

        return APIResponse(
            success=True,
            message="交易所创建成功",
            data={
                "id": new_exchange.id,
                "name": new_exchange.name,
                "type": new_exchange.type,
                "enabled": new_exchange.enabled
            }
        )
    except Exception as e:
        logger.error(f"创建交易所失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"创建交易所失败: {str(e)}"
        )


@router.put("/exchanges/{exchange_id}", response_model=APIResponse)
async def update_exchange(
    exchange_id: str,
    exchange_data: ExchangeUpdate,
    current_user: UserDep,
    db: AsyncSession = Depends(get_db)
):
    """更新交易所。"""
    try:
        user_id = current_user.id

        # 更新交易所
        updated_exchange = await crud.update_exchange(db, exchange_id, user_id, exchange_data)

        if not updated_exchange:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"交易所不存在: {exchange_id}"
            )

        return APIResponse(
            success=True,
            message="交易所更新成功",
            data={
                "id": updated_exchange.id,
                "name": updated_exchange.name,
                "type": updated_exchange.type,
                "enabled": updated_exchange.enabled
            }
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新交易所失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"更新交易所失败: {str(e)}"
        )


@router.delete("/exchanges/{exchange_id}", response_model=APIResponse)
async def delete_exchange(
    exchange_id: str,
    current_user: UserDep,
    db: AsyncSession = Depends(get_db)
):
    """删除交易所。"""
    try:
        user_id = current_user.id

        # 删除交易所
        deleted = await crud.delete_exchange(db, exchange_id, user_id)

        if not deleted:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"交易所不存在: {exchange_id}"
            )

        return APIResponse(
            success=True,
            message="交易所删除成功",
            data={"deleted_exchange_id": exchange_id}
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除交易所失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"删除交易所失败: {str(e)}"
        )


# ============================================================================
# 交易员管理
# ============================================================================

@router.get("/traders", response_model=APIResponse)
async def get_traders(
    current_user: UserDep,
    db: AsyncSession = Depends(get_db)
):
    """获取所有交易员。"""
    try:
        user_id = current_user.id


        traders = await crud.get_user_traders(db, user_id)

        # 转换为字典列表
        trader_dicts = [
            {
                "id": t.id,
                "name": t.name,
                "ai_model_id": t.ai_model_id,
                "exchange_id": t.exchange_id,
                "initial_balance": t.initial_balance,
                "scan_interval_minutes": t.scan_interval_minutes,
                "custom_prompt": t.custom_prompt,
                "override_base_prompt": t.override_base_prompt,
                "created_at": t.created_at.isoformat() if t.created_at else None,
                "updated_at": t.updated_at.isoformat() if t.updated_at else None
            }
            for t in traders
        ]

        # 处理空数据
        if not trader_dicts:
            return APIResponse(
                success=True,
                message="暂无交易员",
                data={
                    "traders": [],
                    "count": 0
                }
            )

        return APIResponse(
            success=True,
            message=f"获取交易员成功，共{len(trader_dicts)}个",
            data={
                "traders": trader_dicts,
                "count": len(trader_dicts)
            }
        )
    except Exception as e:
        logger.error(f"获取交易员失败: {e}")
        # 发生错误时返回空数据，而不是抛出异常
        return APIResponse(
            success=True,
            message="获取交易员失败",
            data={
                "traders": [],
                "count": 0
            }
        )


@router.post("/traders", response_model=APIResponse)
async def create_trader(
    trader_data: TraderCreate,
    current_user: UserDep,
    db: AsyncSession = Depends(get_db)
):
    """创建交易员。"""
    try:
        user_id = current_user.id

        # 创建交易员
        new_trader = await crud.create_trader(db, user_id, trader_data)

        return APIResponse(
            success=True,
            message="交易员创建成功",
            data={
                "id": new_trader.id,
                "name": new_trader.name,
                "ai_model_id": new_trader.ai_model_id,
                "exchange_id": new_trader.exchange_id,
                "initial_balance": new_trader.initial_balance
            }
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"创建交易员失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"创建交易员失败: {str(e)}"
        )


@router.put("/traders/{trader_id}", response_model=APIResponse)
async def update_trader(
    trader_id: str,
    trader_data: TraderUpdate,
    current_user: UserDep,
    db: AsyncSession = Depends(get_db)
):
    """更新交易员。"""
    try:
        user_id = current_user.id

        # 更新交易员
        updated_trader = await crud.update_trader(db, trader_id, user_id, trader_data)

        if not updated_trader:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"交易员不存在: {trader_id}"
            )

        return APIResponse(
            success=True,
            message="交易员更新成功",
            data={
                "id": updated_trader.id,
                "name": updated_trader.name,
                "initial_balance": updated_trader.initial_balance
            }
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新交易员失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"更新交易员失败: {str(e)}"
        )


@router.delete("/traders/{trader_id}", response_model=APIResponse)
async def delete_trader(
    trader_id: str,
    current_user: UserDep,
    db: AsyncSession = Depends(get_db)
):
    """删除交易员。"""
    try:
        user_id = current_user.id

        # 删除交易员
        deleted = await crud.delete_trader(db, trader_id, user_id)

        if not deleted:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"交易员不存在: {trader_id}"
            )

        return APIResponse(
            success=True,
            message="交易员删除成功",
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
