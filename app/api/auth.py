"""认证相关API路由。"""

from fastapi import APIRouter, HTTPException, status, Depends, Form
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Optional
from datetime import datetime

from app.api.schemas import APIResponse
from app.api.dependencies import UserDep, AdminDep, get_db
from app.models.schemas import (
    UserCreate,
    UserResponse,
    UserLogin,
    TokenResponse,
    OTPVerifyRequest
)
from app.services.auth_service import AuthService
from app.services.crud import get_user_by_email, get_user_by_id
from app.utils.logger import logger


router = APIRouter(prefix="/auth", tags=["authentication"])


# ============================================================================
# 用户注册
# ============================================================================

@router.post("/register", response_model=APIResponse)
async def register(
    email: str = Form(...),
    password: str = Form(...),
    confirm_password: str = Form(...),
    db: AsyncSession = Depends(get_db)
):
    """用户注册。

    Args:
        email: 邮箱地址
        password: 密码
        confirm_password: 确认密码
        db: 数据库会话

    Returns:
        APIResponse: 注册结果
    """
    try:
        # 验证密码
        if len(password) < 6:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="密码长度至少6位"
            )

        if password != confirm_password:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="两次输入的密码不一致"
            )

        # 注册用户
        user = await AuthService.register_user(email, password, db)

        logger.info(f"用户注册成功: {email}")

        # 手动构造响应，避免ORM加载关联数据
        user_data = {
            "id": user.id,
            "email": user.email,
            "otp_verified": user.otp_verified,
            "created_at": user.created_at.isoformat(),
            "updated_at": user.updated_at.isoformat()
        }

        return APIResponse(
            success=True,
            message="注册成功",
            data={
                "user": user_data,
                "message": "注册成功，请登录"
            }
        )

    except ValueError as e:
        logger.warning(f"注册失败: {email}, {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"注册失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="注册失败"
        )


# ============================================================================
# 用户登录
# ============================================================================

@router.post("/login", response_model=APIResponse)
async def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    otp_code: Optional[str] = Form(None),
    db: AsyncSession = Depends(get_db)
):
    """用户登录。

    Args:
        form_data: OAuth2表单 (username=password, password)
        otp_code: OTP验证码（如果启用了2FA）
        db: 数据库会话

    Returns:
        APIResponse: 登录结果（包含tokens）
    """
    try:
        # 验证用户
        user = await AuthService.authenticate_user(
            form_data.username,
            form_data.password,
            db
        )

        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="邮箱或密码错误",
                headers={"WWW-Authenticate": "Bearer"}
            )

        # 登录用户（生成tokens）
        logger.info(f"开始生成tokens: {form_data.username}")
        tokens = await AuthService.login_user(user, otp_code)
        logger.info(f"Tokens生成成功: {form_data.username}")

        # 手动构造响应，避免ORM加载关联数据
        user_data = {
            "id": user.id,
            "email": user.email,
            "otp_verified": user.otp_verified,
            "created_at": user.created_at.isoformat(),
            "updated_at": user.updated_at.isoformat()
        }
        logger.info(f"User data构造成功: {form_data.username}")

        response_data = {
            "user": user_data,
            "tokens": tokens
        }
        logger.info(f"Response data构造成功: {form_data.username}")

        return APIResponse(
            success=True,
            message="登录成功",
            data=response_data
        )

    except HTTPException:
        raise
    except ValueError as e:
        logger.warning(f"登录失败: {form_data.username}, {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        import traceback
        logger.error(f"登录失败: {e}\n{traceback.format_exc()}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"登录失败: {str(e)}"
        )


# ============================================================================
# OTP验证
# ============================================================================

@router.post("/verify-otp", response_model=APIResponse)
async def verify_otp(
    request: OTPVerifyRequest,
    db: AsyncSession = Depends(get_db)
):
    """验证OTP并启用2FA。

    Args:
        request: OTP验证请求
        db: 数据库会话

    Returns:
        APIResponse: 验证结果
    """
    try:
        # 获取用户
        user = await get_user_by_id(db, request.user_id)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="用户不存在"
            )

        # 验证OTP
        is_valid = AuthService.verify_otp(user.otp_secret, request.otp_code)

        if not is_valid:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="OTP验证码错误"
            )

        # 启用2FA
        from app.services.crud import update_user
        from app.models.schemas import UserUpdate
        user_update = UserUpdate(otp_enabled=True)
        await update_user(db, user, user_update)

        logger.info(f"用户启用2FA: {user.email}")

        return APIResponse(
            success=True,
            message="OTP验证成功，已启用双因素认证"
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"OTP验证失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="OTP验证失败"
        )


