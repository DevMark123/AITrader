"""市场数据获取模块。

提供K线数据获取、缓存和技术指标计算功能：
- K线数据获取（支持多时间周期）
- 并发获取多个币种
- 数据缓存机制
- 技术指标计算
"""

import asyncio
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import List, Optional, Dict
from functools import lru_cache

import pandas as pd
import numpy as np

try:
    from binance.async_client import AsyncClient
except ImportError:
    try:
        from binance.client import AsyncClient
    except ImportError:
        try:
            from binance import AsyncClient
        except ImportError:
            # 使用binance-connector
            from binance.spot import Spot as AsyncClient

from app.config import settings
from app.utils.logger import logger


# ============================================================================
# 常量定义
# ============================================================================

# 支持的时间周期（手动定义，避免依赖）
KLINE_INTERVALS = {
    "1m": "1m",
    "3m": "3m",
    "5m": "5m",
    "15m": "15m",
    "30m": "30m",
    "1h": "1h",
    "2h": "2h",
    "4h": "4h",
    "6h": "6h",
    "12h": "12h",
    "1d": "1d",
}

# 缓存过期时间（秒）
CACHE_TTL = 300  # 5分钟


# ============================================================================
# 数据类
# ============================================================================

@dataclass
class Kline:
    """K线数据。

    Attributes:
        symbol: 交易对符号
        interval: 时间周期
        open_time: 开盘时间戳
        open: 开盘价
        high: 最高价
        low: 最低价
        close: 收盘价
        volume: 成交量
        close_time: 收盘时间戳
        quote_volume: 成交额
        trades: 成交笔数
        taker_buy_volume: 主动买入成交量
        taker_buy_quote_volume: 主动买入成交额
    """
    symbol: str
    interval: str
    open_time: int
    open: float
    high: float
    low: float
    close: float
    volume: float
    close_time: int
    quote_volume: float
    trades: int
    taker_buy_volume: float
    taker_buy_quote_volume: float

    def to_dict(self) -> dict:
        """转换为字典。

        Returns:
            dict: K线数据字典
        """
        return {
            "symbol": self.symbol,
            "interval": self.interval,
            "open_time": self.open_time,
            "open": self.open,
            "high": self.high,
            "low": self.low,
            "close": self.close,
            "volume": self.volume,
            "close_time": self.close_time,
            "quote_volume": self.quote_volume,
            "trades": self.trades,
            "taker_buy_volume": self.taker_buy_volume,
            "taker_buy_quote_volume": self.taker_buy_quote_volume,
        }

    @classmethod
    def from_binance(cls, data: list, symbol: str, interval: str) -> "Kline":
        """从币安API数据创建K线对象。

        Args:
            data: 币安API返回的K线数据
            symbol: 交易对符号
            interval: 时间周期

        Returns:
            Kline: K线对象
        """
        return cls(
            symbol=symbol,
            interval=interval,
            open_time=int(data[0]),
            open=float(data[1]),
            high=float(data[2]),
            low=float(data[3]),
            close=float(data[4]),
            volume=float(data[5]),
            close_time=int(data[6]),
            quote_volume=float(data[7]),
            trades=int(data[8]),
            taker_buy_volume=float(data[9]),
            taker_buy_quote_volume=float(data[10]),
        )


@dataclass
class KlineCache:
    """K线缓存数据。

    Attributes:
        data: K线数据列表
        timestamp: 缓存时间戳
    """
    data: List[Kline]
    timestamp: float

    def is_expired(self, ttl: int = CACHE_TTL) -> bool:
        """检查缓存是否过期。

        Args:
            ttl: 缓存生存时间（秒）

        Returns:
            bool: 是否过期
        """
        return (datetime.now().timestamp() - self.timestamp) > ttl


# ============================================================================
# 市场数据获取类
# ============================================================================

