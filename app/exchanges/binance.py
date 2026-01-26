"""币安期货交易所接口实现。

支持功能：
- 现货交割和永续合约
- 双向持仓（同时持有多空）
- 测试网支持
"""

from typing import List, Optional, Dict, Any

# 创建自定义异常类（兼容）
class ClientError(Exception):
    def __init__(self, message: str, code: int = None, status_code: int = None):
        self.message = message
        self.code = code
        self.status_code = status_code
        super().__init__(message)

try:
    # 尝试使用UMFutures（binance-connector 3.x+）
    from binance.um_futures import UMFutures as BinanceUMFutures
except ImportError:
    try:
        # 降级方案：使用python-binance
        from binance.client import Client as _BinanceClient

        # 创建UMFutures的包装器
        class BinanceUMFutures:
            """UMFutures包装器（兼容python-binance）。"""

            def __init__(self, key: str, secret: str, testnet: bool = False):
                self.client = _BinanceClient(
                    api_key=key,
                    api_secret=secret,
                    testnet=testnet
                )

            def ping(self):
                return self.client.ping()

            def account(self):
                return self.client.futures_account()

            def positions(self):
                return self.client.futures_position_information()

            def new_order(self, **kwargs):
                return self.client.futures_create_order(**kwargs)

            def change_leverage(self, symbol: str, leverage: int):
                return self.client.futures_change_leverage(
                    symbol=symbol,
                    leverage=leverage
                )

            def cancel_open_orders(self, symbol: str):
                return self.client.futures_cancel_all_open_orders(symbol=symbol)

            def ticker_price(self, symbol: str):
                return self.client.get_symbol_ticker(symbol=symbol)

            def exchange_info(self):
                return self.client.futures_exchange_info()

        print("[INFO] 使用python-binance兼容模式")

    except ImportError:
        raise ImportError(
            "请安装币安SDK: pip install binance-connector 或 pip install python-binance"
        )

from app.exchanges.base import (
    BaseExchange,
    BalanceInfo,
    PositionInfo,
    OrderResult,
    NetworkError,
    AuthenticationError,
    InsufficientBalance,
    SymbolNotFound,
    InvalidOrderError,
    ExchangeError,
)
from app.utils.logger import logger
from app.utils import retry_async


