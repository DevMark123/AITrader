"""SQLAlchemy 数据库模型定义。

NoFX AI Trading System 数据库表结构。
包含用户、AI模型、交易所、交易员、系统配置等核心模型。
"""

from datetime import datetime
from typing import Optional
from uuid import uuid4

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    Index,
)
from sqlalchemy.orm import relationship

from app.database import Base


# ============================================================================
# User - 用户表
# ============================================================================


class User(Base):
    """用户表。

    存储用户账户信息，包括登录凭证和OTP配置。
    每个用户可以有多个AI模型、交易所配置和交易员。

    Attributes:
        id: 用户唯一标识（UUID格式）
        email: 登录邮箱（唯一）
        password_hash: bcrypt哈希后的密码
        otp_secret: OTP密钥（Base32编码）
        otp_verified: 是否已验证OTP
        created_at: 账户创建时间
        updated_at: 最后更新时间
    """

    __tablename__ = "users"

    # 基础字段
    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    email = Column(String(255), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)

    # OTP字段
    otp_secret = Column(String(255), nullable=True)
    otp_verified = Column(Boolean, default=False, nullable=False)

    # 时间戳
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(
        DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False,
    )

    # 关系
    ai_models = relationship(
        "AIModel",
        back_populates="user",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    exchanges = relationship(
        "Exchange",
        back_populates="user",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    traders = relationship(
        "Trader",
        back_populates="user",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    # 索引
    __table_args__ = (Index("ix_users_email", "email"),)

    def __repr__(self) -> str:
        return f"<User(id={self.id}, email={self.email})>"


# ============================================================================
# AIModel - AI模型配置表
# ============================================================================


class AIModel(Base):
    """AI模型配置表。

    存储用户配置的AI模型信息，包括提供商和API密钥。
    预置模型：deepseek, qwen
    用户自定义：{user_id}_{provider}

    Attributes:
        id: 模型唯一标识
        user_id: 所属用户ID（外键）
        name: 显示名称
        provider: AI提供商（deepseek/qwen/custom）
        enabled: 是否启用
        api_key: API密钥（加密存储）
        created_at: 创建时间
        updated_at: 最后更新时间
    """

    __tablename__ = "ai_models"

    # 基础字段
    id = Column(String(255), primary_key=True)  # e.g., "deepseek", "qwen", "user123_custom"
    user_id = Column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name = Column(String(255), nullable=False)  # 显示名称
    provider = Column(String(50), nullable=False)  # deepseek, qwen, custom

    # 配置
    enabled = Column(Boolean, default=False, nullable=False)
    api_key = Column(Text, nullable=True)

    # 时间戳
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(
        DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False,
    )

    # 关系
    user = relationship("User", back_populates="ai_models")
    traders = relationship(
        "Trader",
        back_populates="ai_model",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    # 索引
    __table_args__ = (Index("ix_ai_models_user_id", "user_id"),)

    def __repr__(self) -> str:
        return f"<AIModel(id={self.id}, provider={self.provider}, enabled={self.enabled})>"


# ============================================================================
# Exchange - 交易所配置表
# ============================================================================


class Exchange(Base):
    """交易所配置表。

    存储用户的交易所API配置信息。
    支持币安期货、Hyperliquid DEX、Aster DEX。

    Attributes:
        id: 交易所唯一标识
        user_id: 所属用户ID（外键）
        name: 显示名称
        type: 交易所类型（binance/hyperliquid/aster）
        enabled: 是否启用
        api_key: API密钥
        secret_key: API密钥（私钥）
        testnet: 是否使用测试网
        hyperliquid_wallet_addr: Hyperliquid钱包地址
        aster_user: Aster主钱包地址
        aster_signer: Aster API钱包地址
        aster_private_key: Aster API钱包私钥
        created_at: 创建时间
        updated_at: 最后更新时间
    """

    __tablename__ = "exchanges"

    # 基础字段
    id = Column(String(255), primary_key=True)  # e.g., "binance", "hyperliquid"
    user_id = Column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name = Column(String(255), nullable=False)  # 显示名称
    type = Column(String(50), nullable=False)  # binance, hyperliquid, aster

    # API配置
    enabled = Column(Boolean, default=False, nullable=False)
    api_key = Column(Text, nullable=True)
    secret_key = Column(Text, nullable=True)
    testnet = Column(Boolean, default=False, nullable=False)

    # Hyperliquid特定字段
    hyperliquid_wallet_addr = Column(String(255), nullable=True)

    # Aster特定字段
    aster_user = Column(String(255), nullable=True)  # 主钱包地址
    aster_signer = Column(String(255), nullable=True)  # API钱包地址
    aster_private_key = Column(Text, nullable=True)  # API钱包私钥

    # 时间戳
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(
        DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False,
    )

    # 关系
    user = relationship("User", back_populates="exchanges")
    traders = relationship(
        "Trader",
        back_populates="exchange",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    # 索引
    __table_args__ = (Index("ix_exchanges_user_id", "user_id"),)

    def __repr__(self) -> str:
        return f"<Exchange(id={self.id}, type={self.type}, enabled={self.enabled})>"


# ============================================================================
# Trader - 交易员配置表
# ============================================================================


class Trader(Base):
    """交易员配置表。

    存储用户创建的AI交易员配置。
    每个交易员关联一个AI模型和一个交易所。

    Attributes:
        id: 交易员唯一标识（UUID）
        user_id: 所属用户ID（外键）
        name: 显示名称
        ai_model_id: AI模型ID（外键）
        exchange_id: 交易所ID（外键）
        initial_balance: 初始资金（USDT）
        scan_interval_minutes: 扫描间隔（分钟）
        is_running: 是否正在运行
        custom_prompt: 自定义交易策略Prompt
        override_base_prompt: 是否覆盖基础Prompt
        created_at: 创建时间
        updated_at: 最后更新时间
    """

    __tablename__ = "traders"

    # 基础字段
    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    user_id = Column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name = Column(String(255), nullable=False)  # 显示名称

    # 关联
    ai_model_id = Column(
        String(255),
        ForeignKey("ai_models.id", ondelete="RESTRICT"),
        nullable=False,
    )
    exchange_id = Column(
        String(255),
        ForeignKey("exchanges.id", ondelete="RESTRICT"),
        nullable=False,
    )

    # 交易配置
    initial_balance = Column(Float, nullable=False)  # 初始资金（USDT）
    scan_interval_minutes = Column(Integer, default=3, nullable=False)  # 扫描间隔（分钟）
    is_running = Column(Boolean, default=False, nullable=False)  # 是否正在运行

    # 自定义策略
    custom_prompt = Column(Text, nullable=True)  # 自定义交易策略Prompt
    override_base_prompt = Column(Boolean, default=False, nullable=False)  # 是否覆盖基础Prompt

    # 时间戳
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(
        DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False,
    )

    # 关系
    user = relationship("User", back_populates="traders")
    ai_model = relationship("AIModel", back_populates="traders")
    exchange = relationship("Exchange", back_populates="traders")
    decisions = relationship("Decision", back_populates="trader", cascade="all, delete-orphan")

    # 索引
    __table_args__ = (
        Index("ix_traders_user_id", "user_id"),
        Index("ix_traders_ai_model_id", "ai_model_id"),
        Index("ix_traders_exchange_id", "exchange_id"),
    )

    def __repr__(self) -> str:
        return f"<Trader(id={self.id}, name={self.name}, is_running={self.is_running})>"


# ============================================================================
# SystemConfig - 系统配置表
# ============================================================================


class SystemConfig(Base):
    """系统配置表（键值对存储）。

    存储系统级别的配置项。
    使用键值对结构，方便动态配置。

    Attributes:
        key: 配置键（主键）
        value: 配置值（JSON字符串）
        updated_at: 最后更新时间
    """

    __tablename__ = "system_config"

    key = Column(String(255), primary_key=True)
    value = Column(Text, nullable=False)
    updated_at = Column(
        DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False,
    )

    def __repr__(self) -> str:
        return f"<SystemConfig(key={self.key}, value={self.value})>"


# ============================================================================
# 默认系统配置
# ============================================================================


DEFAULT_SYSTEM_CONFIGS = {
    "api_server_port": "8080",  # API服务器端口
    "use_default_coins": "true",  # 使用默认主流币种
    "coin_pool_api_url": "",  # AI500 API URL
    "oi_top_api_url": "",  # OI Top API URL
    "jwt_secret": "",  # JWT密钥
    "admin_mode": "true",  # 管理员模式（无需登录）
    "btc_eth_leverage": "5",  # BTC/ETH默认杠杆
    "altcoin_leverage": "3",  # 山寨币默认杠杆
    "max_positions": "3",  # 最大持仓数量
    "min_risk_reward_ratio": "0.333",  # 最小风险回报比（1:3）
    "min_liquidity_usd": "15000000",  # 最小流动性要求（USD）
}


# ============================================================================
# Decision - AI决策记录表
# ============================================================================


class Decision(Base):
    """AI决策记录表。

    存储交易员的AI决策历史，包括决策内容、时间、执行状态等。

    Attributes:
        id: 决策唯一标识（UUID格式）
        trader_id: 关联的交易员ID
        user_id: 所属用户ID
        cycle_number: 周期编号
        timestamp: 决策时间戳
        decisions: 决策列表（JSON格式）
        raw_response: AI原始响应文本
        executed_count: 已执行的决策数量
        status: 决策状态（pending/executed/failed）
        error_message: 错误信息（如果有）
        created_at: 记录创建时间
    """

    __tablename__ = "decisions"

    # 主键和关联
    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    trader_id = Column(String(36), ForeignKey("traders.id"), nullable=False)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False)

    # 决策信息
    cycle_number = Column(Integer, nullable=False, default=1)
    timestamp = Column(DateTime, default=datetime.utcnow, nullable=False)

    # 决策内容（JSON格式存储）
    decisions = Column(Text, nullable=False)  # JSON字符串
    raw_response = Column(Text, nullable=True)  # AI完整响应

    # 执行状态
    executed_count = Column(Integer, nullable=False, default=0)
    status = Column(String(20), nullable=False, default="pending")  # pending, executed, failed
    error_message = Column(Text, nullable=True)

    # 时间戳
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    # 索引
    __table_args__ = (
        Index("idx_decision_trader", "trader_id"),
        Index("idx_decision_user", "user_id"),
        Index("idx_decision_timestamp", "timestamp"),
        Index("idx_decision_cycle", "trader_id", "cycle_number"),
    )

    # 关系
    trader = relationship("Trader", back_populates="decisions")
    user = relationship("User")

    def __repr__(self) -> str:
        return f"<Decision(id={self.id}, trader_id={self.trader_id}, cycle={self.cycle_number}, status={self.status})>"


# ============================================================================
# Trade - 交易记录表
# ============================================================================


class Trade(Base):
    """交易记录表。

    存储每笔完整的交易记录，包括开仓、平仓、盈亏等信息。
    用于计算性能指标（夏普比率、最大回撤等）。

    Attributes:
        id: 交易唯一标识（UUID格式）
        trader_id: 关联的交易员ID
        user_id: 所属用户ID
        symbol: 交易对符号
        side: 交易方向（long/short）
        entry_price: 开仓价格
        entry_time: 开仓时间
        quantity: 交易数量
        leverage: 杠杆倍数
        exit_price: 平仓价格（NULL表示持仓中）
        exit_time: 平仓时间
        exit_reason: 平仓原因（manual/stop_loss/take_profit/liquidation）
        pnl: 盈亏金额
        pnl_pct: 盈亏百分比
        commission: 手续费
        stop_loss_price: 止损价格
        take_profit_price: 止盈价格
        created_at: 记录创建时间
        updated_at: 最后更新时间
    """

    __tablename__ = "trades"

    # 主键和关联
    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    trader_id = Column(String(36), ForeignKey("traders.id"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)

    # 交易基本信息
    symbol = Column(String(50), nullable=False, index=True)
    side = Column(String(10), nullable=False)  # long/short

    # 开仓信息
    entry_price = Column(Float, nullable=False)
    entry_time = Column(DateTime, nullable=False)
    quantity = Column(Float, nullable=False)
    leverage = Column(Integer, nullable=False)

    # 平仓信息
    exit_price = Column(Float, nullable=True)  # NULL表示持仓中
    exit_time = Column(DateTime, nullable=True)
    exit_reason = Column(String(50), nullable=True)  # manual/stop_loss/take_profit/liquidation

    # 盈亏信息
    pnl = Column(Float, nullable=True)  # 平仓后计算
    pnl_pct = Column(Float, nullable=True)  # 百分比
    commission = Column(Float, default=0)  # 手续费

    # 止损/止盈设置
    stop_loss_price = Column(Float, nullable=True)
    take_profit_price = Column(Float, nullable=True)

    # 时间戳
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(
        DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False,
    )

    # 索引
    __table_args__ = (
        Index("idx_trade_trader", "trader_id"),
        Index("idx_trade_symbol", "symbol"),
        Index("idx_trade_status", "exit_time"),  # NULL表示持仓中
        Index("idx_trade_user", "user_id"),
    )

    # 关系
    trader = relationship("Trader")
    user = relationship("User")
    orders = relationship("Order", back_populates="trade", cascade="all, delete-orphan")

    def __repr__(self) -> str:
        status = "持仓中" if self.exit_price is None else "已平仓"
        return f"<Trade(id={self.id}, symbol={self.symbol}, side={self.side}, status={status})>"


# ============================================================================
# Order - 订单记录表
# ============================================================================


class Order(Base):
    """订单记录表。

    跟踪所有订单状态，包括挂单、成交、取消等。
    用于检测被动成交事件。

    Attributes:
        id: 订单唯一标识（UUID格式）
        trader_id: 关联的交易员ID
        user_id: 所属用户ID
        trade_id: 关联的交易ID
        exchange_order_id: 交易所订单ID
        symbol: 交易对符号
        side: 订单方向（BUY/SELL）
        order_type: 订单类型（MARKET/LIMIT/STOP_MARKET/STOP_LIMIT）
        price: LIMIT订单价格
        stop_price: STOP订单触发价
        quantity: 订单数量
        filled_quantity: 已成交数量
        avg_fill_price: 平均成交价
        status: 订单状态（open/filled/partially_filled/canceled/failed/rejected）
        order_category: 订单类型（entry/exit/stop_loss/take_profit）
        created_at: 订单创建时间
        filled_at: 成交时间
        canceled_at: 取消时间
        error_message: 错误信息
    """

    __tablename__ = "orders"

    # 主键和关联
    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    trader_id = Column(String(36), ForeignKey("traders.id"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    trade_id = Column(String(36), ForeignKey("trades.id"), nullable=True, index=True)

    # 订单基本信息
    exchange_order_id = Column(String(100), nullable=True, index=True)
    symbol = Column(String(50), nullable=False)
    side = Column(String(10), nullable=False)  # BUY/SELL
    order_type = Column(String(20), nullable=False)  # MARKET/LIMIT/STOP_MARKET/STOP_LIMIT

    # 订单价格和数量
    price = Column(Float, nullable=True)  # LIMIT订单价格
    stop_price = Column(Float, nullable=True)  # STOP订单触发价
    quantity = Column(Float, nullable=False)
    filled_quantity = Column(Float, default=0)  # 已成交数量
    avg_fill_price = Column(Float, nullable=True)  # 平均成交价

    # 订单状态
    status = Column(String(20), nullable=False, default="open", index=True)  # open/filled/partially_filled/canceled/failed/rejected
    order_category = Column(String(30), nullable=False)  # entry/exit/stop_loss/take_profit

    # 时间戳
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    filled_at = Column(DateTime, nullable=True)
    canceled_at = Column(DateTime, nullable=True)

    # 错误信息
    error_message = Column(Text, nullable=True)

    # 索引
    __table_args__ = (
        Index("idx_order_trader", "trader_id"),
        Index("idx_order_status", "status"),
        Index("idx_order_exchange_id", "exchange_order_id"),
        Index("idx_order_user", "user_id"),
    )

    # 关系
    trader = relationship("Trader")
    user = relationship("User")
    trade = relationship("Trade", back_populates="orders")

    def __repr__(self) -> str:
        return f"<Order(id={self.id}, symbol={self.symbol}, side={self.side}, type={self.order_type}, status={self.status})>"


# ============================================================================
# PerformanceSnapshot - 性能快照表
# ============================================================================


class PerformanceSnapshot(Base):
    """性能快照表。

    定期记录交易器的性能指标，用于趋势分析和AI决策。

    Attributes:
        id: 快照唯一标识（UUID）
        trader_id: 交易器ID（外键）
        snapshot_time: 快照时间戳
        total_equity: 账户总净值（余额 + 未实现盈亏）
        total_balance: 可用余额
        unrealized_pnl: 未实现盈亏
        realized_pnl: 已实现盈亏（累计）
        total_pnl: 总盈亏
        sharpe_ratio: 夏普比率
        win_rate: 胜率
        total_trades: 总交易次数
        winning_trades: 盈利交易次数
        max_drawdown_pct: 最大回撤百分比
        profit_factor: 盈亏比
        created_at: 记录创建时间
    """

    __tablename__ = "performance_snapshots"

    # 基础字段
    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    trader_id = Column(
        String(36),
        ForeignKey("traders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # 快照时间
    snapshot_time = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    # 余额信息
    total_equity = Column(Float, nullable=False)  # 账户总净值
    total_balance = Column(Float, nullable=False)  # 可用余额
    unrealized_pnl = Column(Float, default=0)  # 未实现盈亏
    realized_pnl = Column(Float, default=0)  # 已实现盈亏

    # 性能指标
    total_pnl = Column(Float, nullable=False)  # 总盈亏 = total_equity - initial_balance
    sharpe_ratio = Column(Float, nullable=True)  # 夏普比率
    win_rate = Column(Float, nullable=True)  # 胜率
    total_trades = Column(Integer, default=0)  # 总交易次数
    winning_trades = Column(Integer, default=0)  # 盈利交易次数
    max_drawdown_pct = Column(Float, nullable=True)  # 最大回撤百分比
    profit_factor = Column(Float, nullable=True)  # 盈亏比

    # 关系
    trader = relationship("Trader", backref="performance_snapshots")

    # 索引
    __table_args__ = (
        Index("ix_performance_snapshots_trader_time", "trader_id", "snapshot_time"),
    )

    def __repr__(self) -> str:
        return f"<PerformanceSnapshot(id={self.id}, trader_id={self.trader_id}, equity=${self.total_equity:.2f})>"
