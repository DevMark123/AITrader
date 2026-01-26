"""认证服务。

提供用户认证相关的核心功能：
- 密码哈希和验证
- JWT token 生成和验证
- OTP 生成和验证
- 用户注册和登录逻辑
"""

import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

import bcrypt
import jwt
import pyotp

from app.config import settings
from app.models.database import User
from app.services.crud import create_user, get_user_by_email
from app.utils.logger import logger


# ============================================================================
# 认证服务类
# ============================================================================

class AuthService:
    """认证服务类。

    提供用户认证相关的所有功能。
    """

    @staticmethod
    def hash_password(password: str) -> str:
        """哈希密码。

        Args:
            password: 明文密码

        Returns:
            str: 哈希后的密码

        Examples:
            >>> hashed = AuthService.hash_password("mypassword")
        """
        password_bytes = password.encode('utf-8')[:72]  # bcrypt限制72字节
        return bcrypt.hashpw(password_bytes, bcrypt.gensalt()).decode('utf-8')

    @staticmethod
    def verify_password(plain_password: str, hashed_password: str) -> bool:
        """验证密码。

        Args:
            plain_password: 明文密码
            hashed_password: 哈希后的密码

        Returns:
            bool: 密码是否匹配

        Examples:
            >>> is_valid = AuthService.verify_password("mypassword", hashed)
        """
        password_bytes = plain_password.encode('utf-8')[:72]  # bcrypt限制72字节
        hashed_bytes = hashed_password.encode('utf-8')
        return bcrypt.checkpw(password_bytes, hashed_bytes)

    @staticmethod
    def create_access_token(
        data: dict,
        expires_delta: Optional[timedelta] = None
    ) -> str:
        """创建访问令牌。

        Args:
            data: 要编码到token中的数据
            expires_delta: 过期时间增量

        Returns:
            str: JWT token

        Examples:
            >>> token = AuthService.create_access_token({"sub": "user_id"})
        """
        to_encode = data.copy()

        # 设置过期时间
        if expires_delta:
            expire = datetime.now(timezone.utc) + expires_delta
        else:
            expire = datetime.now(timezone.utc) + timedelta(
                minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES
            )

        to_encode.update({
            "exp": expire,
            "iat": datetime.now(timezone.utc),
            "type": "access"
        })

        # 编码token
        encoded_jwt = jwt.encode(
            to_encode,
            settings.SECRET_KEY.get_secret_value(),
            algorithm=settings.ALGORITHM
        )

        return encoded_jwt

    @staticmethod
    def create_refresh_token(data: dict) -> str:
        """创建刷新令牌。

        Args:
            data: 要编码到token中的数据

        Returns:
            str: JWT refresh token

        Examples:
            >>> refresh_token = AuthService.create_refresh_token({"sub": "user_id"})
        """
        to_encode = data.copy()

        # 刷新token过期时间更长
        expire = datetime.now(timezone.utc) + timedelta(
            days=settings.REFRESH_TOKEN_EXPIRE_DAYS
        )

        to_encode.update({
            "exp": expire,
            "iat": datetime.now(timezone.utc),
            "type": "refresh",
            "jti": secrets.token_hex(16)  # 唯一ID
        })

        encoded_jwt = jwt.encode(
            to_encode,
            settings.SECRET_KEY.get_secret_value(),
            algorithm=settings.ALGORITHM
        )

        return encoded_jwt

    @staticmethod
    def decode_token(token: str) -> dict:
        """解码并验证token。

        Args:
            token: JWT token

        Returns:
            dict: 解码后的token数据

        Raises:
            jwt.InvalidTokenError: token无效或过期

        Examples:
            >>> try:
            ...     payload = AuthService.decode_token(token)
            ... except jwt.InvalidTokenError:
            ...     print("Invalid token")
        """
        try:
            payload = jwt.decode(
                token,
                settings.SECRET_KEY.get_secret_value(),
                algorithms=[settings.ALGORITHM]
            )
            return payload
        except jwt.ExpiredSignatureError:
            logger.warning("Token已过期")
            raise
        except jwt.InvalidTokenError as e:
            logger.warning(f"无效的token: {e}")
            raise

    @staticmethod
    def generate_otp_secret() -> str:
        """生成OTP密钥。

        Returns:
            str: Base32编码的密钥

        Examples:
            >>> secret = AuthService.generate_otp_secret()
        """
        return pyotp.random_base32()

    @staticmethod
    def generate_otp(secret: str) -> str:
        """生成OTP验证码。

        Args:
            secret: OTP密钥

        Returns:
            str: 6位数字验证码

        Examples:
            >>> code = AuthService.generate_otp(secret)
        """
        totp = pyotp.TOTP(secret, digits=settings.OTP_DIGITS)
        return totp.now()

    @staticmethod
    def verify_otp(secret: str, code: str) -> bool:
        """验证OTP验证码。

        Args:
            secret: OTP密钥
            code: 用户输入的验证码

        Returns:
            bool: 验证码是否正确

        Examples:
            >>> is_valid = AuthService.verify_otp(secret, "123456")
        """
        totp = pyotp.TOTP(secret, digits=settings.OTP_DIGITS)
        return totp.verify(code, valid_window=1)  # 允许时间窗口前后1个周期

    @staticmethod
    def get_otp_provisioning_uri(
        secret: str,
        email: str,
        issuer_name: Optional[str] = None
    ) -> str:
        """获取OTP配置URI（用于扫码）。

        Args:
            secret: OTP密钥
            email: 用户邮箱
            issuer_name: 发行者名称

        Returns:
            str: otpauth:// URI

        Examples:
            >>> uri = AuthService.get_otp_provisioning_uri(secret, "user@example.com")
            >>> # 可以生成二维码供用户扫描
        """
        issuer = issuer_name or settings.OTP_ISSUER
        totp = pyotp.TOTP(secret, digits=settings.OTP_DIGITS)
        return totp.provisioning_uri(
            name=email,
            issuer_name=issuer
        )

    @staticmethod
    async def register_user(
        email: str,
        password: str,
        db
    ) -> User:
        """注册新用户。

        Args:
            email: 用户邮箱
            password: 密码
            db: 数据库会话

        Returns:
            User: 创建的用户对象

        Raises:
            ValueError: 邮箱已注册

        Examples:
            >>> user = await AuthService.register_user(
            ...     "user@example.com",
            ...     "password123",
            ...     db
            ... )
        """
        # 检查邮箱是否已注册
        existing_user = await get_user_by_email(db, email)
        if existing_user:
            raise ValueError(f"邮箱已被注册: {email}")

        # 创建用户
        from app.models.schemas import UserCreate
        user_data = UserCreate(
            email=email,
            password=password
        )

        user = await create_user(db, user_data)
        logger.info(f"新用户注册: {email}")

        return user

    @staticmethod
    async def authenticate_user(
        email: str,
        password: str,
        db
    ) -> Optional[User]:
        """验证用户凭据。

        Args:
            email: 用户邮箱
            password: 密码
            db: 数据库会话

        Returns:
            User | None: 验证成功返回用户对象，失败返回None

        Examples:
            >>> user = await AuthService.authenticate_user(
            ...     "user@example.com",
            ...     "password123",
            ...     db
            ... )
            >>> if user:
            ...     print("登录成功")
        """
        # 获取用户
        user = await get_user_by_email(db, email)
        if not user:
            return None

        # 验证密码
        if not AuthService.verify_password(password, user.password_hash):
            logger.warning(f"密码错误: {email}")
            return None

        logger.info(f"用户登录成功: {email}")
        return user

    @staticmethod
    async def login_user(
        user: User,
        otp_code: Optional[str] = None
    ) -> dict:
        """用户登录。

        Args:
            user: 用户对象
            otp_code: OTP验证码（如果启用了2FA）

        Returns:
            dict: 包含access_token和refresh_token

        Raises:
            ValueError: OTP验证失败

        Examples:
            >>> tokens = await AuthService.login_user(user, otp_code="123456")
            >>> print(tokens["access_token"])
        """
        # 检查是否启用了OTP
        if user.otp_secret:
            if not otp_code:
                raise ValueError("需要OTP验证码")

            if not AuthService.verify_otp(user.otp_secret, otp_code):
                raise ValueError("OTP验证码错误")

        # 创建token数据
        token_data = {"sub": str(user.id), "email": user.email}

        # 生成tokens
        access_token = AuthService.create_access_token(token_data)
        refresh_token = AuthService.create_refresh_token(token_data)

        logger.info(f"用户登录: {user.email}")

        return {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "bearer",
            "expires_in": settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
        }

    @staticmethod
    async def refresh_access_token(refresh_token: str, db) -> Optional[dict]:
        """刷新访问令牌。

        Args:
            refresh_token: 刷新令牌
            db: 数据库会话

        Returns:
            dict | None: 新的token对，失败返回None

        Examples:
            >>> tokens = await AuthService.refresh_access_token(refresh_token, db)
        """
        try:
            # 解码refresh token
            payload = AuthService.decode_token(refresh_token)

            # 验证token类型
            if payload.get("type") != "refresh":
                raise ValueError("无效的refresh token")

            # 获取用户
            user_id = payload.get("sub")
            from app.services.crud import get_user_by_id
            user = await get_user_by_id(db, user_id)

            if not user:
                return None

            # 创建新的access token
            token_data = {"sub": str(user.id), "email": user.email}
            access_token = AuthService.create_access_token(token_data)

            logger.info(f"刷新token: {user.email}")

            return {
                "access_token": access_token,
                "token_type": "bearer",
                "expires_in": settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
            }

        except (jwt.InvalidTokenError, ValueError) as e:
            logger.error(f"刷新token失败: {e}")
            return None


# ============================================================================
# 导出
# ============================================================================

__all__ = [
    "AuthService",
    "pwd_context",
]
