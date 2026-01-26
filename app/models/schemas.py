"""Pydantic API 模型定义。

NoFX AI Trading System API请求/响应模型。
用于数据验证、序列化和API文档生成。
"""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, EmailStr, Field


# ============================================================================
# 用户相关模型
# ============================================================================


class UserCreate(BaseModel):
    """用户创建请求。

    用于用户注册，验证邮箱格式和密码强度。
    """

    email: EmailStr = Field(..., description="用户邮箱")
    password: str = Field(
        ..., min_length=8, max_length=100, description="密码（至少8位）"
    )

    class Config:
        json_schema_extra = {
            "example": {"email": "user@example.com", "password": "secure_password_123"}
        }


class UserLogin(BaseModel):
    """用户登录请求。

    用于用户登录，支持OTP验证码。
    """

    email: EmailStr
    password: str
    otp_code: Optional[str] = Field(None, description="OTP验证码（如果启用）")

    class Config:
        json_schema_extra = {
            "example": {
                "email": "user@example.com",
                "password": "secure_password_123",
                "otp_code": "123456",
            }
        }


class UserResponse(BaseModel):
    """用户信息响应。

    返回用户基本信息，不包含敏感数据。
    """

    id: str
    email: EmailStr
    otp_verified: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True  # 支持从ORM模型转换


class TokenResponse(BaseModel):
    """Token响应。

    返回访问令牌和刷新令牌。
    """

    access_token: str = Field(..., description="访问令牌")
    refresh_token: str = Field(..., description="刷新令牌")
    token_type: str = Field(default="bearer", description="令牌类型")
    expires_in: int = Field(..., description="过期时间（秒）")

    class Config:
        json_schema_extra = {
            "example": {
                "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
                "refresh_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
                "token_type": "bearer",
                "expires_in": 86400
            }
        }


class OTPVerifyRequest(BaseModel):
    """OTP验证请求。

    用于验证OTP码并启用2FA。
    """

    user_id: str = Field(..., description="用户ID")
    otp_code: str = Field(..., min_length=6, max_length=6, description="OTP验证码")

    class Config:
        json_schema_extra = {
            "example": {
                "user_id": "user_123",
                "otp_code": "123456"
            }
        }


# ============================================================================
# AI模型相关模型
# ============================================================================


class AIModelCreate(BaseModel):
    """AI模型创建请求。

    用于创建新的AI模型配置。
    """

    id: str = Field(..., description="模型ID（如 deepseek, qwen）")
    name: str = Field(..., min_length=1, max_length=100, description="模型名称")
    provider: str = Field(..., min_length=1, max_length=50, description="提供商")
    enabled: bool = Field(default=True, description="是否启用")
    api_key: Optional[str] = Field(None, max_length=500, description="API密钥")

    class Config:
        json_schema_extra = {
            "example": {
                "id": "deepseek",
                "name": "DeepSeek",
                "provider": "deepseek",
                "enabled": True,
                "api_key": "sk-xxxxxxxxxxxxxxxxxxxxxxxx"
            }
        }


class AIModelUpdate(BaseModel):
    """AI模型配置更新。

    用于更新AI模型的启用状态和API密钥。
    """

    enabled: bool = Field(..., description="是否启用")
    api_key: Optional[str] = Field(None, max_length=500, description="API密钥")

    class Config:
        json_schema_extra = {
            "example": {
                "enabled": True,
                "api_key": "sk-xxxxxxxxxxxxxxxxxxxxxxxx",
            }
        }


class AIModelResponse(BaseModel):
    """AI模型信息响应。

    返回AI模型配置信息，API密钥部分脱敏。
    """

    id: str
    name: str
    provider: str
    enabled: bool
    api_key: Optional[str] = Field(None, description="API密钥（脱敏显示）")
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# ============================================================================
# 交易所相关模型
# ============================================================================


