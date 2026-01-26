"""技术指标计算模块。

提供常用技术指标的计算功能：
- EMA (指数移动平均)
- MACD (异同移动平均线)
- RSI (相对强弱指标)
- ATR (平均真实波幅)
- Bollinger Bands (布林带)

所有指标使用 pandas 和 numpy 进行向量化计算，确保高性能。
"""

from typing import Tuple, Optional
import warnings

import numpy as np
import pandas as pd

from app.utils.logger import logger


# ============================================================================
# 常用技术指标
# ============================================================================

def calculate_sma(
    data: pd.Series | np.ndarray,
    period: int
) -> pd.Series:
    """计算简单移动平均线 (SMA)。

    Args:
        data: 价格序列
        period: 周期

    Returns:
        pd.Series: SMA序列

    Examples:
        >>> df = pd.DataFrame({"close": [1, 2, 3, 4, 5]})
        >>> sma = calculate_sma(df["close"], 3)
        >>> print(sma)
    """
    if len(data) < period:
        logger.warning(f"数据长度 ({len(data)}) 小于周期 ({period})")
        return pd.Series([np.nan] * len(data), index=data.index if isinstance(data, pd.Series) else None)

    return pd.Series(data).rolling(window=period, min_periods=1).mean()


def calculate_ema(
    data: pd.Series | np.ndarray,
    period: int,
    adjust: bool = False
) -> pd.Series:
    """计算指数移动平均线 (EMA)。

    EMA 对近期价格赋予更高权重，比SMA更敏感。

    计算公式:
        EMA(t) = Price(t) * k + EMA(t-1) * (1-k)
        其中 k = 2 / (period + 1)

    Args:
        data: 价格序列
        period: 周期（常用12、26、50）
        adjust: 是否调整初始值

    Returns:
        pd.Series: EMA序列

    Examples:
        >>> prices = pd.Series([1, 2, 3, 4, 5, 6, 7, 8, 9, 10])
        >>> ema = calculate_ema(prices, 5)
        >>> print(ema)
    """
    if len(data) < period:
        logger.warning(f"数据长度 ({len(data)}) 小于周期 ({period})")
        return pd.Series([np.nan] * len(data), index=data.index if isinstance(data, pd.Series) else None)

    series = pd.Series(data)

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        ema = series.ewm(span=period, adjust=adjust, min_periods=1).mean()

    return ema


def calculate_macd(
    data: pd.Series | np.ndarray,
    fast_period: int = 12,
    slow_period: int = 26,
    signal_period: int = 9
) -> Tuple[pd.Series, pd.Series, pd.Series]:
    """计算 MACD 指标。

    MACD (Moving Average Convergence Divergence) - 异同移动平均线
    由三条线组成：
    - MACD线 = EMA(12) - EMA(26)
    - Signal线 = EMA(MACD, 9)
    - Histogram柱 = MACD - Signal

    计算公式:
        MACD Line = EMA(fast) - EMA(slow)
        Signal Line = EMA(MACD Line, signal_period)
        Histogram = MACD Line - Signal Line

    Args:
        data: 收盘价序列
        fast_period: 快线周期（默认12）
        slow_period: 慢线周期（默认26）
        signal_period: 信号线周期（默认9）

    Returns:
        Tuple[pd.Series, pd.Series, pd.Series]:
            (macd_line, signal_line, histogram)

    Examples:
        >>> prices = pd.Series([10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20])
        >>> macd, signal, hist = calculate_macd(prices)
        >>> print(f"MACD: {macd.iloc[-1]:.4f}")
        >>> print(f"Signal: {signal.iloc[-1]:.4f}")
        >>> print(f"Histogram: {hist.iloc[-1]:.4f}")
    """
    if len(data) < slow_period:
        logger.warning(f"数据长度 ({len(data)}) 小于慢线周期 ({slow_period})")
        nan_series = pd.Series([np.nan] * len(data))
        return nan_series, nan_series, nan_series

    series = pd.Series(data)

    # 计算快线和慢线EMA
    ema_fast = series.ewm(span=fast_period, adjust=False, min_periods=1).mean()
    ema_slow = series.ewm(span=slow_period, adjust=False, min_periods=1).mean()

    # 计算MACD线
    macd_line = ema_fast - ema_slow

    # 计算信号线
    signal_line = macd_line.ewm(span=signal_period, adjust=False, min_periods=1).mean()

    # 计算柱状图
    histogram = macd_line - signal_line

    return macd_line, signal_line, histogram