class MarketData:
    """市场数据获取类。

    提供K线数据获取、缓存和转换功能。
    """

    def __init__(self, api_key: str = None, api_secret: str = None, testnet: bool = False):
        """初始化市场数据获取器。

        Args:
            api_key: 币安API Key
            api_secret: 币安API Secret
            testnet: 是否使用测试网
        """
        self.api_key = api_key or settings.BINANCE_API_KEY.get_secret_value()
        self.api_secret = api_secret or settings.BINANCE_API_SECRET.get_secret_value()
        self.testnet = testnet or settings.BINANCE_TESTNET

        # K线缓存
        self._cache: Dict[str, KlineCache] = {}

        # Binance客户端（延迟初始化）
        self._client: Optional[AsyncClient] = None

    async def close(self):
        """关闭客户端连接。"""
        if self._client is not None:
            await self._client.close_connection()
            self._client = None

    async def __aenter__(self):
        """异步上下文管理器入口。"""
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """异步上下文管理器出口。"""
        await self.close()

    async def _get_client(self) -> AsyncClient:
        """获取Binance客户端。

        Returns:
            AsyncClient: Binance异步客户端
        """
        if self._client is None:
            self._client = AsyncClient(
                api_key=self.api_key,
                api_secret=self.api_secret,
                testnet=self.testnet
            )
        return self._client

    def _get_cache_key(self, symbol: str, interval: str, limit: int) -> str:
        """获取缓存键。

        Args:
            symbol: 交易对符号
            interval: 时间周期
            limit: 数据数量

        Returns:
            str: 缓存键
        """
        return f"{symbol}_{interval}_{limit}"

    def _get_from_cache(self, cache_key: str) -> Optional[List[Kline]]:
        """从缓存获取数据。

        Args:
            cache_key: 缓存键

        Returns:
            List[Kline] | None: K线数据列表，缓存不存在或过期返回None
        """
        if cache_key in self._cache:
            cache = self._cache[cache_key]
            if not cache.is_expired():
                logger.debug(f"缓存命中: {cache_key}")
                return cache.data
            else:
                # 清理过期缓存
                del self._cache[cache_key]
                logger.debug(f"缓存过期: {cache_key}")
        return None

    def _save_to_cache(self, cache_key: str, data: List[Kline]) -> None:
        """保存数据到缓存。

        Args:
            cache_key: 缓存键
            data: K线数据列表
        """
        self._cache[cache_key] = KlineCache(
            data=data,
            timestamp=datetime.now().timestamp()
        )
        logger.debug(f"缓存保存: {cache_key}, 数据量: {len(data)}")

    async def get_klines(
        self,
        symbol: str,
        interval: str = "1h",
        limit: int = 100,
        use_cache: bool = True
    ) -> List[Kline]:
        """获取K线数据。

        Args:
            symbol: 交易对符号（如"BTCUSDT"）
            interval: 时间周期（如"1m", "3m", "5m", "15m", "30m", "1h", "4h", "1d"）
            limit: 数据数量（默认100，最大1000）
            use_cache: 是否使用缓存

        Returns:
            List[Kline]: K线数据列表

        Raises:
            ValueError: 不支持的时间周期
            Exception: API请求失败

        Examples:
            >>> market = MarketData()
            >>> klines = await market.get_klines("BTCUSDT", "1h", 100)
            >>> print(f"获取到 {len(klines)} 条K线数据")
        """
        # 验证时间周期
        if interval not in KLINE_INTERVALS:
            raise ValueError(
                f"不支持的时间周期: {interval}. "
                f"支持的周期: {', '.join(KLINE_INTERVALS.keys())}"
            )

        # 检查缓存
        if use_cache:
            cache_key = self._get_cache_key(symbol, interval, limit)
            cached_data = self._get_from_cache(cache_key)
            if cached_data is not None:
                return cached_data

        try:
            # 获取客户端
            client = await self._get_client()

            # 转换时间周期
            binance_interval = KLINE_INTERVALS[interval]

            # 获取K线数据
            logger.info(f"获取K线数据: {symbol} {interval} x{limit}")
            raw_data = await client.futures_klines(
                symbol=symbol,
                interval=binance_interval,
                limit=limit
            )

            # 转换为Kline对象
            klines = [
                Kline.from_binance(item, symbol, interval)
                for item in raw_data
            ]

            # 保存到缓存
            if use_cache:
                cache_key = self._get_cache_key(symbol, interval, limit)
                self._save_to_cache(cache_key, klines)

            logger.info(f"成功获取 {len(klines)} 条K线数据")
            return klines

        except Exception as e:
            logger.error(f"获取K线数据失败 ({symbol}): {e}")
            raise

    async def get_klines_batch(
        self,
        symbols: List[str],
        interval: str = "1h",
        limit: int = 100,
        use_cache: bool = True
    ) -> Dict[str, List[Kline]]:
        """并发获取多个交易对的K线数据。

        Args:
            symbols: 交易对符号列表
            interval: 时间周期
            limit: 数据数量
            use_cache: 是否使用缓存

        Returns:
            Dict[str, List[Kline]]: 交易对到K线数据的映射

        Examples:
            >>> market = MarketData()
            >>> symbols = ["BTCUSDT", "ETHUSDT", "BNBUSDT"]
            >>> klines_dict = await market.get_klines_batch(symbols, "1h", 100)
            >>> for symbol, klines in klines_dict.items():
            ...     print(f"{symbol}: {len(klines)} 条K线")
        """
        logger.info(f"批量获取K线数据: {len(symbols)} 个交易对")

        # 创建并发任务
        tasks = [
            self.get_klines(symbol, interval, limit, use_cache)
            for symbol in symbols
        ]

        # 并发执行
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # 组装结果
        klines_dict = {}
        for symbol, result in zip(symbols, results):
            if isinstance(result, Exception):
                logger.error(f"获取 {symbol} K线数据失败: {result}")
                klines_dict[symbol] = []
            else:
                klines_dict[symbol] = result

        logger.info(f"批量获取完成，成功 {sum(1 for v in klines_dict.values() if v)}/{len(symbols)}")
        return klines_dict

    async def get_klines_dataframe(
        self,
        symbol: str,
        interval: str = "1h",
        limit: int = 100,
        use_cache: bool = True
    ) -> pd.DataFrame:
        """获取K线数据并转换为DataFrame。

        Args:
            symbol: 交易对符号
            interval: 时间周期
            limit: 数据数量
            use_cache: 是否使用缓存

        Returns:
            pd.DataFrame: K线数据DataFrame

        Examples:
            >>> market = MarketData()
            >>> df = await market.get_klines_dataframe("BTCUSDT", "1h", 100)
            >>> print(df[['close', 'volume']].describe())
        """
        klines = await self.get_klines(symbol, interval, limit, use_cache)

        # 转换为DataFrame
        data = {
            "open_time": [k.open_time for k in klines],
            "open": [k.open for k in klines],
            "high": [k.high for k in klines],
            "low": [k.low for k in klines],
            "close": [k.close for k in klines],
            "volume": [k.volume for k in klines],
            "close_time": [k.close_time for k in klines],
            "quote_volume": [k.quote_volume for k in klines],
            "trades": [k.trades for k in klines],
            "taker_buy_volume": [k.taker_buy_volume for k in klines],
            "taker_buy_quote_volume": [k.taker_buy_quote_volume for k in klines],
        }

        df = pd.DataFrame(data)

        # 转换时间戳
        df["datetime"] = pd.to_datetime(df["open_time"], unit="ms")
        df.set_index("datetime", inplace=True)

        return df

    async def get_latest_price(
        self,
        symbol: str
    ) -> float:
        """获取最新价格。

        Args:
            symbol: 交易对符号

        Returns:
            float: 最新价格

        Examples:
            >>> market = MarketData()
            >>> price = await market.get_latest_price("BTCUSDT")
            >>> print(f"BTC最新价格: ${price}")
        """
        try:
            client = await self._get_client()
            ticker = await client.futures_symbol_ticker(symbol=symbol)
            price = float(ticker["price"])
            logger.debug(f"{symbol} 最新价格: {price}")
            return price
        except Exception as e:
            logger.error(f"获取最新价格失败 ({symbol}): {e}")
            raise

    async def close(self) -> None:
        """关闭连接。

        Examples:
            >>> market = MarketData()
            >>> await market.get_klines("BTCUSDT", "1h", 100)
            >>> await market.close()
        """
        if self._client:
            await self._client.close_connection()
            logger.info("市场数据连接已关闭")

    async def __aenter__(self):
        """异步上下文管理器入口。"""
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """异步上下文管理器退出。"""
        await self.close()


