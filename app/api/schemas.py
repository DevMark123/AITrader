"""API请求和响应的schemas定义。"""

from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field


# ============================================================================
# 通用响应格式
# ============================================================================

class APIResponse(BaseModel):
    """统一API响应格式。"""
    success: bool = Field(..., description="请求是否成功")
    message: str = Field(..., description="响应消息")
    data: Optional[dict] = Field(None, description="响应数据")


class ErrorResponse(BaseModel):
    """错误响应格式。"""
    success: bool = False
    message: str
    error_code: Optional[str] = None
    details: Optional[dict] = None


# ============================================================================
# 交易相关schemas
# ============================================================================

class TradingStatus(BaseModel):
    """交易状态。"""
    is_running: bool = Field(..., description="是否正在运行")
    start_time: Optional[datetime] = Field(None, description="启动时间")
    uptime_seconds: Optional[float] = Field(None, description="运行时长(秒)")
    cycle_count: int = Field(0, description="循环次数")
    last_decision_time: Optional[datetime] = Field(None, description="最后决策时间")


class PositionInfo(BaseModel):
    """持仓信息。"""
    symbol: str = Field(..., description="交易对")
    side: str = Field(..., description="方向: long/short")
    entry_price: float = Field(..., description="入场价格")
    mark_price: float = Field(..., description="标记价格")
    quantity: float = Field(..., description="数量")
    leverage: int = Field(..., description="杠杆倍数")
    unrealized_pnl: float = Field(..., description="未实现盈亏")
    unrealized_pnl_pct: float = Field(..., description="未实现盈亏百分比")
    margin_used: float = Field(..., description="占用保证金")
    liquidation_price: float = Field(..., description="强平价格")
    update_time: int = Field(..., description="更新时间戳")


class BalanceInfo(BaseModel):
    """余额信息。"""
    total_equity: float = Field(..., description="总净值")
    available_balance: float = Field(..., description="可用余额")
    total_pnl: float = Field(..., description="总盈亏")
    total_pnl_pct: float = Field(..., description="总盈亏百分比")
    margin_used: float = Field(..., description="已用保证金")
    margin_used_pct: float = Field(..., description="保证金使用率")
    position_count: int = Field(..., description="持仓数量")


class TraderInfo(BaseModel):
    """交易员信息。"""
    id: str = Field(..., description="交易员ID")
    name: str = Field(..., description="交易员名称")
    status: str = Field(..., description="状态: active/inactive")
    config: Optional[dict] = Field(None, description="配置信息")
    created_at: datetime = Field(..., description="创建时间")
    updated_at: Optional[datetime] = Field(None, description="更新时间")


class CreateTraderRequest(BaseModel):
    """创建交易员请求。"""
    name: str = Field(..., min_length=1, max_length=100, description="交易员名称")
    config: Optional[dict] = Field(None, description="配置信息")


class StartTradingRequest(BaseModel):
    """启动交易请求。"""
    trader_id: Optional[str] = Field(None, description="交易员ID，不指定则使用默认")
    config: Optional[dict] = Field(None, description="临时配置覆盖")


# ============================================================================
# 市场数据相关schemas
# ============================================================================

class MarketDataInfo(BaseModel):
    """市场数据信息。"""
    symbol: str = Field(..., description="交易对")
    price: float = Field(..., description="当前价格")
    price_change_1h: float = Field(..., description="1小时价格变化百分比")
    price_change_4h: float = Field(..., description="4小时价格变化百分比")
    price_change_24h: float = Field(..., description="24小时价格变化百分比")
    volume_24h: float = Field(..., description="24小时成交量")
    high_24h: float = Field(..., description="24小时最高价")
    low_24h: float = Field(..., description="24小时最低价")
    open_interest: Optional[float] = Field(None, description="持仓量")
    funding_rate: Optional[float] = Field(None, description="资金费率")
    mark_price: Optional[float] = Field(None, description="标记价格")
    index_price: Optional[float] = Field(None, description="指数价格")
    timestamp: Optional[int] = Field(None, description="数据时间戳")


class KlineData(BaseModel):
    """K线数据。"""
    timestamp: int = Field(..., description="时间戳")
    open: float = Field(..., description="开盘价")
    high: float = Field(..., description="最高价")
    low: float = Field(..., description="最低价")
    close: float = Field(..., description="收盘价")
    volume: float = Field(..., description="成交量")
    close_time: Optional[int] = Field(None, description="收盘时间")
    quote_volume: Optional[float] = Field(None, description="成交额")
    trades: Optional[int] = Field(None, description="成交笔数")


class GetKlinesRequest(BaseModel):
    """获取K线请求。"""
    interval: str = Field("15m", description="K线间隔: 1m, 3m, 5m, 15m, 30m, 1h, 4h, 1d")
    limit: int = Field(100, ge=1, le=1000, description="返回数量(1-1000)")


# ============================================================================
# 管理相关schemas
# ============================================================================

