"""辅助函数模块。

提供常用的工具函数，包括金额格式化、百分比计算、时间转换、符号标准化等。
"""

import asyncio
import functools
from datetime import datetime, timezone
from typing import Any, Callable, TypeVar

from app.utils.logger import logger


# ============================================================================
# 类型定义
# ============================================================================

T = TypeVar("T")
F = TypeVar("F", bound=Callable[..., Any])


# ============================================================================
# 金额和数字格式化
# ============================================================================

def format_currency(
    amount: float,
    decimals: int = 2,
    symbol: str = "$",
    compact: bool = False,
) -> str:
    """格式化金额。

    Args:
        amount: 金额数值
        decimals: 小数位数
        symbol: 货币符号
        compact: 是否使用紧凑格式（K/M/B）

    Returns:
        str: 格式化后的金额字符串

    Examples:
        >>> format_currency(1234.56)
        '$1,234.56'
        >>> format_currency(1500000, compact=True)
        '$1.50M'
        >>> format_currency(0.123456, decimals=4)
        '$0.1235'
    """
    if compact and abs(amount) >= 1_000_000_000:
        return f"{symbol}{amount / 1_000_000_000:.2f}B"
    elif compact and abs(amount) >= 1_000_000:
        return f"{symbol}{amount / 1_000_000:.2f}M"
    elif compact and abs(amount) >= 1_000:
        return f"{symbol}{amount / 1_000:.2f}K"

    return f"{symbol}{amount:,.{decimals}f}"


def format_percentage(
    value: float,
    decimals: int = 2,
    sign: bool = True,
) -> str:
    """格式化百分比。

    Args:
        value: 数值（如 0.15 表示 15%）
        decimals: 小数位数
        sign: 是否显示正负号

    Returns:
        str: 格式化后的百分比字符串

    Examples:
        >>> format_percentage(0.1523)
        '+15.23%'
        >>> format_percentage(-0.08)
        '-8.00%'
        >>> format_percentage(0.05, decimals=1)
        '+5.0%'
    """
    percentage = value * 100

    if sign and percentage > 0:
        return f"+{percentage:.{decimals}f}%"
    return f"{percentage:.{decimals}f}%"


def format_number(
    value: float,
    decimals: int = 2,
    thousands_sep: bool = True,
) -> str:
    """格式化数字。

    Args:
        value: 数值
        decimals: 小数位数
        thousands_sep: 是否使用千位分隔符

    Returns:
        str: 格式化后的数字字符串

    Examples:
        >>> format_number(1234567.89)
        '1,234,567.89'
        >>> format_number(1234.567, decimals=3)
        '1,234.567'
    """
    if thousands_sep:
        return f"{value:,.{decimals}f}"
    return f"{value:.{decimals}f}"


# ============================================================================
# 时间转换
# ============================================================================

def timestamp_to_datetime(
    timestamp: float | int,
    unit: str = "s",
    tz: timezone | None = None,
) -> datetime:
    """时间戳转日期时间对象。

    Args:
        timestamp: 时间戳
        unit: 单位（s=秒, ms=毫秒, us=微秒）
        tz: 时区，默认UTC

    Returns:
        datetime: 日期时间对象

    Examples:
        >>> timestamp_to_datetime(1672531200)
        datetime.datetime(2023, 1, 1, 0, 0, tzinfo=datetime.timezone.utc)
        >>> timestamp_to_datetime(1672531200000, unit="ms")
        datetime.datetime(2023, 1, 1, 0, 0, tzinfo=datetime.timezone.utc)
    """
    if tz is None:
        tz = timezone.utc

    if unit == "s":
        return datetime.fromtimestamp(timestamp, tz=tz)
    elif unit == "ms":
        return datetime.fromtimestamp(timestamp / 1000, tz=tz)
    elif unit == "us":
        return datetime.fromtimestamp(timestamp / 1_000_000, tz=tz)
    else:
        raise ValueError(f"不支持的unit参数: {unit}")


def datetime_to_timestamp(
    dt: datetime,
    unit: str = "s",
) -> int:
    """日期时间对象转时间戳。

    Args:
        dt: 日期时间对象
        unit: 单位（s=秒, ms=毫秒, us=微秒）

    Returns:
        int: 时间戳

    Examples:
        >>> datetime_to_timestamp(datetime(2023, 1, 1, tzinfo=timezone.utc))
        1672531200
        >>> datetime_to_timestamp(datetime(2023, 1, 1), unit="ms")
        1672531200000
    """
    timestamp = dt.timestamp()

    if unit == "s":
        return int(timestamp)
    elif unit == "ms":
        return int(timestamp * 1000)
    elif unit == "us":
        return int(timestamp * 1_000_000)
    else:
        raise ValueError(f"不支持的unit参数: {unit}")


