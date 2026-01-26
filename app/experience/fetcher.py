"""Hyperliquid 交易数据获取器。

负责从 Hyperliquid 交易所获取历史交易数据。
"""

from typing import List, Dict, Optional
from datetime import datetime

from app.config import settings
from app.utils.logger import logger


class HyperliquidTradeFetcher:
    """Hyperliquid 交易数据获取器。

    从 Hyperliquid SDK 获取用户的历史交易记录。
    """

    def __init__(self, info=None):
        """初始化获取器。

        Args:
            info: Hyperliquid Info 实例（SDK的查询接口）
                  如果为 None，需要在使用前通过 set_info() 设置
        """
        self.info = info
        logger.debug("HyperliquidTradeFetcher 初始化完成")

    def set_info(self, info):
        """设置 Hyperliquid Info 实例。

        Args:
            info: Hyperliquid Info 实例
        """
        self.info = info
        logger.debug("Hyperliquid Info 实例已设置")

    async def fetch_recent_trades(
        self,
        address: str,
        limit: int = None
    ) -> List[dict]:
        """获取最近的历史交易记录。

        Args:
            address: Hyperliquid 钱包地址
            limit: 获取交易数量，默认从 settings 读取

        Returns:
            List[dict]: 标准化的交易数据列表

        Raises:
            ValueError: 如果 info 未设置或地址为空
            NetworkError: 网络请求失败
        """
        if not self.info:
            raise ValueError("Hyperliquid Info 实例未设置，请先调用 set_info()")

        if not address:
            raise ValueError("钱包地址不能为空")

        if limit is None:
            limit = settings.EXPERIENCE_TRADE_COUNT

        try:
            logger.info(f"开始从 Hyperliquid 获取交易数据: address={address}, limit={limit}")

            # 调用 Hyperliquid SDK 的 user_fills() API
            # 这个方法返回该地址的所有成交记录
            fills_response = self.info.user_fills(address=address)

            if not fills_response:
                logger.warning(f"未获取到交易数据: address={address}")
                return []

            # 标准化交易数据
            trades = []
            for fill in fills_response[:limit]:
                try:
                    trade = self._parse_trade_data(fill)
                    if trade:
                        trades.append(trade)
                except Exception as e:
                    logger.warning(f"解析交易数据失败: {e}, 原始数据: {fill}")
                    continue

            logger.info(f"成功获取 {len(trades)} 笔交易记录")

            return trades

        except Exception as e:
            logger.error(f"获取 Hyperliquid 交易数据失败: {e}")
            raise

    def _parse_trade_data(self, fill: dict) -> Optional[dict]:
        """解析单笔交易数据为标准格式。

        Args:
            fill: Hyperliquid SDK 返回的原始交易数据

        Returns:
            dict: 标准化的交易数据，如果解析失败返回 None
        """
        try:
            # Hyperliquid 的 user_fills 返回格式：
            # {
            #   "coin": "BTC",
            #   "px": 95000.0,
            #   "sz": 0.1,
            #   "side": "B" or "A", (Buy/Ask)
            #   "time": 1736990400,
            #   "oid": 12345,
            #   "fee": -0.95,
            #   "closedPnl": 150.0,  # 如果是平仓
            #   "startPosition": 0.1,
            #   "crossed": true/false
            # }

            coin = fill.get("coin", "")
            if not coin:
                return None

            # 判断买卖方向
            sz = float(fill.get("sz", 0))
            side_str = fill.get("side", "B")
            side = "BUY" if side_str == "B" or sz > 0 else "SELL"

            # 处理时间戳（Hyperliquid 返回毫秒时间戳）
            timestamp_raw = fill.get("time", 0)

            # 安全处理时间戳
            try:
                if timestamp_raw and timestamp_raw > 0:
                    # 判断是毫秒还是秒（毫秒时间戳通常大于13位）
                    if timestamp_raw > 1000000000000:  # 毫秒时间戳
                        timestamp_ms = int(timestamp_raw)
                        timestamp_sec = timestamp_raw / 1000
                    else:  # 秒时间戳
                        timestamp_ms = int(timestamp_raw * 1000)
                        timestamp_sec = timestamp_raw

                    # 验证时间戳范围（1970-2100年）
                    if 0 < timestamp_sec < 4102444800:  # 2100-01-01
                        time_readable = datetime.fromtimestamp(timestamp_sec).strftime('%Y-%m-%d %H:%M:%S')
                    else:
                        time_readable = ""
                        timestamp_ms = 0
                else:
                    timestamp_ms = 0
                    time_readable = ""
            except (OSError, ValueError, OverflowError) as e:
                logger.warning(f"时间戳转换失败: {timestamp_raw}, 错误: {e}")
                timestamp_ms = 0
                time_readable = ""

            trade = {
                "time": timestamp_ms,
                "time_readable": time_readable,
                "coin": coin,
                "symbol": f"{coin}USDT",  # 标准化交易对名称
                "side": side,
                "direction": fill.get("dir", ""),  # 交易方向（Open Long, Close Short等）
                "quantity": abs(sz),
                "price": float(fill.get("px", 0)),
                "fee": float(fill.get("fee", 0)),
                "closed_pnl": float(fill.get("closedPnl", 0)) if "closedPnl" in fill else None,
                "start_position": fill.get("startPosition", ""),  # 起始仓位
                "order_id": str(fill.get("oid", "")),
                "crossed": fill.get("crossed", False),  # 是否通过taker成交
                "execution_type": "Market",  # Hyperliquid 主要使用市价单
                "hash": fill.get("hash", ""),  # 交易哈希
            }

            return trade

        except Exception as e:
            logger.warning(f"解析交易数据失败: {e}")
            return None

    def calculate_statistics(self, trades: List[dict]) -> dict:
        """计算交易统计数据。

        Args:
            trades: 交易数据列表

        Returns:
            dict: 包含统计信息的字典
        """
        if not trades:
            return {
                "total_trades": 0,
                "total_pnl": 0,
                "win_rate": 0,
                "max_profit": 0,
                "max_loss": 0,
                "profit_factor": 0
            }

        # 统计有 closedPnl 的交易（平仓交易）
        closed_trades = [t for t in trades if t.get("closed_pnl") is not None]

        if not closed_trades:
            return {
                "total_trades": len(trades),
                "closed_trades": 0,
                "total_pnl": 0,
                "win_rate": 0,
                "max_profit": 0,
                "max_loss": 0,
                "profit_factor": 0
            }

        pnls = [t["closed_pnl"] for t in closed_trades]
        total_pnl = sum(pnls)

        winning_trades = [pnl for pnl in pnls if pnl > 0]
        losing_trades = [pnl for pnl in pnls if pnl < 0]

        win_rate = (len(winning_trades) / len(pnls)) * 100 if pnls else 0
        max_profit = max(winning_trades) if winning_trades else 0
        max_loss = min(losing_trades) if losing_trades else 0

        # 盈亏比 = 总盈利 / 总亏损的绝对值
        total_profit = sum(winning_trades)
        total_loss = abs(sum(losing_trades))
        profit_factor = total_profit / total_loss if total_loss > 0 else 0

        stats = {
            "total_trades": len(trades),
            "closed_trades": len(closed_trades),
            "total_pnl": total_pnl,
            "win_rate": win_rate,
            "winning_trades": len(winning_trades),
            "losing_trades": len(losing_trades),
            "max_profit": max_profit,
            "max_loss": max_loss,
            "profit_factor": profit_factor,
        }

        logger.debug(f"交易统计: {stats}")
        return stats