def calculate_rsi(
    data: pd.Series | np.ndarray,
    period: int = 14
) -> pd.Series:
    """计算 RSI 相对强弱指标。

    RSI (Relative Strength Index) - 相对强弱指标
    取值范围: 0-100
    - RSI > 70: 超买，可能回调
    - RSI < 30: 超卖，可能反弹
    - RSI = 50: 多空平衡

    计算公式:
        RS = 平均上涨幅度 / 平均下跌幅度
        RSI = 100 - (100 / (1 + RS))

    Args:
        data: 价格序列
        period: 周期（默认14）

    Returns:
        pd.Series: RSI序列

    Examples:
        >>> prices = pd.Series([10, 11, 12, 13, 12, 11, 10, 9, 10, 11, 12, 13, 14, 15, 16])
        >>> rsi = calculate_rsi(prices, 14)
        >>> print(f"RSI: {rsi.iloc[-1]:.2f}")
    """
    if len(data) < period + 1:
        logger.warning(f"数据长度 ({len(data)}) 不足以计算RSI，需要至少 {period + 1} 条数据")
        return pd.Series([np.nan] * len(data), index=data.index if isinstance(data, pd.Series) else None)

    series = pd.Series(data)

    # 计算价格变化
    delta = series.diff()

    # 分离上涨和下跌
    gains = delta.where(delta > 0, 0)
    losses = -delta.where(delta < 0, 0)

    # 计算平均涨跌幅（使用指数移动平均）
    avg_gains = gains.ewm(alpha=1/period, adjust=False, min_periods=1).mean()
    avg_losses = losses.ewm(alpha=1/period, adjust=False, min_periods=1).mean()

    # 计算RS
    rs = avg_gains / avg_losses

    # 计算RSI
    rsi = 100 - (100 / (1 + rs))

    return rsi


def calculate_atr(
    high: pd.Series | np.ndarray,
    low: pd.Series | np.ndarray,
    close: pd.Series | np.ndarray,
    period: int = 14
) -> pd.Series:
    """计算 ATR 平均真实波幅。

    ATR (Average True Range) - 平均真实波幅
    用于衡量市场波动性，数值越大表示波动越大。

    计算公式:
        TR = max(high - low, |high - prev_close|, |low - prev_close|)
        ATR = SMA(TR, period)

    Args:
        high: 最高价序列
        low: 最低价序列
        close: 收盘价序列
        period: 周期（默认14）

    Returns:
        pd.Series: ATR序列

    Examples:
        >>> high = pd.Series([12, 13, 14, 15, 16])
        >>> low = pd.Series([10, 11, 12, 13, 14])
        >>> close = pd.Series([11, 12, 13, 14, 15])
        >>> atr = calculate_atr(high, low, close, 14)
        >>> print(f"ATR: {atr.iloc[-1]:.2f}")
    """
    if len(close) < period + 1:
        logger.warning(f"数据长度 ({len(close)}) 不足以计算ATR，需要至少 {period + 1} 条数据")
        return pd.Series([np.nan] * len(close), index=close.index if isinstance(close, pd.Series) else None)

    high_series = pd.Series(high)
    low_series = pd.Series(low)
    close_series = pd.Series(close)

    # 计算前一日的收盘价
    prev_close = close_series.shift(1)

    # 计算真实波幅 (True Range)
    tr1 = high_series - low_series
    tr2 = (high_series - prev_close).abs()
    tr3 = (low_series - prev_close).abs()

    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)

    # 计算ATR（使用简单移动平均）
    atr = tr.rolling(window=period, min_periods=1).mean()

    return atr


