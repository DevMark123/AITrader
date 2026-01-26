"""日志配置模块。

基于 loguru 的日志系统配置。
支持控制台彩色输出、文件轮转、异步日志等功能。
"""

import sys
from pathlib import Path
from typing import Literal

from loguru import logger

from app.config import settings


# ============================================================================
# 日志配置
# ============================================================================

def setup_logger(
    log_level: str | None = None,
    log_dir: str | None = None,
    enable_console: bool = True,
    enable_file: bool = True,
) -> None:
    """配置日志系统。

    Args:
        log_level: 日志级别 (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        log_dir: 日志文件目录
        enable_console: 是否启用控制台输出
        enable_file: 是否启用文件输出

    Examples:
        >>> setup_logger()
        >>> logger.info("系统启动")
        >>> logger.error("发生错误", detail="具体错误信息")
    """
    # 移除默认处理器
    logger.remove()

    # 使用配置或默认值
    level = log_level or settings.LOG_LEVEL
    log_path = Path(log_dir or settings.LOG_DIR)
    log_path.mkdir(parents=True, exist_ok=True)

    # 控制台输出（彩色）
    if enable_console:
        logger.add(
            sys.stderr,
            format=(
                "<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> | "
                "<level>{level: <8}</level> | "
                "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> | "
                "<level>{message}</level>"
            ),
            level=level,
            colorize=True,
            backtrace=True,
            diagnose=True,
        )

    # 创建api子目录用于应用日志
    api_log_path = log_path / "api"
    api_log_path.mkdir(parents=True, exist_ok=True)

    # 文件输出（普通日志）
    if enable_file:
        logger.add(
            api_log_path / "app_{time:YYYY-MM-DD}.log",
            format="{time:YYYY-MM-DD HH:mm:ss.SSS} | {level: <8} | {name}:{function}:{line} | {message}",
            level=level,
            rotation="00:00",  # 每天午夜轮转
            retention="30 days",  # 保留30天
            compression="zip",  # 压缩旧日志
            encoding="utf-8",
            enqueue=True,  # 异步写入
            backtrace=True,
            diagnose=True,
        )

    # 错误日志单独记录
    if enable_file:
        logger.add(
            api_log_path / "error_{time:YYYY-MM-DD}.log",
            format="{time:YYYY-MM-DD HH:mm:ss.SSS} | {level: <8} | {name}:{function}:{line} | {message}\n{exception}",
            level="ERROR",
            rotation="00:00",
            retention="90 days",  # 错误日志保留90天
            compression="zip",
            encoding="utf-8",
            enqueue=True,
            backtrace=True,
            diagnose=True,
        )

    # 决策日志（交易决策专用）
    if settings.DECISION_LOG_ENABLED:
        decision_log_path = log_path / "decisions"
        decision_log_path.mkdir(parents=True, exist_ok=True)

        logger.add(
            decision_log_path / "trading_{time:YYYY-MM-DD}.log",
            format="{time:YYYY-MM-DD HH:mm:ss.SSS} | {message}",
            level="INFO",
            filter=lambda record: "trading_decision" in record["extra"],
            rotation="00:00",
            retention=f"{settings.DECISION_LOG_RETENTION_DAYS} days",
            compression="zip",
            encoding="utf-8",
            enqueue=True,
        )

    logger.info(f"日志系统初始化完成 - Level: {level}, Dir: {log_path}")


# ============================================================================
# 决策日志专用函数
# ============================================================================

def log_trading_decision(
    symbol: str,
    action: str,
    confidence: float,
    reason: str,
    metadata: dict | None = None,
) -> None:
    """记录交易决策。

    Args:
        symbol: 交易对符号
        action: 交易动作 (open_long, open_short, close_long, close_short, hold)
        confidence: 置信度 (0.0 - 1.0)
        reason: 决策原因
        metadata: 额外元数据

    Examples:
        >>> log_trading_decision(
        ...     "BTCUSDT",
        ...     "open_long",
        ...     0.85,
        ...     "RSI超卖+MACD金叉",
        ...     {"rsi": 28, "macd": "bullish"}
        ... )
    """
    extra_data = {
        "symbol": symbol,
        "action": action,
        "confidence": f"{confidence:.2%}",
        "reason": reason,
    }

    if metadata:
        extra_data.update(metadata)

    logger.bind(trading_decision=True).info(
        f"Decision: {symbol} | {action} | Confidence: {confidence:.2%} | Reason: {reason}"
    )


def log_ai_response(
    provider: str,
    model: str,
    prompt_tokens: int,
    completion_tokens: int,
    total_tokens: int,
    duration_ms: float,
) -> None:
    """记录AI响应统计。

    Args:
        provider: AI提供商 (openai, anthropic, etc.)
        model: 模型名称
        prompt_tokens: 输入token数
        completion_tokens: 输出token数
        total_tokens: 总token数
        duration_ms: 响应时间（毫秒）
    """
    logger.info(
        f"AI Response: {provider}/{model} | "
        f"Tokens: {prompt_tokens}+{completion_tokens}={total_tokens} | "
        f"Duration: {duration_ms:.2f}ms"
    )


def log_trade_execution(
    exchange: str,
    symbol: str,
    side: str,
    quantity: float,
    price: float,
    order_id: str,
    status: str,
) -> None:
    """记录交易执行。

    Args:
        exchange: 交易所名称
        symbol: 交易对
        side: 方向 (BUY/SELL)
        quantity: 数量
        price: 价格
        order_id: 订单ID
        status: 订单状态
    """
    logger.info(
        f"Trade Executed: {exchange} | {symbol} | {side} | "
        f"Qty: {quantity} | Price: ${price:.2f} | OrderID: {order_id} | Status: {status}"
    )


# ============================================================================
# 性能日志
# ============================================================================

def log_performance(
    operation: str,
    duration_ms: float,
    metadata: dict | None = None,
) -> None:
    """记录性能指标。

    Args:
        operation: 操作名称
        duration_ms: 耗时（毫秒）
        metadata: 额外元数据

    Examples:
        >>> log_performance("database_query", 125.5, {"query": "SELECT * FROM users"})
    """
    msg = f"Performance: {operation} | Duration: {duration_ms:.2f}ms"

    if metadata:
        metadata_str = " | ".join([f"{k}={v}" for k, v in metadata.items()])
        msg += f" | {metadata_str}"

    logger.debug(msg)


# ============================================================================
# 异常日志
# ============================================================================

def log_exception(
    exception: Exception,
    context: str | None = None,
    notify: bool = False,
) -> None:
    """记录异常信息。

    Args:
        exception: 异常对象
        context: 上下文信息
        notify: 是否发送通知（预留功能）

    Examples:
        >>> try:
        ...     risky_operation()
        ... except Exception as e:
        ...     log_exception(e, context="执行高风险操作")
    """
    msg = f"Exception: {type(exception).__name__}: {str(exception)}"

    if context:
        msg = f"{context} - {msg}"

    logger.error(msg, exc_info=exception)

    if notify:
        # TODO: 实现通知功能（邮件、钉钉、企业微信等）
        logger.warning("通知功能尚未实现")


# ============================================================================
# 初始化
# ============================================================================

# 自动初始化日志系统
setup_logger()