class ExchangeCreate(BaseModel):
    """交易所配置创建请求。

    用于创建新的交易所配置。
    """

    id: str = Field(..., description="交易所ID（如 binance, okx）")
    name: str = Field(..., min_length=1, max_length=100, description="交易所名称")
    type: str = Field(..., min_length=1, max_length=50, description="交易所类型")
    enabled: bool = Field(default=True, description="是否启用")
    api_key: Optional[str] = Field(None, description="API密钥")
    secret_key: Optional[str] = Field(None, description="API密钥（私钥）")
    testnet: bool = Field(default=False, description="是否使用测试网")
    hyperliquid_wallet_addr: Optional[str] = Field(None, description="Hyperliquid钱包地址")
    aster_user: Optional[str] = Field(None, description="Aster主钱包地址")
    aster_signer: Optional[str] = Field(None, description="Aster API钱包地址")
    aster_private_key: Optional[str] = Field(None, description="Aster API钱包私钥")

    class Config:
        json_schema_extra = {
            "example": {
                "id": "binance",
                "name": "Binance期货",
                "type": "binance",
                "enabled": True,
                "api_key": "your_api_key",
                "secret_key": "your_secret_key",
                "testnet": True
            }
        }


class ExchangeUpdate(BaseModel):
    """交易所配置更新。

    用于更新交易所API配置。
    """

    enabled: bool = Field(..., description="是否启用")
    api_key: Optional[str] = Field(None, description="API密钥")
    secret_key: Optional[str] = Field(None, description="API密钥（私钥）")
    testnet: Optional[bool] = Field(None, description="是否使用测试网")
    hyperliquid_wallet_addr: Optional[str] = Field(None, description="Hyperliquid钱包地址")
    aster_user: Optional[str] = Field(None, description="Aster主钱包地址")
    aster_signer: Optional[str] = Field(None, description="Aster API钱包地址")
    aster_private_key: Optional[str] = Field(None, description="Aster API钱包私钥")

    class Config:
        json_schema_extra = {
            "example": {
                "enabled": True,
                "api_key": "your_api_key",
                "secret_key": "your_secret_key",
                "testnet": True,
            }
        }


class ExchangeResponse(BaseModel):
    """交易所信息响应。

    返回交易所配置信息，敏感信息脱敏显示。
    """

    id: str
    name: str
    type: str
    enabled: bool
    api_key: Optional[str] = Field(None, description="API密钥（脱敏显示）")
    testnet: Optional[bool] = None
    hyperliquid_wallet_addr: Optional[str] = None
    aster_user: Optional[str] = None
    aster_signer: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# ============================================================================
# 交易员相关模型
# ============================================================================


class TraderCreate(BaseModel):
    """创建交易员请求。

    用于创建新的AI交易员。
    """

    name: str = Field(..., min_length=1, max_length=100, description="交易员名称")
    ai_model_id: str = Field(..., description="AI模型ID")
    exchange_id: str = Field(..., description="交易所ID")
    initial_balance: float = Field(..., gt=0, description="初始资金（USDT）")
    scan_interval_minutes: int = Field(3, ge=1, le=60, description="扫描间隔（分钟）")
    custom_prompt: Optional[str] = Field(None, description="自定义交易策略")
    override_base_prompt: bool = Field(False, description="是否覆盖基础Prompt")

    class Config:
        json_schema_extra = {
            "example": {
                "name": "My AI Trader",
                "ai_model_id": "deepseek",
                "exchange_id": "binance",
                "initial_balance": 1000.0,
                "scan_interval_minutes": 3,
                "custom_prompt": "我只在BTC价格突破50000USDT时才开仓",
                "override_base_prompt": False,
            }
        }


class TraderUpdate(BaseModel):
    """更新交易员请求。

    用于更新交易员配置，所有字段都是可选的。
    """

    name: Optional[str] = Field(None, min_length=1, max_length=100)
    ai_model_id: Optional[str] = None
    exchange_id: Optional[str] = None
    initial_balance: Optional[float] = Field(None, gt=0)
    scan_interval_minutes: Optional[int] = Field(None, ge=1, le=60)
    custom_prompt: Optional[str] = None
    override_base_prompt: Optional[bool] = None