class BinanceFutures(BaseExchange):
    """币安期货实现。

    支持USDT合约（U本位合约）。
    """

    # 类常量
    MAX_LEVERAGE = 125  # 最大杠杆
    DEFAULT_TIMEOUT = 10  # 默认超时（秒）

    def __init__(self, config: dict):
        """初始化币安期货。

        Args:
            config: 配置字典，必须包含 api_key 和 secret_key
        """
        super().__init__(config)

        api_key = config.get("api_key")
        api_secret = config.get("secret_key")

        if not api_key or not api_secret:
            raise ValueError("API密钥未配置，需要提供 api_key 和 secret_key")

        # 初始化币安客户端
        if self.testnet:
            logger.info("使用币安测试网")
            self.client = BinanceUMFutures(
                key=api_key,
                secret=api_secret,
                testnet=True
            )
        else:
            self.client = BinanceUMFutures(
                key=api_key,
                secret=api_secret
            )

        # 缓存交易规则（避免频繁请求）
        self._exchange_info_cache = None
        self._symbol_filters_cache = {}

        logger.info(f"BinanceFutures 初始化完成 (testnet={self.testnet})")

    async def connect(self) -> bool:
        """建立连接。"""
        try:
            # 测试连接
            self.client.ping()
            logger.info("币安期货连接成功")
            return True
        except Exception as e:
            logger.error(f"币安期货连接失败: {e}")
            raise NetworkError(f"连接失败: {e}")

    async def disconnect(self) -> bool:
        """断开连接。"""
        try:
            # 币安客户端不需要显式关闭连接
            logger.info("币安期货连接已关闭")
            return True
        except Exception as e:
            logger.error(f"关闭连接失败: {e}")
            return False

    async def get_balance(self) -> BalanceInfo:
        """获取账户余额。"""
        try:
            account = self.client.account()

            total_wallet_balance = float(account.get("totalWalletBalance", 0))
            available_balance = float(account.get("availableBalance", 0))

            # Binance没有withdrawable字段，使用availableBalance
            # Binance没有单独的totalMarginUsed字段，计算为总余额-可用余额
            total_margin_used = total_wallet_balance - available_balance

            return BalanceInfo(
                total_wallet_balance=total_wallet_balance,
                withdrawable=available_balance,
                total_margin_used=total_margin_used,
                total_unrealized_profit=float(account.get("totalUnrealizedProfit", 0)),
            )
        except ClientError as e:
            logger.error(f"获取余额失败: {e}")
            if e.status_code == 401:
                raise AuthenticationError(f"认证失败: {e}")
            raise ExchangeError(f"获取余额失败: {e}")
        except Exception as e:
            logger.error(f"获取余额异常: {e}")
            raise NetworkError(f"网络错误: {e}")

    async def get_positions(self) -> List[PositionInfo]:
        """获取所有持仓。"""
        try:
            positions = self.client.positions()

            result = []
            for pos in positions:
                position_amt = float(pos.get("positionAmt", 0))

                # 只返回有持仓的
                if position_amt != 0:
                    # Binance API 提供了开仓时间（updateTime 字段）
                    open_time = int(pos.get("updateTime", 0))

                    result.append(PositionInfo(
                        symbol=pos["symbol"],
                        side="long" if position_amt > 0 else "short",
                        position_amt=abs(position_amt),
                        entry_price=float(pos["entryPrice"]),
                        mark_price=float(pos["markPrice"]),
                        un_realized_profit=float(pos["unRealizedProfit"]),
                        leverage=int(pos["leverage"]),
                        liquidation_price=float(pos["liquidationPrice"]),
                        open_time=open_time,
                        # Binance 需要单独查询止盈止损，这里先留空
                        take_profit_price=None,
                        stop_loss_price=None,
                    ))

            logger.debug(f"获取到 {len(result)} 个持仓")
            return result

        except ClientError as e:
            logger.error(f"获取持仓失败: {e}")
            raise ExchangeError(f"获取持仓失败: {e}")
        except Exception as e:
            logger.error(f"获取持仓异常: {e}")
            raise NetworkError(f"网络错误: {e}")

    async def set_leverage(self, symbol: str, leverage: int) -> bool:
        """设置杠杆倍数。"""
        if not 1 <= leverage <= self.MAX_LEVERAGE:
            raise ValueError(f"杠杆必须在1-{self.MAX_LEVERAGE}之间")

        try:
            self.client.change_leverage(
                symbol=symbol,
                leverage=leverage
            )
            logger.info(f"{symbol} 杠杆设置为 {leverage}x")
            return True

        except ClientError as e:
            logger.error(f"设置杠杆失败 ({symbol}, {leverage}x): {e}")
            return False

    async def open_long(
        self,
        symbol: str,
        quantity: float,
        leverage: int
    ) -> OrderResult:
        """开多仓。"""
        try:
            # 先设置杠杆
            await self.set_leverage(symbol, leverage)

            # 格式化数量
            formatted_qty = await self.format_quantity(symbol, quantity)

            # 下市价单（BUY = 开多）
            order = self.client.new_order(
                symbol=symbol,
                side="BUY",
                positionSide="LONG",
                type="MARKET",
                quantity=formatted_qty
            )

            logger.info(f"开多仓成功: {symbol} {quantity} @{leverage}x")

            return OrderResult(
                order_id=int(order.get("orderId", 0)),
                symbol=order.get("symbol"),
                price=float(order.get("avgPrice", 0)) if "avgPrice" in order else None,
                quantity=quantity,
                status="filled"
            )

        except ClientError as e:
            error_code = e.code
            error_msg = e.message

            logger.error(f"开多仓失败 ({symbol}): {error_msg}")

            # 处理特定错误
            if error_code == -2019:
                return OrderResult(
                    symbol=symbol,
                    quantity=quantity,
                    status="failed",
                    error="余额不足"
                )
            elif error_code == -1121:
                return OrderResult(
                    symbol=symbol,
                    quantity=quantity,
                    status="failed",
                    error="交易对不存在"
                )

            return OrderResult(
                symbol=symbol,
                quantity=quantity,
                status="failed",
                error=error_msg
            )

    async def open_short(
        self,
        symbol: str,
        quantity: float,
        leverage: int
    ) -> OrderResult:
        """开空仓。"""
        try:
            await self.set_leverage(symbol, leverage)

            formatted_qty = await self.format_quantity(symbol, quantity)

            # 下市价单（SELL = 开空）
            order = self.client.new_order(
                symbol=symbol,
                side="SELL",
                positionSide="SHORT",
                type="MARKET",
                quantity=formatted_qty
            )

            logger.info(f"开空仓成功: {symbol} {quantity} @{leverage}x")

            return OrderResult(
                order_id=int(order.get("orderId", 0)),
                symbol=order.get("symbol"),
                price=float(order.get("avgPrice", 0)) if "avgPrice" in order else None,
                quantity=quantity,
                status="filled"
            )

        except ClientError as e:
            error_msg = e.message
            logger.error(f"开空仓失败 ({symbol}): {error_msg}")

            return OrderResult(
                symbol=symbol,
                quantity=quantity,
                status="failed",
                error=error_msg
            )

    async def close_long(
        self,
        symbol: str,
        quantity: float = 0
    ) -> OrderResult:
        """平多仓。"""
        try:
            # 如果quantity=0，获取当前持仓
            if quantity == 0:
                positions = await self.get_positions()
                for pos in positions:
                    if pos.symbol == symbol and pos.side == "long":
                        quantity = pos.position_amt
                        break

            if quantity == 0:
                return OrderResult(
                    symbol=symbol,
                    quantity=0,
                    status="failed",
                    error="没有找到多仓"
                )

            formatted_qty = await self.format_quantity(symbol, quantity)

            # 平多仓 = SELL
            order = self.client.new_order(
                symbol=symbol,
                side="SELL",
                positionSide="LONG",
                type="MARKET",
                quantity=formatted_qty
            )

            logger.info(f"平多仓成功: {symbol} {quantity}")

            return OrderResult(
                order_id=int(order.get("orderId", 0)),
                symbol=symbol,
                quantity=quantity,
                status="filled"
            )

        except ClientError as e:
            error_msg = e.message
            logger.error(f"平多仓失败 ({symbol}): {error_msg}")

            return OrderResult(
                symbol=symbol,
                quantity=quantity,
                status="failed",
                error=error_msg
            )

    async def close_short(
        self,
        symbol: str,
        quantity: float = 0
    ) -> OrderResult:
        """平空仓。"""
        try:
            if quantity == 0:
                positions = await self.get_positions()
                for pos in positions:
                    if pos.symbol == symbol and pos.side == "short":
                        quantity = pos.position_amt
                        break

            if quantity == 0:
                return OrderResult(
                    symbol=symbol,
                    quantity=0,
                    status="failed",
                    error="没有找到空仓"
                )

            formatted_qty = await self.format_quantity(symbol, quantity)

            # 平空仓 = BUY
            order = self.client.new_order(
                symbol=symbol,
                side="BUY",
                positionSide="SHORT",
                type="MARKET",
                quantity=formatted_qty
            )

            logger.info(f"平空仓成功: {symbol} {quantity}")

            return OrderResult(
                order_id=int(order.get("orderId", 0)),
                symbol=symbol,
                quantity=quantity,
                status="filled"
            )

        except ClientError as e:
            error_msg = e.message
            logger.error(f"平空仓失败 ({symbol}): {error_msg}")

            return OrderResult(
                symbol=symbol,
                quantity=quantity,
                status="failed",
                error=error_msg
            )

    async def get_market_price(self, symbol: str) -> float:
        """获取当前市场价格。"""
        try:
            ticker = self.client.ticker_price(symbol=symbol)
            return float(ticker.get("price", 0))

        except ClientError as e:
            logger.error(f"获取价格失败 ({symbol}): {e}")
            raise SymbolNotFound(f"交易对不存在: {symbol}")
        except Exception as e:
            logger.error(f"获取价格异常 ({symbol}): {e}")
            raise NetworkError(f"网络错误: {e}")

    async def set_stop_loss(
        self,
        symbol: str,
        position_side: str,
        quantity: float,
        stop_price: float
    ) -> bool:
        """设置止损单。"""
        try:
            formatted_qty = await self.format_quantity(symbol, quantity)
            side = "SELL" if position_side == "LONG" else "BUY"

            self.client.new_order(
                symbol=symbol,
                side=side,
                positionSide=position_side,
                type="STOP_MARKET",
                stopPrice=str(stop_price),
                quantity=formatted_qty,
                reduceOnly="true"
            )

            logger.info(f"设置止损成功: {symbol} {position_side} @{stop_price}")
            return True

        except ClientError as e:
            logger.error(f"设置止损失败 ({symbol}): {e}")
            return False

    async def set_take_profit(
        self,
        symbol: str,
        position_side: str,
        quantity: float,
        take_profit_price: float
    ) -> bool:
        """设置止盈单。"""
        try:
            formatted_qty = await self.format_quantity(symbol, quantity)
            side = "SELL" if position_side == "LONG" else "BUY"

            self.client.new_order(
                symbol=symbol,
                side=side,
                positionSide=position_side,
                type="LIMIT",
                price=str(take_profit_price),
                quantity=formatted_qty,
                reduceOnly="true",
                timeInForce="GTC"
            )

            logger.info(f"设置止盈成功: {symbol} {position_side} @{take_profit_price}")
            return True

        except ClientError as e:
            logger.error(f"设置止盈失败 ({symbol}): {e}")
            return False

    async def cancel_all_orders(self, symbol: str) -> bool:
        """取消该币种的所有挂单。"""
        try:
            self.client.cancel_open_orders(symbol=symbol)
            logger.info(f"取消所有订单成功: {symbol}")
            return True

        except ClientError as e:
            logger.error(f"取消订单失败 ({symbol}): {e}")
            return False

    async def format_quantity(self, symbol: str, quantity: float) -> str:
        """格式化数量精度。"""
        try:
            # 获取交易规则
            filters = await self._get_symbol_filters(symbol)

            for filter_obj in filters:
                if filter_obj["filterType"] == "LOT_SIZE":
                    step_size = float(filter_obj["stepSize"])

                    # 计算小数位数
                    if "." in str(step_size):
                        precision = len(str(step_size).rstrip("0").split(".")[1])
                    else:
                        precision = 0

                    # 向下取整到步长
                    formatted = int(quantity / step_size) * step_size
                    return f"{formatted:.{precision}f}"

            # 默认3位小数
            return f"{quantity:.3f}"

        except Exception as e:
            logger.warning(f"格式化数量失败 ({symbol}, {quantity}): {e}，使用默认值")
            return f"{quantity:.3f}"

    async def get_order_history(
        self,
        symbol: str,
        limit: int = 100,
        order_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """获取Binance期货订单历史。

        用于查找被动平仓（止损、强平）的实际成交价格。

        Args:
            symbol: 交易对符号（如 "BTCUSDT"）
            limit: 返回记录数量限制
            order_id: 可选，查询特定订单ID

        Returns:
            订单历史列表
        """
        try:
            # 方案1: 查询账户交易历史（更准确，包含实际成交）
            # 使用 futures_account_trade 获取用户成交记录
            trades = []

            if order_id:
                # 查询特定订单
                order = self.client.query_order(symbol=symbol, orderId=order_id)
                trades = [order]
            else:
                # 查询最近的订单历史
                # Binance API: futures_account_trades 历史交易
                trades_result = self.client.futures_account_trades(
                    symbol=symbol,
                    limit=limit
                )
                trades = trades_result

            result = []
            for trade in trades:
                # 计算平均价格
                price = float(trade.get("price", 0))
                qty = float(trade.get("qty", 0))
                quote_qty = float(trade.get("quoteQty", 0))

                # 如果price为0（可能发生在市价单），从quoteQty计算
                if price == 0 and qty > 0:
                    price = quote_qty / qty

                result.append({
                    "order_id": str(trade.get("orderId", "")),
                    "symbol": trade.get("symbol", symbol),
                    "side": trade.get("side", ""),  # BUY/SELL
                    "order_type": trade.get("type", ""),  # MARKET/LIMIT
                    "quantity": qty,
                    "filled_quantity": qty,  # account trades都是已成交的
                    "avg_price": price,
                    "status": "FILLED",
                    "time": int(trade.get("time", 0)),  # 毫秒时间戳
                    "commission": float(trade.get("commission", 0)),
                    "realized_pnl": 0.0  # Binance需要单独计算
                })

            logger.debug(f"获取到 {len(result)} 条订单历史: {symbol}")
            return result

        except ClientError as e:
            logger.error(f"获取订单历史失败 ({symbol}): {e}")
            raise ExchangeError(f"获取订单历史失败: {e}")
        except Exception as e:
            logger.error(f"获取订单历史异常 ({symbol}): {e}")
            raise NetworkError(f"网络错误: {e}")

    async def _get_symbol_filters(self, symbol: str) -> list:
        """获取交易对过滤规则（带缓存）。"""
        # 检查缓存
        if symbol in self._symbol_filters_cache:
            return self._symbol_filters_cache[symbol]

        try:
            # 获取交易所信息
            if self._exchange_info_cache is None:
                self._exchange_info_cache = self.client.exchange_info()

            # 查找对应交易对的规则
            for s in self._exchange_info_cache.get("symbols", []):
                if s["symbol"] == symbol:
                    filters = s.get("filters", [])
                    self._symbol_filters_cache[symbol] = filters
                    return filters

            raise SymbolNotFound(f"交易对不存在: {symbol}")

        except ClientError as e:
            logger.error(f"获取交易规则失败 ({symbol}): {e}")
            raise SymbolNotFound(f"交易对不存在: {symbol}")