def format_duration(
    seconds: float,
    style: str = "human",
) -> str:
    """格式化时长。

    Args:
        seconds: 秒数
        style: 格式风格（human, digital）

    Returns:
        str: 格式化后的时长字符串

    Examples:
        >>> format_duration(3665)
        '1h 1m 5s'
        >>> format_duration(3665, style="digital")
        '1:01:05'
        >>> format_duration(90)
        '1m 30s'
    """
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)

    if style == "digital":
        return f"{hours}:{minutes:02d}:{secs:02d}"
    else:
        parts = []
        if hours > 0:
            parts.append(f"{hours}h")
        if minutes > 0:
            parts.append(f"{minutes}m")
        if secs > 0 or not parts:
            parts.append(f"{secs}s")
        return " ".join(parts)


# ============================================================================
# 交易符号标准化
# ============================================================================

def normalize_symbol(
    symbol: str,
    exchange: str = "binance",
) -> str:
    """标准化交易对符号。

    Args:
        symbol: 交易对符号（如 "BTC", "BTC/USDT", "BTCUSDT"）
        exchange: 交易所名称

    Returns:
        str: 标准化后的符号（如 "BTCUSDT"）

    Examples:
        >>> normalize_symbol("BTC")
        'BTCUSDT'
        >>> normalize_symbol("BTC/USDT")
        'BTCUSDT'
        >>> normalize_symbol("btcusdt")
        'BTCUSDT'
    """
    # 移除空格和斜杠
    normalized = symbol.upper().replace(" ", "").replace("/", "").replace("-", "")

    # Binance格式：BTCUSDT
    if exchange in ["binance", "hyperliquid"]:
        # 如果已经是完整格式，直接返回
        if "USDT" in normalized or "USD" in normalized:
            return normalized
        # 否则添加USDT
        return f"{normalized}USDT"

    # Aster或其他格式：BTC-USDT
    elif exchange == "aster":
        if "USDT" in normalized or "USD" in normalized:
            return normalized.replace("USDT", "-USDT").replace("USD", "-USD")
        return f"{normalized}-USDT"

    return normalized


def split_symbol(symbol: str) -> tuple[str, str]:
    """拆分交易对。

    Args:
        symbol: 交易对符号（如 "BTCUSDT", "BTC/USDT"）

    Returns:
        tuple[str, str]: (基础货币, 报价货币)

    Examples:
        >>> split_symbol("BTCUSDT")
        ('BTC', 'USDT')
        >>> split_symbol("ETH/USDT")
        ('ETH', 'USDT')
    """
    # 移除分隔符
    normalized = symbol.replace("/", "").replace("-", "").upper()

    # 常见报价货币
    quote_currencies = ["USDT", "USD", "USDC", "BUSD", "BNB", "BTC", "ETH"]

    for quote in quote_currencies:
        if normalized.endswith(quote):
            base = normalized[: -len(quote)]
            return base, quote

    # 如果无法识别，返回原值和空字符串
    return normalized, ""


# ============================================================================
# 装饰器
# ============================================================================

def handle_errors(
    default_return: Any = None,
    log_error: bool = True,
    raise_on_error: bool = False,
) -> Callable[[F], F]:
    """错误处理装饰器。

    Args:
        default_return: 发生错误时的默认返回值
        log_error: 是否记录错误日志
        raise_on_error: 是否重新抛出异常

    Returns:
        装饰器函数

    Examples:
        >>> @handle_errors(default_return=[], log_error=True)
        ... def get_items():
        ...     return [1, 2, 3]
    """
    def decorator(func: F) -> F:
        @functools.wraps(func)
        def wrapper(*args, **kwargs):  # type: ignore
            try:
                return func(*args, **kwargs)
            except Exception as e:
                if log_error:
                    logger.error(
                        f"Error in {func.__name__}: {str(e)}",
                        exc_info=e,
                    )
                if raise_on_error:
                    raise
                return default_return

        return wrapper  # type: ignore
    return decorator