# ============================================================================
# Token刷新
# ============================================================================

@router.post("/refresh", response_model=APIResponse)
async def refresh_token(
    refresh_token: str,
    db: AsyncSession = Depends(get_db)
):
    """刷新访问令牌。

    Args:
        refresh_token: 刷新令牌
        db: 数据库会话

    Returns:
        APIResponse: 新的token
    """
    try:
        tokens = await AuthService.refresh_access_token(refresh_token, db)

        if not tokens:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="无效的refresh token",
                headers={"WWW-Authenticate": "Bearer"}
            )

        logger.info("Token刷新成功")

        return APIResponse(
            success=True,
            message="Token刷新成功",
            data=tokens
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Token刷新失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Token刷新失败"
        )


# ============================================================================
# 获取当前用户
# ============================================================================

@router.get("/me", response_model=APIResponse)
async def get_current_user(
    current_user: UserDep
):
    """获取当前用户信息。

    Args:
        current_user: 当前用户（从token解析）

    Returns:
        APIResponse: 用户信息
    """
    try:
        return APIResponse(
            success=True,
            message="获取用户信息成功",
            data={
                "user": UserResponse.model_validate(current_user).model_dump()
            }
        )
    except Exception as e:
        logger.error(f"获取用户信息失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="获取用户信息失败"
        )


# ============================================================================
# 生成OTP密钥
# ============================================================================

@router.post("/otp/generate", response_model=APIResponse)
async def generate_otp_secret(
    current_user: UserDep,
    db: AsyncSession = Depends(get_db)
):
    """生成OTP密钥（用于启用2FA）。

    Args:
        current_user: 当前用户
        db: 数据库会话

    Returns:
        APIResponse: 包含otpauth:// URI和QR码
    """
    try:
        # 如果已有OTP密钥，返回错误
        if current_user.otp_secret:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="已启用OTP，请先禁用"
            )

        # 生成新的OTP密钥
        otp_secret = AuthService.generate_otp_secret()

        # 保存到数据库
        from app.services.crud import update_user
        from app.models.schemas import UserUpdate
        user_update = UserUpdate(otp_secret=otp_secret)
        await update_user(db, current_user, user_update)

        # 生成provisioning URI
        provisioning_uri = AuthService.get_otp_provisioning_uri(
            otp_secret,
            current_user.email
        )

        logger.info(f"生成OTP密钥: {current_user.email}")

        return APIResponse(
            success=True,
            message="OTP密钥生成成功",
            data={
                "otp_secret": otp_secret,
                "provisioning_uri": provisioning_uri,
                "instructions": "请使用Google Authenticator扫描二维码，或手动输入密钥"
            }
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"生成OTP密钥失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="生成OTP密钥失败"
        )


# ============================================================================
# 禁用OTP
# ============================================================================

@router.post("/otp/disable", response_model=APIResponse)
async def disable_otp(
    current_user: UserDep,
    db: AsyncSession = Depends(get_db)
):
    """禁用OTP（2FA）。

    Args:
        current_user: 当前用户
        db: 数据库会话

    Returns:
        APIResponse: 禁用结果
    """
    try:
        # 检查是否启用了OTP
        if not current_user.otp_secret:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="未启用OTP"
            )

        # 禁用OTP
        from app.services.crud import update_user
        from app.models.schemas import UserUpdate
        user_update = UserUpdate(
            otp_secret=None,
            otp_enabled=False
        )
        await update_user(db, current_user, user_update)

        logger.info(f"用户禁用OTP: {current_user.email}")

        return APIResponse(
            success=True,
            message="OTP已禁用"
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"禁用OTP失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="禁用OTP失败"
        )

