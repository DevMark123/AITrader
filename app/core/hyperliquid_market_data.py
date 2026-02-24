"""Hyperliquid市场数据获取器。

从Hyperliquid获取详细的市场数据用于AI决策：
- 12条4小时K线（48小时数据）
- 6条15分钟K线（1.5小时数据）
- 订单簿深度
- 资金费率
- 24小时统计数据
"""

import asyncio
import time
from typing import Dict, List, Optional
from datetime import datetime

from app.exchanges.hyperliquid_sdk import HyperliquidSDK
from app.config import settings
from app.utils.logger import logger


class HyperliquidMarketDataFetcher:
    """Hyperliquid市场数据获取器。

    为AI决策提供完整的市场数据：
    - 多时间周期K线数据（4小时和15分钟）
    - 订单簿深度
    - 资金费率
    - 24小时统计数据
    """

    def __init__(self, config: dict = None, use_placeholder_key: bool = True):
        """初始化市场数据获取器。

        Args:
            config: Hyperliquid配置，包含testnet等参数
            use_placeholder_key: 是否使用占位私钥（仅查询市场数据时使用，无需真实私钥）
        """
        if config is None:
            config = {"testnet": settings.HYPERLIQUID_TESTNET}

        # 对于市场数据查询，使用占位私钥即可
        # 注意：以太坊私钥不能是全零，必须是一个有效的64字符十六进制字符串
        if use_placeholder_key:
            # 使用一个有效的占位私钥（不是全零，但也不是真实私钥）
            config["private_key"] = "0" * 63 + "1"  # "000...001" (64个字符，最后一个字符是1)
        elif "private_key" not in config:
            config["private_key"] = settings.HYPERLIQUID_PRIVATE_KEY.get_secret_value()

        self.config = config
        self.exchange: Optional[HyperliquidSDK] = None
        self._connected = False

    async def _ensure_connection(self):
        """确保SDK已连接。"""
        if not self._connected or self.exchange is None:
            self.exchange = HyperliquidSDK(self.config)
            await self.exchange.connect()
            self._connected = True

    async def close(self):
        """关闭连接。"""
        if self.exchange:
            await self.exchange.close()
            self._connected = False

    async def _get_klines_with_fallback(
        self, coin: str, interval: str, limit: int
    ) -> List:
        """获取K线数据，支持fallback机制。

        如果4h数据获取失败，自动fallback到1h数据（适用于某些币种可能没有4h数据的情况）。

        Args:
            coin: 币种符号
            interval: 时间间隔（如"4h"）
            limit: 获取数量

        Returns:
            List: K线数据列表
        """
        try:
            klines = await self.exchange.get_klines(coin, interval, limit)
            logger.debug(f"  [{coin}] {interval}K线获取成功: {len(klines)}根")
            return klines
        except Exception as e:
            if interval == "4h":
                logger.warning(f"  [{coin}] 4hK线获取失败，尝试fallback到1h: {e}")
                try:
                    # Fallback到1h，获取更多根数以保持相似的时间覆盖
                    klines_1h = await self.exchange.get_klines(coin, "1h", limit * 4)
                    logger.info(f"  [{coin}] 1hK线获取成功（fallback）: {len(klines_1h)}根")
                    return klines_1h
                except Exception as e2:
                    logger.error(f"  [{coin}] 1hK线 fallback也失败: {e2}")
                    raise
            else:
                logger.error(f"  [{coin}] {interval}K线获取失败: {e}")
                raise

    async def fetch_symbol_data(self, symbol: str) -> Dict:
        """获取单个币种的完整市场数据。

        Args:
            symbol: 币种符号（如"BTC"或"BTCUSDT"）

        Returns:
            Dict: 完整的市场数据，包含：
                - current_price: 当前价格
                - price_change_24h: 24小时涨跌幅
                - volume_24h: 24小时成交量
                - high_24h: 24小时最高价
                - low_24h: 24小时最低价
                - klines_4h: 4小时K线列表（12根，48小时数据）
                - klines_15m: 15分钟K线列表（6根，1.5小时数据）
                - orderbook: 订单簿深度
                - funding_rate: 资金费率
                - open_interest: 持仓量
                - mark_price: 标记价格
        """
        await self._ensure_connection()

        # 标准化币种符号
        coin = symbol.replace("USDT", "").replace("-PERP", "")

        logger.info(f"获取 {coin} 的完整市场数据（Hyperliquid）")
        start_time = time.time()

        try:
            # 并发获取所有数据（带详细日志）
            api_start = time.time()
            logger.debug(f"  [{coin}] 开始并发获取5个API...")

            results = await asyncio.gather(
                self.exchange.get_ticker_24h(coin),
                self._get_klines_with_fallback(coin, "4h", 12),
                self.exchange.get_klines(coin, "15m", 6),
                self.exchange.get_orderbook(coin, 10),
                self.exchange.get_funding_rate(coin),
                return_exceptions=True
            )

            api_duration = time.time() - api_start
            logger.info(f"  [{coin}] 5个API并发获取完成，耗时 {api_duration:.2f}秒")

            # 解析结果
            ticker, klines_4h, klines_15m, orderbook, funding = results

            # 记录每个API的结果状态
            if isinstance(ticker, Exception):
                logger.warning(f"  [{coin}] ticker获取失败: {ticker}")
            if isinstance(klines_4h, Exception):
                logger.warning(f"  [{coin}] 4hK线获取失败: {klines_4h}")
            if isinstance(klines_15m, Exception):
                logger.warning(f"  [{coin}] 15mK线获取失败: {klines_15m}")
            if isinstance(orderbook, Exception):
                logger.warning(f"  [{coin}] orderbook获取失败: {orderbook}")
            if isinstance(funding, Exception):
                logger.warning(f"  [{coin}] funding_rate获取失败: {funding}")

            # 组装数据
            data = {
                "current_price": ticker.get("last_price", 0),
                "price_change_24h": ticker.get("price_change_percent_24h", 0),
                "volume_24h": ticker.get("volume_24h", 0),
                "high_24h": ticker.get("high_24h", 0),
                "low_24h": ticker.get("low_24h", 0),
                "klines_4h": klines_4h if not isinstance(klines_4h, Exception) else [],
                "klines_15m": klines_15m if not isinstance(klines_15m, Exception) else [],
                "orderbook": orderbook if not isinstance(orderbook, Exception) else {},
                "funding_rate": funding.get("funding_rate", 0) if not isinstance(funding, Exception) else 0.0,
                "open_interest": {"latest": 0, "average": 0},  # Hyperliquid暂无OI数据
                "mark_price": ticker.get("last_price", 0),
                "index_price": ticker.get("last_price", 0),
                "exchange": "hyperliquid"
            }

            total_duration = time.time() - start_time
            logger.info(
                f"✅ [{coin}] 数据获取成功，总耗时 {total_duration:.2f}秒 | "
                f"价格=${data['current_price']:.2f}, "
                f"24h涨跌={data['price_change_24h']:+.2f}%, "
                f"4hK线={len(data['klines_4h'])}根, "
                f"15mK线={len(data['klines_15m'])}根"
            )

            return data

        except Exception as e:
            logger.error(f"获取 {coin} 市场数据失败: {e}")
            raise

    async def fetch_all(self, symbols: List[str]) -> Dict[str, Dict]:
        """批量获取多个币种的市场数据。

        Args:
            symbols: 币种符号列表

        Returns:
            Dict[str, Dict]: 币种到市场数据的映射
        """
        await self._ensure_connection()

        logger.info(f"🔄 批量获取 {len(symbols)} 个币种的市场数据（Hyperliquid）")
        fetch_all_start = time.time()

        # 并发获取所有币种数据
        logger.debug(f"  创建 {len(symbols)} 个并发任务...")
        tasks = [self.fetch_symbol_data(symbol) for symbol in symbols]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        fetch_all_duration = time.time() - fetch_all_start
        logger.info(f"⏱️ 批量获取API调用完成，总耗时 {fetch_all_duration:.2f}秒")

        # 组装结果
        market_data = {}
        for symbol, result in zip(symbols, results):
            if isinstance(result, Exception):
                logger.error(f"  ❌ 获取 {symbol} 数据失败: {result}")
            else:
                coin = symbol.replace("USDT", "").replace("-PERP", "")
                market_data[coin + "USDT"] = result  # 统一使用USDT后缀

        successful = len(market_data)
        logger.info(f"✅ 批量获取完成: {successful}/{len(symbols)} 个币种成功，总耗时 {fetch_all_duration:.2f}秒")

        return market_data

    def format_klines_for_ai(self, klines: List[dict], interval: str) -> str:
        """格式化K线数据用于AI分析。

        Args:
            klines: K线数据列表
            interval: 时间间隔

        Returns:
            str: 格式化的K线文本
        """
        if not klines:
            return f"**{interval} K线数据**: 无\n"

        lines = [f"**{interval} K线数据** (最近{len(klines)}根):\n"]

        # 显示最近5根K线的详细信息
        recent_klines = klines[-5:] if len(klines) > 5 else klines

        for i, kline in enumerate(recent_klines, 1):
            dt = datetime.fromtimestamp(kline["time"] / 1000)
            lines.append(
                f"{i}. {dt.strftime('%m-%d %H:%M')} | "
                f"O:{kline['open']:.2f} H:{kline['high']:.2f} "
                f"L:{kline['low']:.2f} C:{kline['close']:.2f} "
                f"V:{kline['volume']:.2f}\n"
            )

        # 添加价格序列（用于技术分析）
        prices = [k["close"] for k in klines]
        if len(prices) >= 3:
            latest = prices[-1]
            prev1 = prices[-2] if len(prices) >= 2 else latest
            prev2 = prices[-3] if len(prices) >= 3 else prev1

            change_1 = ((latest - prev1) / prev1 * 100) if prev1 > 0 else 0
            change_2 = ((prev1 - prev2) / prev2 * 100) if prev2 > 0 else 0

            lines.append(f"价格变化: 最近{change_1:+.2f}%, 前期{change_2:+.2f}%\n")

            # 趋势判断
            if len(prices) >= 8:
                recent_8 = prices[-8:]
                trend = sum(1 for i in range(1, len(recent_8)) if recent_8[i] > recent_8[i-1])
                if trend >= 6:
                    lines.append(f"短期趋势: 上升\n")
                elif trend <= 2:
                    lines.append(f"短期趋势: 下降\n")
                else:
                    lines.append(f"短期趋势: 震荡\n")

        return "".join(lines)

    def format_orderbook_for_ai(self, orderbook: dict) -> str:
        """格式化订单簿数据用于AI分析。

        Args:
            orderbook: 订单簿数据

        Returns:
            str: 格式化的订单簿文本
        """
        if not orderbook or not orderbook.get("bids") or not orderbook.get("asks"):
            return "**订单簿**: 暂无数据\n"

        lines = ["**订单簿深度**:\n"]

        bids = orderbook["bids"][:5]
        asks = orderbook["asks"][:5]

        # 买盘
        lines.append("买盘 (bid):\n")
        for i, (px, sz) in enumerate(bids, 1):
            lines.append(f"  {i}. ${px:.2f} ({sz:.4f})\n")

        # 卖盘
        lines.append("卖盘 (ask):\n")
        for i, (px, sz) in enumerate(asks, 1):
            lines.append(f"  {i}. ${px:.2f} ({sz:.4f})\n")

        # 买卖价差
        if bids and asks:
            spread = asks[0][0] - bids[0][0]
            spread_pct = (spread / bids[0][0] * 100) if bids[0][0] > 0 else 0
            lines.append(f"买卖价差: ${spread:.2f} ({spread_pct:.3f}%)\n")

        return "".join(lines)