def retry_async(
    max_attempts: int = 3,
    delay: float = 1.0,
    backoff: float = 2.0,
    exceptions: tuple[type[Exception], ...] = (Exception,),
) -> Callable[[F], F]:
    """异步重试装饰器。

    Args:
        max_attempts: 最大尝试次数
        delay: 初始延迟（秒）
        backoff: 退避系数（每次重试延迟时间乘以该系数）
        exceptions: 需要重试的异常类型

    Returns:
        装饰器函数

    Examples:
        >>> @retry_async(max_attempts=3, delay=1.0)
        ... async def fetch_data():
        ...     # 可能失败的操作
        ...     return data
    """
    def decorator(func: F) -> F:
        @functools.wraps(func)
        async def wrapper(*args, **kwargs):  # type: ignore
            last_exception = None
            current_delay = delay

            for attempt in range(1, max_attempts + 1):
                try:
                    return await func(*args, **kwargs)  # type: ignore
                except exceptions as e:
                    last_exception = e

                    if attempt == max_attempts:
                        logger.error(
                            f"Failed after {max_attempts} attempts: {func.__name__}"
                        )
                        raise

                    logger.warning(
                        f"Attempt {attempt}/{max_attempts} failed for {func.__name__}: "
                        f"{str(e)}. Retrying in {current_delay:.1f}s..."
                    )

                    await asyncio.sleep(current_delay)
                    current_delay *= backoff

            raise last_exception  # type: ignore

        return wrapper  # type: ignore
    return decorator


def timing(func: F) -> F:
    """计时装饰器。

    记录函数执行时间。

    Args:
        func: 要计时的函数

    Returns:
        装饰后的函数

    Examples:
        >>> @timing
        ... def slow_operation():
        ...     time.sleep(1)
        ...     return "done"
    """
    @functools.wraps(func)
    def wrapper(*args, **kwargs):  # type: ignore
        import time
        start = time.time()
        result = func(*args, **kwargs)  # type: ignore
        duration = (time.time() - start) * 1000  # 转换为毫秒

        logger.debug(f"{func.__name__} executed in {duration:.2f}ms")
        return result

    return wrapper  # type: ignore


# ============================================================================
# 验证函数
# ============================================================================

def is_valid_symbol(symbol: str) -> bool:
    """验证交易对符号是否有效。

    Args:
        symbol: 交易对符号

    Returns:
        bool: 是否有效

    Examples:
        >>> is_valid_symbol("BTCUSDT")
        True
        >>> is_valid_symbol("BTC")
        True
        >>> is_valid_symbol("")
        False
    """
    if not symbol or len(symbol) < 3:
        return False

    normalized = symbol.upper().replace("/", "").replace("-", "").replace(" ", "")

    # 至少包含基础货币和报价货币
    return len(normalized) >= 4


def is_valid_percentage(value: float) -> bool:
    """验证百分比是否在有效范围内。

    Args:
        value: 百分比数值（0.0 - 1.0）

    Returns:
        bool: 是否有效

    Examples:
        >>> is_valid_percentage(0.5)
        True
        >>> is_valid_percentage(1.5)
        False
        >>> is_valid_percentage(-0.1)
        False
    """
    return 0.0 <= value <= 1.0


# ============================================================================
# 计算函数
# ============================================================================

def calculate_pnl(
    entry_price: float,
    exit_price: float,
    quantity: float,
    direction: str = "long",
) -> float:
    """计算盈亏。

    Args:
        entry_price: 入场价格
        exit_price: 出场价格
        quantity: 数量
        direction: 方向（long=做多, short=做空）

    Returns:
        float: 盈亏金额

    Examples:
        >>> calculate_pnl(100, 110, 1, "long")
        10.0
        >>> calculate_pnl(100, 90, 1, "short")
        10.0
    """
    price_diff = exit_price - entry_price

    if direction.lower() == "long":
        return price_diff * quantity
    else:  # short
        return -price_diff * quantity


def calculate_roi(
    entry_price: float,
    exit_price: float,
    leverage: int = 1,
    direction: str = "long",
) -> float:
    """计算投资回报率。

    Args:
        entry_price: 入场价格
        exit_price: 出场价格
        leverage: 杠杆倍数
        direction: 方向（long=做多, short=做空）

    Returns:
        float: 投资回报率（如 0.15 表示 15%）

    Examples:
        >>> calculate_roi(100, 105, leverage=2)
        0.1
    """
    price_change_pct = (exit_price - entry_price) / entry_price

    if direction.lower() == "short":
        price_change_pct = -price_change_pct

    return price_change_pct * leverage