def calculate_bollinger_bands(
    data: pd.Series | np.ndarray,
    period: int = 20,
    std_dev: float = 2.0
) -> Tuple[pd.Series, pd.Series, pd.Series]:
    """计算布林带 (Bollinger Bands)。

    布林带由三条线组成：
    - 中轨 = SMA(period)
    - 上轨 = 中轨 + std_dev * 标准差
    - 下轨 = 中轨 - std_dev * 标准差

    计算公式:
        Middle Band = SMA(close, period)
        Upper Band = Middle Band + std_dev * STD(close, period)
        Lower Band = Middle Band - std_dev * STD(close, period)
        Bandwidth = (Upper - Lower) / Middle

    Args:
        data: 价格序列（通常使用收盘价）
        period: 周期（默认20）
        std_dev: 标准差倍数（默认2）

    Returns:
        Tuple[pd.Series, pd.Series, pd.Series]:
            (upper_band, middle_band, lower_band)

    Examples:
        >>> prices = pd.Series([10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20])
        >>> upper, middle, lower = calculate_bollinger_bands(prices, 20, 2)
        >>> print(f"上轨: {upper.iloc[-1]:.2f}")
        >>> print(f"中轨: {middle.iloc[-1]:.2f}")
        >>> print(f"下轨: {lower.iloc[-1]:.2f}")
    """
    if len(data) < period:
        logger.warning(f"数据长度 ({len(data)}) 小于周期 ({period})")
        nan_series = pd.Series([np.nan] * len(data))
        return nan_series, nan_series, nan_series

    series = pd.Series(data)

    # 计算中轨（简单移动平均）
    middle_band = series.rolling(window=period, min_periods=1).mean()

    # 计算标准差
    std = series.rolling(window=period, min_periods=1).std()

    # 计算上下轨
    upper_band = middle_band + (std * std_dev)
    lower_band = middle_band - (std * std_dev)

    return upper_band, middle_band, lower_band


def calculate_stochastic(
    high: pd.Series | np.ndarray,
    low: pd.Series | np.ndarray,
    close: pd.Series | np.ndarray,
    k_period: int = 14,
    d_period: int = 3,
    smooth_k: int = 3
) -> Tuple[pd.Series, pd.Series]:
    """计算随机指标 (Stochastic Oscillator)。

    随机指标由两条线组成：
    - %K线：衡量当前收盘价在近期价格区间中的位置
    - %D线：%K线的移动平均

    计算公式:
        %K = 100 * (close - lowest(low, k_period)) / (highest(high, k_period) - lowest(low, k_period))
        %D = SMA(%K, d_period)

    Args:
        high: 最高价序列
        low: 最低价序列
        close: 收盘价序列
        k_period: %K周期（默认14）
        d_period: %D周期（默认3）
        smooth_k: %K平滑周期（默认3）

    Returns:
        Tuple[pd.Series, pd.Series]: (%K, %D)

    Examples:
        >>> high = pd.Series([12, 13, 14, 15, 16])
        >>> low = pd.Series([10, 11, 12, 13, 14])
        >>> close = pd.Series([11, 12, 13, 14, 15])
        >>> k, d = calculate_stochastic(high, low, close)
        >>> print(f"%K: {k.iloc[-1]:.2f}")
        >>> print(f"%D: {d.iloc[-1]:.2f}")
    """
    high_series = pd.Series(high)
    low_series = pd.Series(low)
    close_series = pd.Series(close)

    # 计算最低价和最高价
    lowest_low = low_series.rolling(window=k_period, min_periods=1).min()
    highest_high = high_series.rolling(window=k_period, min_periods=1).max()

    # 计算%K
    k_percent = 100 * (close_series - lowest_low) / (highest_high - lowest_low)

    # 平滑%K
    k_smooth = k_percent.rolling(window=smooth_k, min_periods=1).mean()

    # 计算%D
    d_percent = k_smooth.rolling(window=d_period, min_periods=1).mean()

    return k_smooth, d_percent


