"""API依赖项。

提供FastAPI路由的依赖注入函数。
"""

from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import db_manager, get_db
from app.models.database import User
from app.services.auth_service import AuthService
from app.services.crud import get_user_by_id
from app.utils.logger import logger


# ============================================================================
# 安全方案
# ============================================================================

security = HTTPBearer(auto_error=False)


# ============================================================================
# 数据库依赖
# ============================================================================

async def get_db_session() -> AsyncSession:
    """获取数据库会话。

    Yields:
        AsyncSession: 数据库会话
    """
    async for db in get_db():
        yield db


# 类型别名
DBDep = Annotated[AsyncSession, Depends(get_db_session)]


# ============================================================================
# 认证依赖
# ============================================================================

async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(security)],
    db: DBDep,
) -> User:
    """获取当前登录用户。

    Args:
        credentials: HTTP Bearer token凭证
        db: 数据库会话

    Returns:
        User: 当前用户对象

    Raises:
        HTTPException: 认证失败时抛出401

    Examples:
        >>> @app.get("/api/users/me")
        ... async def get_me(current_user: User = Depends(get_current_user)):
        ...     return current_user
    """
    # 管理员模式：跳过认证
    if settings.ADMIN_MODE:
        from app.services.crud import get_user_by_email
        admin_user = await get_user_by_email(db, settings.ADMIN_EMAIL)
        if admin_user:
            return admin_user

    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="无法验证凭据",
        headers={"WWW-Authenticate": "Bearer"},
    )

    # 检查是否有token
    if not credentials:
        raise credentials_exception

    try:
        # 解码token
        token = credentials.credentials
        payload = AuthService.decode_token(token)

        # 验证token类型
        token_type = payload.get("type")
        if token_type != "access":
            raise credentials_exception

        # 获取用户ID
        user_id: str = payload.get("sub")
        if user_id is None:
            raise credentials_exception

    except jwt.InvalidTokenError:
        raise credentials_exception

    # 从数据库获取用户
    user = await get_user_by_id(db, user_id)
    if user is None:
        raise credentials_exception

    return user


# 类型别名
UserDep = Annotated[User, Depends(get_current_user)]


async def require_admin(
    current_user: UserDep,
) -> User:
    """要求管理员权限。

    Args:
        current_user: 当前用户

    Returns:
        User: 管理员用户对象

    Raises:
        HTTPException: 非管理员时抛出403

    Examples:
        >>> @app.delete("/api/users/{user_id}")
        ... async def delete_user(
        ...     user_id: str,
        ...     admin: User = Depends(require_admin)
        ... ):
        ...     # 只有管理员可以访问
        ...     pass
    """
    if not current_user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="需要管理员权限"
        )
    return current_user


# 类型别名
AdminDep = Annotated[User, Depends(require_admin)]


async def get_optional_user(
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(security)],
    db: DBDep,
) -> User | None:
    """获取可选的当前用户（允许未登录）。

    Args:
        credentials: HTTP Bearer token凭证
        db: 数据库会话

    Returns:
        User | None: 用户对象，未登录返回None

    Examples:
        >>> @app.get("/api/public")
        ... async def public_endpoint(
        ...     user: User | None = Depends(get_optional_user)
        ... ):
        ...     if user:
        ...         return {"message": f"Hello {user.email}"}
        ...     else:
        ...         return {"message": "Hello guest"}
    """
    # 管理员模式
    if settings.ADMIN_MODE:
        from app.services.crud import get_user_by_email
        admin_user = await get_user_by_email(db, settings.ADMIN_EMAIL)
        if admin_user:
            return admin_user

    # 没有token
    if not credentials:
        return None

    try:
        # 尝试解码token
        token = credentials.credentials
        payload = AuthService.decode_token(token)

        user_id = payload.get("sub")
        if user_id:
            user = await get_user_by_id(db, user_id)
            if user:
                return user

    except Exception as e:
        logger.debug(f"获取可选用户失败: {e}")

    return None


# 类型别名
OptionalUserDep = Annotated[User | None, Depends(get_optional_user)]


# ============================================================================
# 导出
# ============================================================================

__all__ = [
    "security",
    "get_db_session",
    "get_current_user",
    "require_admin",
    "get_optional_user",
    # 类型别名
    "DBDep",
    "UserDep",
    "AdminDep",
    "OptionalUserDep",
]