class TraderResponse(BaseModel):
    """交易员信息响应。

    返回交易员配置及关联信息。
    """

    id: str
    name: str
    ai_model_id: str
    exchange_id: str
    initial_balance: float
    scan_interval_minutes: int
    is_running: bool
    custom_prompt: Optional[str] = None
    override_base_prompt: bool
    created_at: datetime
    updated_at: datetime

    # 关联信息（可选）
    ai_model: Optional[AIModelResponse] = None
    exchange: Optional[ExchangeResponse] = None

    class Config:
        from_attributes = True


# ============================================================================
# 业务数据模型
# ============================================================================


class AccountInfo(BaseModel):
    """账户信息。

    包含账户余额、保证金使用情况等。
    """

    total_equity: float = Field(..., description="账户净值（余额+未实现盈亏）")
    available_balance: float = Field(..., description="可用余额")
    total_pnl: float = Field(..., description="总盈亏")
    total_pnl_pct: float = Field(..., description="总盈亏百分比")
    margin_used: float = Field(..., description="已用保证金")
    margin_used_pct: float = Field(..., description="保证金使用率（%）")
    position_count: int = Field(..., description="持仓数量")

    class Config:
        json_schema_extra = {
            "example": {
                "total_equity": 1050.50,
                "available_balance": 850.00,
                "total_pnl": 50.50,
                "total_pnl_pct": 5.05,
                "margin_used": 200.50,
                "margin_used_pct": 19.09,
                "position_count": 2,
            }
        }


class PositionInfo(BaseModel):
    """持仓信息。

    包含持仓详细数据，包括盈亏、杠杆、清算价等。
    """

    symbol: str = Field(..., description="交易对")
    side: str = Field(..., pattern="^(long|short)$", description="持仓方向")
    quantity: float = Field(..., description="持仓数量")
    entry_price: float = Field(..., description="开仓价格")
    mark_price: float = Field(..., description="标记价格")
    unrealized_pnl: float = Field(..., description="未实现盈亏")
    unrealized_pnl_pct: float = Field(..., description="未实现盈亏百分比")
    leverage: int = Field(..., ge=1, le=125, description="杠杆倍数")
    liquidation_price: float = Field(..., description="清算价格")
    margin_used: float = Field(..., description="已用保证金")
    update_time: int = Field(..., description="更新时间（Unix时间戳，毫秒）")

    class Config:
        json_schema_extra = {
            "example": {
                "symbol": "BTCUSDT",
                "side": "long",
                "quantity": 0.5,
                "entry_price": 45000.0,
                "mark_price": 46000.0,
                "unrealized_pnl": 500.0,
                "unrealized_pnl_pct": 2.22,
                "leverage": 5,
                "liquidation_price": 40500.0,
                "margin_used": 500.0,
                "update_time": 1704067200000,
            }
        }


class OIData(BaseModel):
    """持仓量数据。"""

    latest: float = Field(..., description="最新持仓量")
    average: float = Field(..., description="平均持仓量")


class IntradayData(BaseModel):
    """日内数据（3分钟K线）。"""

    mid_prices: List[float] = Field(..., description="中间价列表")
    ema20_values: List[float] = Field(..., description="EMA20值列表")
    macd_values: List[float] = Field(..., description="MACD值列表")
    rsi7_values: List[float] = Field(..., description="RSI7值列表")
    rsi14_values: List[float] = Field(..., description="RSI14值列表")


class LongerTermData(BaseModel):
    """长期数据（4小时K线）。"""

    ema20: float = Field(..., description="EMA20")
    ema50: float = Field(..., description="EMA50")
    atr3: float = Field(..., description="ATR3")
    atr14: float = Field(..., description="ATR14")
    current_volume: float = Field(..., description="当前成交量")
    average_volume: float = Field(..., description="平均成交量")
    macd_values: List[float] = Field(..., description="MACD值列表")
    rsi14_values: List[float] = Field(..., description="RSI14值列表")