# ============================================================================
# 辅助函数
# ============================================================================

def create_market_data(
    api_key: str = None,
    api_secret: str = None,
    testnet: bool = False
) -> MarketData:
    """创建市场数据获取器（工厂函数）。

    Args:
        api_key: 币安API Key
        api_secret: 币安API Secret
        testnet: 是否使用测试网

    Returns:
        MarketData: 市场数据获取器实例

    Examples:
        >>> market = create_market_data(testnet=True)
        >>> async with market:
        ...     klines = await market.get_klines("BTCUSDT", "1h", 100)
    """
    return MarketData(api_key, api_secret, testnet)


# ============================================================================
# 市场数据服务类（增强版）
# ============================================================================

@dataclass
class MarketDataInfo:
    """市场数据信息。

    Attributes:
        symbol: 交易对符号
        price: 当前价格
        change_24h: 24小时涨跌幅
        volume_24h: 24小时成交量
        high_24h: 24小时最高价
        low_24h: 24小时最低价
        open_interest: 持仓量
        funding_rate: 资金费率
        mark_price: 标记价格
        index_price: 指数价格
        timestamp: 数据时间戳
    """
    symbol: str
    price: float
    change_24h: float
    volume_24h: float
    high_24h: float
    low_24h: float
    open_interest: Optional[float] = None
    funding_rate: Optional[float] = None
    mark_price: Optional[float] = None
    index_price: Optional[float] = None
    timestamp: Optional[int] = None

    def to_dict(self) -> dict:
        """转换为字典。"""
        return {
            "symbol": self.symbol,
            "price": self.price,
            "change_24h": self.change_24h,
            "volume_24h": self.volume_24h,
            "high_24h": self.high_24h,
            "low_24h": self.low_24h,
            "open_interest": self.open_interest,
            "funding_rate": self.funding_rate,
            "mark_price": self.mark_price,
            "index_price": self.index_price,
            "timestamp": self.timestamp,
        }