class ConfigInfo(BaseModel):
    """配置信息。"""
    account_equity: float = Field(..., description="账户净值")
    btc_eth_leverage: int = Field(..., description="BTC/ETH杠杆上限")
    altcoin_leverage: int = Field(..., description="山寨币杠杆上限")
    max_positions: int = Field(..., description="最大持仓数")
    cycle_interval_seconds: int = Field(..., description="循环间隔(秒)")
    ai_provider: str = Field(..., description="AI提供商")
    custom_strategy: Optional[str] = Field(None, description="自定义策略")


class UpdateConfigRequest(BaseModel):
    """更新配置请求。"""
    account_equity: Optional[float] = Field(None, gt=0)
    btc_eth_leverage: Optional[int] = Field(None, ge=1, le=125)
    altcoin_leverage: Optional[int] = Field(None, ge=1, le=125)
    max_positions: Optional[int] = Field(None, ge=1, le=10)
    cycle_interval_seconds: Optional[int] = Field(None, ge=10, le=3600)
    ai_provider: Optional[str] = Field(None)
    custom_strategy: Optional[str] = Field(None)


class LogEntry(BaseModel):
    """日志条目。"""
    timestamp: datetime = Field(..., description="时间戳")
    level: str = Field(..., description="日志级别")
    module: str = Field(..., description="模块")
    message: str = Field(..., description="日志消息")


class GetLogsRequest(BaseModel):
    """获取日志请求。"""
    level: Optional[str] = Field(None, description="日志级别: DEBUG/INFO/WARNING/ERROR")
    limit: int = Field(100, ge=1, le=1000, description="返回数量")
    module: Optional[str] = Field(None, description="模块名称")
    start_time: Optional[datetime] = Field(None, description="开始时间")
    end_time: Optional[datetime] = Field(None, description="结束时间")


# ============================================================================
# 支持的币种列表
# ============================================================================

class SymbolInfo(BaseModel):
    """币种信息。"""
    symbol: str = Field(..., description="交易对")
    base_asset: str = Field(..., description="基础资产")
    quote_asset: str = Field(..., description="计价资产")
    status: str = Field(..., description="状态")


# ============================================================================
# 决策和历史相关schemas
# ============================================================================

class DecisionDetail(BaseModel):
    """单个决策详情。"""
    symbol: str = Field(..., description="交易对")
    action: str = Field(..., description="操作: open_long/open_short/close/hold")
    confidence: float = Field(..., description="置信度 0-1")
    reason: str = Field(..., description="决策理由")


class DecisionRecord(BaseModel):
    """决策记录。"""
    timestamp: datetime = Field(..., description="决策时间")
    cycle_number: int = Field(..., description="周期编号")
    decisions: Optional[List[DecisionDetail]] = Field(default_factory=list, description="决策列表")
    raw_response: Optional[str] = Field(None, description="AI原始响应")


class EquityHistoryPoint(BaseModel):
    """权益历史点。"""
    timestamp: int = Field(..., description="时间戳")
    equity: float = Field(..., description="净值")
    pnl: float = Field(default=0.0, description="累计盈亏")
    pnl_pct: float = Field(default=0.0, description="累计盈亏百分比")


class PerformanceMetrics(BaseModel):
    """性能指标。"""
    total_cycles: int = Field(default=0, description="总周期数")
    total_decisions: int = Field(default=0, description="总决策数")
    total_trades: int = Field(default=0, description="总交易数")
    winning_trades: int = Field(default=0, description="盈利交易数")
    losing_trades: int = Field(default=0, description="亏损交易数")
    win_rate: float = Field(default=0.0, description="胜率")
    total_pnl: float = Field(default=0.0, description="总盈亏")
    total_pnl_pct: float = Field(default=0.0, description="总盈亏百分比")
    max_drawdown: float = Field(default=0.0, description="最大回撤")
    max_drawdown_pct: float = Field(default=0.0, description="最大回撤百分比")
    sharpe_ratio: Optional[float] = Field(None, description="夏普比率")
    avg_holding_time: Optional[float] = Field(None, description="平均持仓时间(小时)")
    start_time: Optional[datetime] = Field(None, description="开始时间")
    end_time: Optional[datetime] = Field(None, description="结束时间")


# ============================================================================
# 导出所有schemas
# ============================================================================

__all__ = [
    # 通用
    "APIResponse",
    "ErrorResponse",
    # 交易
    "TradingStatus",
    "PositionInfo",
    "BalanceInfo",
    "TraderInfo",
    "CreateTraderRequest",
    "StartTradingRequest",
    # 决策和历史
    "DecisionDetail",
    "DecisionRecord",
    "EquityHistoryPoint",
    "PerformanceMetrics",
    # 市场数据
    "MarketDataInfo",
    "KlineData",
    "GetKlinesRequest",
    # 管理
    "ConfigInfo",
    "UpdateConfigRequest",
    "LogEntry",
    "GetLogsRequest",
    # 币种
    "SymbolInfo",
]