async def test_hyperliquid_market_data():
    """测试Hyperliquid市场数据获取。"""
    fetcher = HyperliquidMarketDataFetcher()

    try:
        # 获取BTC数据
        print("获取BTC市场数据...")
        data = await fetcher.fetch_symbol_data("BTC")

        print(f"\n当前价格: ${data['current_price']:.2f}")
        print(f"24h涨跌: {data['price_change_24h']:+.2f}%")
        print(f"24h成交量: ${data['volume_24h']:,.0f}")
        print(f"4h K线数量: {len(data['klines_4h'])}")
        print(f"15m K线数量: {len(data['klines_15m'])}")
        print(f"资金费率: {data['funding_rate']:.4f}%")

        print("\n4小时K线数据（最近3根）:")
        print(fetcher.format_klines_for_ai(data['klines_4h'], "4小时"))

        print("\n15分钟K线数据（最近3根）:")
        print(fetcher.format_klines_for_ai(data['klines_15m'], "15分钟"))

        print("\n订单簿数据:")
        print(fetcher.format_orderbook_for_ai(data['orderbook']))

    finally:
        await fetcher.close()


if __name__ == "__main__":
    asyncio.run(test_hyperliquid_market_data())


async def fetch_market_data_via_exchange(
    exchange: 'HyperliquidSDK',
    symbols: List[str]
) -> Dict[str, Dict]:
    """使用已存在的SDK连接获取市场数据（避免重复连接）。

    这是方案A的核心函数，用于复用交易器已建立的SDK连接，
    而不是创建新的连接，从而避免多次SDK连接导致的超时问题。

    Args:
        exchange: 已建立的HyperliquidSDK实例（来自交易器的executor.exchange）
        symbols: 币种符号列表

    Returns:
        Dict[str, Dict]: 币种到市场数据的映射
    """
    logger.info(f"🔄 复用现有SDK连接获取 {len(symbols)} 个币种的市场数据")
    fetch_all_start = time.time()

    # 使用现有的SDK实例创建临时fetcher
    temp_fetcher = HyperliquidMarketDataFetcher(use_placeholder_key=True)
    temp_fetcher.exchange = exchange  # 直接使用传入的SDK连接
    temp_fetcher._connected = True    # 标记为已连接

    try:
        logger.debug(f"  创建 {len(symbols)} 个并发任务...")
        tasks = [temp_fetcher.fetch_symbol_data(symbol) for symbol in symbols]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        fetch_all_duration = time.time() - fetch_all_start
        logger.info(f"⏱️ 批量获取API调用完成，总耗时 {fetch_all_duration:.2f}秒")

        market_data = {}
        for symbol, result in zip(symbols, results):
            if isinstance(result, Exception):
                logger.error(f"  ❌ 获取 {symbol} 数据失败: {result}")
            else:
                coin = symbol.replace("USDT", "").replace("-PERP", "")
                market_data[coin + "USDT"] = result  # 统一使用USDT后缀

        successful = len(market_data)
        logger.info(f"✅ 批量获取完成: {successful}/{len(symbols)} 个币种成功，总耗时 {fetch_all_duration:.2f}秒")

        return market_data
    finally:
        # 不关闭连接（因为连接不属于我们）
        temp_fetcher.exchange = None
        temp_fetcher._connected = False