class MarketData(BaseModel):
    """市场数据。

    包含价格、技术指标、持仓量等完整市场信息。
    """

    symbol: str = Field(..., description="交易对")
    current_price: float = Field(..., description="当前价格")
    price_change_1h: float = Field(..., description="1小时价格变化")
    price_change_4h: float = Field(..., description="4小时价格变化")
    current_ema20: float = Field(..., description="当前EMA20")
    current_macd: float = Field(..., description="当前MACD")
    current_rsi7: float = Field(..., description="当前RSI7")
    open_interest: Optional[OIData] = Field(None, description="持仓量数据")
    funding_rate: float = Field(..., description="资金费率")
    intraday_series: Optional[IntradayData] = Field(None, description="日内数据")
    longer_term_context: Optional[LongerTermData] = Field(None, description="长期数据")


class Decision(BaseModel):
    """AI交易决策。

    包含交易动作、仓位大小、止损止盈等决策信息。
    """

    symbol: str = Field(..., description="交易对")
    action: str = Field(
        ...,
        pattern="^(open_long|open_short|close_long|close_short|hold|wait)$",
        description="交易动作",
    )
    leverage: Optional[int] = Field(None, ge=1, le=125, description="杠杆倍数")
    position_size_usd: Optional[float] = Field(None, gt=0, description="仓位大小（USD）")
    stop_loss: Optional[float] = Field(None, gt=0, description="止损价格")
    take_profit: Optional[float] = Field(None, gt=0, description="止盈价格")
    confidence: Optional[int] = Field(None, ge=0, le=100, description="信心度（0-100）")
    risk_usd: Optional[float] = Field(None, ge=0, description="风险金额（USD）")
    reasoning: str = Field(..., description="决策理由")

    class Config:
        json_schema_extra = {
            "example": {
                "symbol": "BTCUSDT",
                "action": "open_long",
                "leverage": 5,
                "position_size_usd": 5000.0,
                "stop_loss": 44000.0,
                "take_profit": 48000.0,
                "confidence": 85,
                "risk_usd": 300.0,
                "reasoning": "突破关键阻力位+MACD金叉+成交量放大",
            }
        }


class FullDecision(BaseModel):
    """完整AI决策（包含思维链）。

    包含用户输入、AI思维链分析过程和最终决策列表。
    """

    user_prompt: str = Field(..., description="用户输入的Prompt")
    cot_trace: str = Field(..., description="AI思维链分析过程")
    decisions: List[Decision] = Field(..., description="交易决策列表")
    timestamp: datetime = Field(..., description="决策时间戳")

    class Config:
        json_schema_extra = {
            "example": {
                "user_prompt": "分析BTC和ETH的市场情况",
                "cot_trace": "正在分析市场数据...\n计算技术指标...\n评估风险...",
                "decisions": [
                    {
                        "symbol": "BTCUSDT",
                        "action": "open_long",
                        "leverage": 5,
                        "position_size_usd": 5000.0,
                        "reasoning": "突破关键阻力位+MACD金叉",
                    }
                ],
                "timestamp": "2025-01-07T12:00:00Z",
            }
        }


# ============================================================================
# 通用响应模型
# ============================================================================


class MessageResponse(BaseModel):
    """通用消息响应。"""

    message: str = Field(..., description="响应消息")
    success: bool = Field(True, description="是否成功")

    class Config:
        json_schema_extra = {"example": {"message": "操作成功", "success": True}}


class ErrorResponse(BaseModel):
    """错误响应。"""

    error: str = Field(..., description="错误码")
    message: str = Field(..., description="错误消息")
    details: Optional[dict] = Field(None, description="错误详情")

    class Config:
        json_schema_extra = {
            "example": {
                "error": "INVALID_REQUEST",
                "message": "请求参数无效",
                "details": {"field": "email", "reason": "邮箱格式不正确"},
            }
        }