def calculate_volume_sma(
    volume: pd.Series | np.ndarray,
    period: int = 20
) -> pd.Series:
    """计算成交量移动平均。

    Args:
        volume: 成交量序列
        period: 周期（默认20）

    Returns:
        pd.Series: 成交量均线序列

    Examples:
        >>> volume = pd.Series([1000, 1200, 1500, 1100, 1300])
        >>> volume_ma = calculate_volume_sma(volume, 3)
        >>> print(volume_ma)
    """
    if len(volume) < period:
        logger.warning(f"数据长度 ({len(volume)}) 小于周期 ({period})")

    return pd.Series(volume).rolling(window=period, min_periods=1).mean()


# ============================================================================
# 组合指标
# ============================================================================

def add_all_indicators(
    df: pd.DataFrame,
    ema_periods: list = [12, 26, 50],
    macd_params: tuple = (12, 26, 9),
    rsi_period: int = 14,
    atr_period: int = 14,
    bb_period: int = 20,
    bb_std: float = 2.0
) -> pd.DataFrame:
    """为DataFrame添加所有常用技术指标。

    Args:
        df: 包含 OHLCV 数据的DataFrame
        ema_periods: EMA周期列表
        macd_params: MACD参数 (fast, slow, signal)
        rsi_period: RSI周期
        atr_period: ATR周期
        bb_period: 布林带周期
        bb_std: 布林带标准差倍数

    Returns:
        pd.DataFrame: 添加了所有指标的DataFrame

    Examples:
        >>> df = pd.DataFrame({
        ...     "open": [10, 11, 12, 13, 14],
        ...     "high": [11, 12, 13, 14, 15],
        ...     "low": [9, 10, 11, 12, 13],
        ...     "close": [10.5, 11.5, 12.5, 13.5, 14.5],
        ...     "volume": [1000, 1200, 1500, 1100, 1300]
        ... })
        >>> df = add_all_indicators(df)
        >>> print(df.columns)
    """
    df = df.copy()

    # EMA
    for period in ema_periods:
        df[f"EMA_{period}"] = calculate_ema(df["close"], period)

    # MACD
    macd, signal, hist = calculate_macd(df["close"], *macd_params)
    df["MACD"] = macd
    df["MACD_Signal"] = signal
    df["MACD_Hist"] = hist

    # RSI
    df["RSI"] = calculate_rsi(df["close"], rsi_period)

    # ATR
    df["ATR"] = calculate_atr(df["high"], df["low"], df["close"], atr_period)

    # Bollinger Bands
    upper, middle, lower = calculate_bollinger_bands(df["close"], bb_period, bb_std)
    df["BB_Upper"] = upper
    df["BB_Middle"] = middle
    df["BB_Lower"] = lower
    df["BB_Width"] = (upper - lower) / middle  # 带宽
    df["BB_Position"] = (df["close"] - lower) / (upper - lower)  # 价格在布林带中的位置

    # Volume MA
    df["Volume_MA"] = calculate_volume_sma(df["volume"])

    # Stochastic
    k, d = calculate_stochastic(df["high"], df["low"], df["close"])
    df["Stoch_K"] = k
    df["Stoch_D"] = d

    logger.info(f"添加了 {len([c for c in df.columns if c not in ['open', 'high', 'low', 'close', 'volume']])} 个技术指标")
    return df


# ============================================================================
# 导出
# ============================================================================

__all__ = [
    # 基础指标
    "calculate_sma",
    "calculate_ema",
    "calculate_macd",
    "calculate_rsi",
    "calculate_atr",
    "calculate_bollinger_bands",
    "calculate_stochastic",
    "calculate_volume_sma",
    # 组合指标
    "add_all_indicators",
]