@dataclass
class TopMover:
    """涨跌幅榜数据。"""
    symbol: str
    price: float
    change_24h: float
    volume_24h: float

    def to_dict(self) -> dict:
        """转换为字典。"""
        return {
            "symbol": self.symbol,
            "price": self.price,
            "change_24h": self.change_24h,
            "volume_24h": self.volume_24h,
        }


class MarketDataService:
    """市场数据服务类（增强版）。

    提供完整的市场数据获取服务：
    - K线数据
    - 实时价格
    - 持仓量
    - 资金费率
    - 涨跌幅榜
    - 批量获取
    - 数据格式化
    """

    def __init__(
        self,
        api_key: str = None,
        api_secret: str = None,
        testnet: bool = False,
        proxies: dict = None
    ):
        """初始化市场数据服务。

        Args:
            api_key: 币安API Key（可选）
            api_secret: 币安API Secret（可选）
            testnet: 是否使用测试网
            proxies: 代理设置（如 {'http': 'http://127.0.0.1:7890'}）
        """
        self.api_key = api_key or settings.BINANCE_API_KEY.get_secret_value()
        self.api_secret = api_secret or settings.BINANCE_API_SECRET.get_secret_value()
        self.testnet = testnet or settings.BINANCE_TESTNET
        self.proxies = proxies

        # 基础MarketData实例
        self._market_data = MarketData(api_key, api_secret, testnet)

    async def close(self):
        """关闭市场数据服务。"""
        await self._market_data.close()

    async def __aenter__(self):
        """异步上下文管理器入口。"""
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """异步上下文管理器出口。"""
        await self.close()

    async def get_market_data(
        self,
        symbol: str,
        include_open_interest: bool = True,
        include_funding_rate: bool = True
    ) -> MarketDataInfo:
        """获取单个币种的完整市场数据。

        Args:
            symbol: 交易对符号（如"ETHUSDT"）
            include_open_interest: 是否包含持仓量
            include_funding_rate: 是否包含资金费率

        Returns:
            MarketDataInfo: 市场数据信息

        Examples:
            >>> service = MarketDataService(proxies=proxies)
            >>> data = await service.get_market_data("ETHUSDT")
            >>> print(f"价格: ${data.price}, 涨跌幅: {data.change_24h}%")
        """
        try:
            # 获取24小时ticker数据
            client = await self._market_data._get_client()

            if self.proxies:
                # 使用代理时，使用同步requests
                import requests
                ticker_url = "https://fapi.binance.com/fapi/v1/ticker/24hr"
                response = requests.get(
                    ticker_url,
                    params={"symbol": symbol},
                    proxies=self.proxies,
                    timeout=10
                )
                response.raise_for_status()
                ticker = response.json()
            else:
                ticker = await client.futures_ticker(symbol=symbol)

            # 基础数据
            info = MarketDataInfo(
                symbol=symbol,
                price=float(ticker['lastPrice']),
                change_24h=float(ticker['priceChangePercent']),
                volume_24h=float(ticker['volume']),
                high_24h=float(ticker['highPrice']),
                low_24h=float(ticker['lowPrice']),
                timestamp=int(ticker['closeTime'])
            )

            # 获取持仓量
            if include_open_interest:
                try:
                    open_interest = await self.get_open_interest(symbol)
                    info.open_interest = open_interest
                except Exception as e:
                    logger.warning(f"获取持仓量失败 ({symbol}): {e}")

            # 获取资金费率
            if include_funding_rate:
                try:
                    funding_rate = await self.get_funding_rate(symbol)
                    info.funding_rate = funding_rate['fundingRate']
                    info.mark_price = funding_rate.get('markPrice')
                    info.index_price = funding_rate.get('indexPrice')
                except Exception as e:
                    logger.warning(f"获取资金费率失败 ({symbol}): {e}")

            logger.info(f"获取市场数据成功: {symbol}")
            return info

        except Exception as e:
            logger.error(f"获取市场数据失败 ({symbol}): {e}")
            raise

    async def get_batch_market_data(
        self,
        symbols: List[str],
        include_open_interest: bool = True,
        include_funding_rate: bool = True
    ) -> Dict[str, MarketDataInfo]:
        """批量获取多个币种的市场数据（并发）。

        Args:
            symbols: 交易对符号列表
            include_open_interest: 是否包含持仓量
            include_funding_rate: 是否包含资金费率

        Returns:
            Dict[str, MarketDataInfo]: 交易对到市场数据的映射

        Examples:
            >>> service = MarketDataService(proxies=proxies)
            >>> symbols = ["BTCUSDT", "ETHUSDT", "BNBUSDT"]
            >>> data_dict = await service.get_batch_market_data(symbols)
            >>> for symbol, data in data_dict.items():
            ...     print(f"{symbol}: ${data.price}")
        """
        logger.info(f"批量获取市场数据: {len(symbols)} 个币种")

        # 创建并发任务
        tasks = [
            self.get_market_data(symbol, include_open_interest, include_funding_rate)
            for symbol in symbols
        ]

        # 并发执行
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # 组装结果
        data_dict = {}
        for symbol, result in zip(symbols, results):
            if isinstance(result, Exception):
                logger.error(f"获取 {symbol} 市场数据失败: {result}")
            else:
                data_dict[symbol] = result

        logger.info(f"批量获取完成，成功 {len(data_dict)}/{len(symbols)}")
        return data_dict

    async def get_open_interest(self, symbol: str) -> float:
        """获取持仓量。

        Args:
            symbol: 交易对符号

        Returns:
            float: 持仓量

        Examples:
            >>> service = MarketDataService()
            >>> oi = await service.get_open_interest("BTCUSDT")
            >>> print(f"持仓量: {oi:.2f} BTC")
        """
        try:
            if self.proxies:
                import requests
                url = "https://fapi.binance.com/fapi/v1/openInterest"
                response = requests.get(
                    url,
                    params={"symbol": symbol},
                    proxies=self.proxies,
                    timeout=10
                )
                response.raise_for_status()
                data = response.json()
            else:
                client = await self._market_data._get_client()
                data = await client.futures_open_interest(symbol=symbol)

            open_interest = float(data['openInterest'])
            logger.debug(f"{symbol} 持仓量: {open_interest}")
            return open_interest

        except Exception as e:
            logger.error(f"获取持仓量失败 ({symbol}): {e}")
            raise

    async def get_funding_rate(self, symbol: str) -> dict:
        """获取资金费率。

        Args:
            symbol: 交易对符号

        Returns:
            dict: 包含资金费率、标记价格、指数价格等

        Examples:
            >>> service = MarketDataService()
            >>> rate_info = await service.get_funding_rate("BTCUSDT")
            >>> print(f"资金费率: {rate_info['fundingRate']:%}")
        """
        try:
            if self.proxies:
                import requests
                url = "https://fapi.binance.com/fapi/v1/premiumIndex"
                response = requests.get(
                    url,
                    params={"symbol": symbol},
                    proxies=self.proxies,
                    timeout=10
                )
                response.raise_for_status()
                data = response.json()
            else:
                client = await self._market_data._get_client()
                data = await client.futures_mark_price(symbol=symbol)

            result = {
                "symbol": symbol,
                "markPrice": float(data.get('markPrice', 0)),
                "indexPrice": float(data.get('indexPrice', 0)),
                "estimatedSettlePrice": float(data.get('estimatedSettlePrice', 0)),
                "lastFundingRate": float(data.get('lastFundingRate', 0)),
                "fundingRate": float(data.get('lastFundingRate', 0)),
                "nextFundingTime": int(data.get('nextFundingTime', 0)),
                "timestamp": int(data.get('time', 0)),
            }

            logger.debug(f"{symbol} 资金费率: {result['fundingRate']:%}")
            return result

        except Exception as e:
            logger.error(f"获取资金费率失败 ({symbol}): {e}")
            raise

    async def get_top_gainers_losers(
        self,
        top_n: int = 10,
        min_volume: float = 10000000
    ) -> tuple[List[TopMover], List[TopMover]]:
        """获取涨跌幅榜（涨幅榜和跌幅榜）。

        Args:
            top_n: 返回前N个
            min_volume: 最小24h成交量（USDT）

        Returns:
            tuple: (涨幅榜列表, 跌幅榜列表)

        Examples:
            >>> service = MarketDataService(proxies=proxies)
            >>> gainers, losers = await service.get_top_gainers_losers(5)
            >>> print("涨幅榜:")
            >>> for item in gainers:
            ...     print(f"  {item.symbol}: +{item.change_24h}%")
        """
        try:
            if self.proxies:
                import requests
                url = "https://fapi.binance.com/fapi/v1/ticker/24hr"
                response = requests.get(url, proxies=self.proxies, timeout=10)
                response.raise_for_status()
                tickers = response.json()
            else:
                client = await self._market_data._get_client()
                tickers = await client.futures_ticker()

            # 过滤和转换
            movers = []
            for ticker in tickers:
                # 过滤USDT交易对
                if not ticker['symbol'].endswith('USDT'):
                    continue

                volume = float(ticker['quoteVolume'])
                if volume < min_volume:
                    continue

                movers.append(TopMover(
                    symbol=ticker['symbol'],
                    price=float(ticker['lastPrice']),
                    change_24h=float(ticker['priceChangePercent']),
                    volume_24h=volume
                ))

            # 按涨跌幅排序
            movers.sort(key=lambda x: x.change_24h, reverse=True)

            # 涨幅榜和跌幅榜
            gainers = movers[:top_n]
            losers = movers[-top_n:][::-1]

            logger.info(f"获取涨跌幅榜成功: 涨幅{len(gainers)}只, 跌幅{len(losers)}只")
            return gainers, losers

        except Exception as e:
            logger.error(f"获取涨跌幅榜失败: {e}")
            raise

    def format_market_data(self, data: MarketDataInfo) -> str:
        """格式化市场数据输出。

        Args:
            data: 市场数据信息

        Returns:
            str: 格式化的字符串

        Examples:
            >>> service = MarketDataService()
            >>> data = await service.get_market_data("ETHUSDT")
            >>> print(service.format_market_data(data))
        """
        lines = [
            f"{'='*80}",
            f"{data.symbol} 市场数据",
            f"{'='*80}",
            f"",
            f"{'价格信息':-^20}",
            f"{'-'*80}",
            f"当前价格: ${data.price:,.2f}",
            f"24h涨跌: {data.change_24h:+.2f}%",
            f"24h最高: ${data.high_24h:,.2f}",
            f"24h最低: ${data.low_24h:,.2f}",
            f"24h成交: ${data.volume_24h:,.0f}",
        ]

        if data.open_interest:
            lines.extend([
                f"",
                f"{'持仓信息':-^20}",
                f"{'-'*80}",
                f"持仓量: {data.open_interest:,.2f} {data.symbol.replace('USDT', '')}",
            ])

        if data.funding_rate is not None:
            lines.extend([
                f"",
                f"{'资金费率':-^20}",
                f"{'-'*80}",
                f"资金费率: {data.funding_rate * 100:+.4f}%",
            ])

        if data.mark_price:
            lines.extend([
                f"标记价格: ${data.mark_price:,.2f}",
            ])

        if data.index_price:
            lines.extend([
                f"指数价格: ${data.index_price:,.2f}",
            ])

        lines.extend([
            f"",
            f"更新时间: {datetime.fromtimestamp(data.timestamp/1000).strftime('%Y-%m-%d %H:%M:%S') if data.timestamp else 'N/A'}",
            f"{'='*80}",
        ])

        return "\n".join(lines)

    async def close(self) -> None:
        """关闭连接。"""
        await self._market_data.close()

    async def __aenter__(self):
        """异步上下文管理器入口。"""
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """异步上下文管理器退出。"""
        await self.close()


def create_market_data_service(
    api_key: str = None,
    api_secret: str = None,
    testnet: bool = False,
    proxies: dict = None
) -> MarketDataService:
    """创建市场数据服务（工厂函数）。

    Args:
        api_key: 币安API Key
        api_secret: 币安API Secret
        testnet: 是否使用测试网
        proxies: 代理设置

    Returns:
        MarketDataService: 市场数据服务实例

    Examples:
        >>> proxies = {'http': 'http://127.0.0.1:7890', 'https': 'http://127.0.0.1:7890'}
        >>> service = create_market_data_service(proxies=proxies)
        >>> async with service:
        ...     data = await service.get_market_data("ETHUSDT")
    """
    return MarketDataService(api_key, api_secret, testnet, proxies)


# ============================================================================
# 导出
# ============================================================================

__all__ = [
    # 常量
    "KLINE_INTERVALS",
    "CACHE_TTL",
    # 数据类
    "Kline",
    "KlineCache",
    "MarketDataInfo",
    "TopMover",
    # 主要类
    "MarketData",
    # 服务类
    "MarketDataService",
    # 工厂函数
    "create_market_data",
    "create_market_data_service",
]
