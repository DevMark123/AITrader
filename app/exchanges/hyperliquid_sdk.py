"""Hyperliquid DEX 交易所接口实现（使用官方SDK）。

基于Hyperliquid官方Python SDK实现。
支持功能：
- 永续合约交易
- 私钥签名
- 测试网支持
"""

import sys
import json
import asyncio
import time
from typing import List, Dict, Any, Optional

try:
    from hyperliquid.info import Info
    from hyperliquid.exchange import Exchange
    from hyperliquid.utils import constants
    SDK_AVAILABLE = True
except ImportError as e:
    SDK_AVAILABLE = False
    SDK_IMPORT_ERROR = str(e)

from app.config import settings
from app.exchanges.base import (
    BaseExchange,
    BalanceInfo,
    PositionInfo,
    OrderResult,
    ExchangeError,
    NetworkError,
    SymbolNotFound,
)
from app.utils.logger import logger


class HyperliquidSDK(BaseExchange):
    """Hyperliquid DEX 实现（使用官方SDK）。

    基于：
    - Hyperliquid官方Python SDK
    - https://pypi.org/project/hyperliquid-python-sdk/
    """

    # 类常量
    MAX_LEVERAGE = 50  # Hyperliquid最大杠杆

    def __init__(self, config: dict):
        """初始化 Hyperliquid DEX。

        Args:
            config: 配置字典，必须包含 private_key
        """
        super().__init__(config)

        # 检查依赖
        if not SDK_AVAILABLE:
            error_msg = (
                "Hyperliquid需要hyperliquid-python-sdk库。"
                "请运行: pip install hyperliquid-python-sdk"
            )
            if 'SDK_IMPORT_ERROR' in globals():
                error_msg += f"\n导入错误: {SDK_IMPORT_ERROR}"
            raise ImportError(error_msg)

        private_key = config.get("private_key")

        if not private_key:
            raise ValueError("私钥未配置，需要提供 private_key")

        # 处理 SecretStr 类型（pydantic settings）
        if hasattr(private_key, 'get_secret_value'):
            private_key = private_key.get_secret_value()

        # 清理私钥格式：移除 0x 前缀和空格
        private_key = private_key.strip()
        if private_key.startswith('0x'):
            private_key = private_key[2:]

        # 验证私钥格式
        if not all(c in '0123456789abcdefABCDEF' for c in private_key):
            logger.error(f"私钥格式错误: 包含非十六进制字符。前100字符: {private_key[:100]}")
            raise ValueError("私钥格式错误：必须是纯十六进制字符串")

        self.private_key = private_key
        self.testnet = config.get("testnet", False)

        # 获取连接过期时间配置（默认30分钟）
        connection_ttl = config.get("connection_ttl", 1800)
        self._connection_ttl = float(connection_ttl)

        # 设置API端点
        if self.testnet:
            self.base_url = constants.TESTNET_API_URL
            logger.debug("使用 Hyperliquid 测试网")
        else:
            self.base_url = constants.MAINNET_API_URL

        # 创建Info实例（查询接口）
        self.info = Info(self.base_url, skip_ws=True)

        # 禁用代理：如果 info 有 _session 属性，清除代理设置
        if hasattr(self.info, '_session') and self.info._session:
            # httpx.AsyncClient 使用 proxies=None 禁用代理
            if hasattr(self.info._session, 'proxies'):
                self.info._session.proxies = None
            logger.debug("已禁用 Hyperliquid Info 实例的代理")

        # Exchange实例（交易接口）- 延迟初始化
        self.exchange = None
        self.address = None

        # 缓存meta信息
        self._meta: dict = None
        self._asset_map: dict = {}

        # 请求限流 - 记录上次请求时间
        self._last_request_time: float = 0
        self._min_request_interval: float = 0.7  # 最小请求间隔（秒）- 优化：1.0秒→0.7秒

        # 持仓缓存 - 存储持仓的开仓时间
        # 格式: { "symbol": { "side": "long/short", "open_time": 毫秒时间戳, "quantity": 数量 } }
        self._position_cache: dict = {}

        # 挂单缓存 - 减少重复调用 frontend_open_orders
        self._open_orders_cache: List[dict] = []
        self._open_orders_cache_time: float = 0
        self._open_orders_cache_ttl: float = 10.0  # 缓存有效期10秒

        # SDK 连接管理
        self._connection_time: float = 0  # 连接建立时间
        self._is_connected: bool = False
        self._last_connect_attempt_time: float = 0  # 上次尝试连接的时间
        self._min_connect_interval: float = 30.0  # 连接尝试最小间隔（秒）

        logger.debug(f"HyperliquidSDK 初始化完成 (testnet={self.testnet}, connection_ttl={self._connection_ttl:.0f}秒)")

    async def _rate_limit(self):
        """请求限流 - 确保请求间隔不小于最小间隔。"""
        current_time = time.time()
        time_since_last_request = current_time - self._last_request_time

        if time_since_last_request < self._min_request_interval:
            wait_time = self._min_request_interval - time_since_last_request
            logger.debug(f"请求限流: 等待 {wait_time:.3f} 秒")
            await asyncio.sleep(wait_time)

        self._last_request_time = time.time()

    async def _retry_on_429(self, func, *args, max_retries=2, **kwargs):
        """当遇到HTTP 429时自动重试（带指数退避和超时保护）。

        优化：减少重试次数和等待时间，避免长时间阻塞
        - 重试次数：从5次减少到2次
        - 最长等待：从16秒减少到4秒
        - 最坏情况：2次 × 15秒超时 + 4秒等待 = 34秒
        """
        from hyperliquid.utils.error import ClientError
        from app.config import settings
        import time  # 用于性能计时

        start_time = time.time()

        for attempt in range(max_retries):
            try:
                # 在线程池中执行同步函数，添加超时保护
                result = await asyncio.wait_for(
                    asyncio.to_thread(func, *args, **kwargs),
                    timeout=settings.EXCHANGE_TIMEOUT_SECONDS
                )

                # 记录成功的请求
                duration = time.time() - start_time
                if duration > 3.0:  # 超过3秒的请求记录为警告
                    logger.warning(
                        f"⚠️ API 请求响应较慢: {func.__name__} "
                        f"耗时 {duration:.2f}秒 (尝试 {attempt + 1}/{max_retries})"
                    )
                else:
                    logger.debug(
                        f"✅ API 请求成功: {func.__name__} "
                        f"耗时 {duration:.2f}秒"
                    )

                return result
            except asyncio.TimeoutError:
                if attempt < max_retries - 1:
                    # 优化的指数退避策略：2秒、4秒（最多4秒）
                    wait_time = min(2 ** (attempt + 1), 4)
                    logger.warning(
                        f"请求超时（超过{settings.EXCHANGE_TIMEOUT_SECONDS}秒），"
                        f"第 {attempt + 1}/{max_retries} 次重试，"
                        f"等待 {wait_time} 秒..."
                    )
                    await asyncio.sleep(wait_time)
                else:
                    total_time = time.time() - start_time
                    logger.error(
                        f"请求超时，已重试 {max_retries} 次，"
                        f"总耗时 {total_time:.2f}秒，放弃"
                    )
                    raise NetworkError(f"请求超时: {func.__name__}")
            except ClientError as e:
                if e.status == 429 and attempt < max_retries - 1:
                    # 优化的指数退避: 2s, 4s（最多4秒）
                    backoff_time = min(2 ** (attempt + 1), 4)
                    logger.warning(
                        f"遇到HTTP 429限流，第 {attempt + 1}/{max_retries} 次重试，"
                        f"等待 {backoff_time} 秒..."
                    )
                    await asyncio.sleep(backoff_time)
                    # 重试前等待额外时间
                    await self._rate_limit()
                else:
                    # 最后一次重试失败或其他错误，抛出异常
                    raise
            except Exception as e:
                # 其他错误直接抛出
                raise NetworkError(f"请求失败: {e}")

    def _is_connection_expired(self) -> bool:
        """检查连接是否已过期。

        Returns:
            bool: True 表示连接已过期，需要重新连接
        """
        if not self._is_connected:
            return True

        current_time = time.time()
        connection_age = current_time - self._connection_time

        if connection_age > self._connection_ttl:
            logger.info(f"SDK 连接已过期（连接时长: {connection_age:.0f}秒，TTL: {self._connection_ttl:.0f}秒）")
            return True

        return False

    async def _ensure_connection(self):
        """确保 SDK 连接有效，如果过期则重新连接。

        此方法应在所有需要连接的操作前调用。
        """
        # 如果连接有效，直接返回
        if not self._is_connection_expired():
            return

        # 检查是否在短时间内重复尝试连接
        current_time = time.time()
        time_since_last_attempt = current_time - self._last_connect_attempt_time

        if time_since_last_attempt < self._min_connect_interval:
            logger.warning(
                f"距离上次连接尝试仅 {time_since_last_attempt:.0f} 秒，"
                f"等待 {self._min_connect_interval - time_since_last_attempt:.0f} 秒后再试..."
            )
            # 等待剩余时间
            await asyncio.sleep(self._min_connect_interval - time_since_last_attempt)

        # 尝试连接
        if self._is_connected:
            logger.info("SDK 连接已过期，正在重新连接...")
        else:
            logger.info("SDK 未连接，正在建立连接...")

        try:
            await self.connect()
            # connect() 成功时会更新 _last_connect_attempt_time，这里不需要再更新
        except Exception:
            # 记录失败时间，避免频繁重试
            self._last_connect_attempt_time = current_time
            raise

    async def connect(self) -> bool:
        """建立连接。"""
        try:
            # 记录总开始时间
            connect_start = time.time()

            # 先关闭旧连接（如果存在）
            if self._is_connected:
                await self.disconnect()

            # ========================================
            # 第1步: 获取 meta 信息（已有超时保护）
            # ========================================
            await self._rate_limit()
            step_start = time.time()
            logger.debug("开始获取 Hyperliquid meta 信息...")

            try:
                self._meta = await asyncio.wait_for(
                    asyncio.to_thread(self.info.meta),
                    timeout=settings.EXCHANGE_TIMEOUT_SECONDS
                )
                logger.debug(f"✅ Meta 信息获取成功 (耗时: {time.time()-step_start:.3f}秒)")
            except asyncio.TimeoutError:
                raise NetworkError(f"获取 meta 信息超时（超过{settings.EXCHANGE_TIMEOUT_SECONDS}秒）")

            # 构建asset名称到索引的映射
            self._asset_map = {}
            universe = self._meta.get('universe', [])

            for idx, asset_info in enumerate(universe):
                if isinstance(asset_info, dict):
                    asset_name = asset_info.get('name', '')
                else:
                    asset_name = str(asset_info)

                self._asset_map[asset_name] = idx

            logger.debug(f"已加载 {len(self._asset_map)} 个交易对")

            # ========================================
            # 第2步: 获取钱包 account 对象
            # ========================================
            step_start = time.time()
            logger.debug("开始生成钱包地址...")
            wallet_address = self._get_wallet_address()
            logger.debug(f"✅ 钱包地址生成完成: {wallet_address[:10]}... (耗时: {time.time()-step_start:.3f}秒)")

            # ========================================
            # 第3步: 初始化 Exchange 实例（使用预获取的 meta）
            # ========================================
            step_start = time.time()
            logger.debug("开始初始化 Exchange 实例...")

            try:
                # ✅ 关键修改：传递预获取的 meta，并添加超时保护
                self.exchange = await asyncio.wait_for(
                    asyncio.to_thread(
                        Exchange,
                        wallet=self.account,
                        base_url=self.base_url,
                        meta=self._meta,  # ✅ 传递预获取的 meta，避免重复请求
                        vault_address=None,
                        account_address=self.address,
                    ),
                    timeout=5.0  # ✅ 添加 5 秒超时保护
                )

                # 禁用代理：如果 exchange 有 _session 属性，清除代理设置
                if hasattr(self.exchange, '_session') and self.exchange._session:
                    if hasattr(self.exchange._session, 'proxies'):
                        self.exchange._session.proxies = None
                    logger.debug("✅ 已禁用 Hyperliquid Exchange 实例的代理")

                logger.debug(f"✅ Exchange 实例初始化成功 (耗时: {time.time()-step_start:.3f}秒)")
            except asyncio.TimeoutError:
                raise NetworkError("Exchange 实例初始化超时（超过5秒）")

            # ========================================
            # 第4步: 验证连接配置
            # ========================================
            logger.info(f"🔍 Hyperliquid 配置:")
            logger.info(f"  - testnet: {self.testnet}")
            logger.info(f"  - base_url: {self.base_url}")
            logger.info(f"  - wallet_address: {self.address}")

            logger.info(f"🔍 Exchange 实例:")
            logger.info(f"  - exchange.base_url: {self.exchange.base_url}")
            logger.info(f"  - exchange.wallet.address: {self.exchange.wallet.address}")
            logger.info(f"  - exchange.account_address: {self.exchange.account_address}")
            logger.info(f"  - exchange.vault_address: {self.exchange.vault_address}")

            # 记录连接时间
            self._connection_time = time.time()
            self._is_connected = True
            self._last_connect_attempt_time = time.time()  # 记录成功连接的时间

            total_duration = time.time() - connect_start
            logger.info(f"✅ SDK 连接已建立（TTL: {self._connection_ttl:.0f}秒，总耗时: {total_duration:.3f}秒）")
            return True

        except Exception as e:
            logger.error(f"❌ Hyperliquid SDK 连接失败: {e}")
            self._is_connected = False
            # 不在这里更新 _last_connect_attempt_time，因为会在 _ensure_connection 中更新
            raise NetworkError(f"连接失败: {e}")

    def _get_wallet_address(self) -> str:
        """从私钥获取钱包地址。"""
        try:
            from eth_account import Account
            account = Account.from_key(self.private_key)
            self.address = account.address
            self.account = account  # 保存account对象
            return self.address
        except Exception as e:
            raise ValueError(f"无法从私钥获取地址: {e}")

    async def disconnect(self) -> bool:
        """断开连接并清理资源。"""
        try:
            # 关闭 Info 实例的 HTTP 会话
            if hasattr(self.info, '_session') and self.info._session:
                await self.info._session.close()
                logger.debug("Hyperliquid Info HTTP 会话已关闭")

            # 关闭 Exchange 实例的 HTTP 会话
            if hasattr(self.exchange, '_session') and self.exchange._session:
                await self.exchange._session.close()
                logger.debug("Hyperliquid Exchange HTTP 会话已关闭")

            # 清除连接状态
            self._is_connected = False
            self._connection_time = 0

            logger.debug("Hyperliquid SDK 连接已关闭")
            return True

        except Exception as e:
            logger.warning(f"关闭 Hyperliquid SDK 连接时出错: {e}")
            return True  # 即使出错也返回 True，避免阻塞

    async def close(self):
        """关闭连接并清理资源。"""
        await self.disconnect()

    async def __aenter__(self):
        """异步上下文管理器入口。

        用法:
            async with HyperliquidSDK(config) as sdk:
                await sdk.connect()
                # ... 使用 sdk ...
        """
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """异步上下文管理器退出，确保连接被关闭。

        即使发生异常也会调用 disconnect()。
        """
        await self.disconnect()
        return False

    def _get_asset_index(self, symbol: str) -> int:
        """获取交易对的asset索引。

        Args:
            symbol: 交易对符号（如"ETH"）

        Returns:
            int: asset索引

        Raises:
            SymbolNotFound: 交易对不存在
        """
        # 移除可能的后缀
        coin = symbol.replace("USDT", "").replace("-PERP", "")

        if coin not in self._asset_map:
            raise SymbolNotFound(f"交易对不存在: {symbol}")

        return self._asset_map[coin]

    def _update_position_cache(self, coin: str, side: str, quantity: float, open_time: int = None):
        """更新持仓缓存。

        Args:
            coin: 币种名称
            side: 持仓方向 ("long" or "short")
            quantity: 持仓数量
            open_time: 开仓时间（毫秒时间戳），如果为None则使用当前时间
        """
        if open_time is None:
            open_time = int(time.time() * 1000)

        self._position_cache[coin] = {
            "side": side,
            "open_time": open_time,
            "quantity": quantity
        }


    def _get_position_open_time(self, coin: str, side: str) -> int | None:
        """从缓存获取持仓开仓时间。

        Args:
            coin: 币种名称
            side: 持仓方向

        Returns:
            开仓时间（毫秒时间戳），如果缓存中不存在则返回None
        """
        cached = self._position_cache.get(coin)
        if cached and cached["side"] == side:
            return cached["open_time"]
        return None

    def _clear_position_cache(self, coin: str = None):
        """清除持仓缓存。

        Args:
            coin: 币种名称，如果为None则清除所有缓存
        """
        if coin:
            if coin in self._position_cache:
                del self._position_cache[coin]
                logger.debug(f"清除持仓缓存: {coin}")
        else:
            self._position_cache.clear()
            logger.debug("清除所有持仓缓存")

    async def _get_open_orders_cached(self) -> List[dict]:
        """获取挂单（带缓存）。

        使用缓存机制避免频繁调用 frontend_open_orders API。

        Returns:
            挂单列表
        """
        current_time = time.time()

        # 检查缓存是否有效
        if (self._open_orders_cache and
            current_time - self._open_orders_cache_time < self._open_orders_cache_ttl):
            logger.debug(f"使用挂单缓存（缓存时间: {current_time - self._open_orders_cache_time:.2f}秒）")
            return self._open_orders_cache

        # 缓存过期或为空，重新获取
        logger.debug("挂单缓存过期，重新获取...")
        self._open_orders_cache = await self.get_open_orders()
        self._open_orders_cache_time = current_time

        return self._open_orders_cache

    def _invalidate_open_orders_cache(self):
        """使挂单缓存失效。

        在执行交易操作（开仓、平仓、设置止盈止损）后调用此方法。
        """
        if self._open_orders_cache:
            logger.debug("使挂单缓存失效")
            self._open_orders_cache = []
            self._open_orders_cache_time = 0

    async def get_balance(self) -> BalanceInfo:
        """获取账户余额（合并现货和永续合约账户）。"""
        try:
            # 确保连接有效
            await self._ensure_connection()

            # 应用请求限流
            await self._rate_limit()

            # 同时获取现货和永续合约账户状态
            user_state, spot_user_state = await asyncio.gather(
                self._retry_on_429(self.info.user_state, self.address),
                self._retry_on_429(self.info.spot_user_state, self.address),
                return_exceptions=True
            )

            # 处理可能的异常
            if isinstance(user_state, Exception):
                raise ExchangeError(f"获取永续合约账户状态失败: {user_state}")
            if isinstance(spot_user_state, Exception):
                raise ExchangeError(f"获取现货账户状态失败: {spot_user_state}")

            # 解析永续合约账户余额
            margin_summary = user_state.get("marginSummary", {})
            futures_account_value = float(margin_summary.get("accountValue", 0))
            futures_margin_used = float(margin_summary.get("totalMarginUsed", 0))

            # 解析现货账户余额
            spot_balance = 0.0
            balances = spot_user_state.get("balances", [])
            for balance_item in balances:
                if isinstance(balance_item, dict):
                    coin = balance_item.get("coin", "")
                    total = float(balance_item.get("total", "0"))
                    # 累加所有稳定币余额（USDC, USDT, USDH, USDE等）
                    if coin in ("USDC", "USDT", "USDH", "USDE", "USDT0"):
                        spot_balance += total
                        logger.debug(f"现货余额 {coin}: {total}")

            # Hyperliquid 账户合并后，spot_balance 实际是合并后的总余额
            total_wallet_balance = spot_balance

            # 计算总的未实现盈亏：累加永续合约所有持仓的未实现盈亏
            asset_positions = user_state.get("assetPositions", [])
            total_unrealized = 0.0
            for asset_pos in asset_positions:
                position = asset_pos.get("position", {})
                # 检查是否有持仓 (szi != "0")
                if position.get("szi", "0") != "0":
                    total_unrealized += float(position.get("unrealizedPnl", 0))

            # 可用余额 = 总余额 - 已用保证金
            withdrawable = total_wallet_balance - futures_margin_used

            logger.info(
                f"💰 余额详情: 总余额=${total_wallet_balance:.2f}, "
                f"已用保证金=${futures_margin_used:.2f}, "
                f"可用余额=${withdrawable:.2f}"
            )

            return BalanceInfo(
                total_wallet_balance=total_wallet_balance,
                withdrawable=withdrawable,
                total_margin_used=futures_margin_used,
                total_unrealized_profit=total_unrealized,
            )

        except Exception as e:
            logger.error(f"获取余额失败: {e}")
            raise ExchangeError(f"获取余额失败: {e}")

    async def get_positions(self) -> List[PositionInfo]:
        """获取所有持仓（包含止盈止损信息）。"""
        try:
            # 确保连接有效
            await self._ensure_connection()

            # 应用请求限流
            await self._rate_limit()

            # 获取用户状态（带重试机制）
            user_state = await self._retry_on_429(self.info.user_state, self.address)

            # 调试：记录user_state的结构
            asset_positions = user_state.get("assetPositions", [])
            for idx, ap in enumerate(asset_positions):
                pos = ap.get("position", {})
                szi = pos.get("szi", "0")

            result = []

            # 获取所有挂单（使用缓存机制）
            open_orders = await self._get_open_orders_cached()

            # 构建币种到止盈止损的映射
            tpsl_map = {}
            for order in open_orders:
                if order.get("is_position_tpsl", False):
                    coin = order.get("coin", "")
                    tp_px = order.get("tp_px")
                    sl_px = order.get("sl_px")

                    if coin not in tpsl_map:
                        tpsl_map[coin] = {"tp": None, "sl": None}

                    if tp_px:
                        tpsl_map[coin]["tp"] = tp_px
                    if sl_px:
                        tpsl_map[coin]["sl"] = sl_px


            # 用于跟踪当前持仓的币种，以便清理已平仓的缓存
            current_coins = set()

            # 预先获取所有币种的价格（一次性调用，避免循环中多次请求）
            all_mids = {}
            try:
                await self._rate_limit()
                all_mids = await self._retry_on_429(self.info.all_mids)
            except Exception as e:
                logger.warning(f"获取 all_mids 失败: {e}，将使用 markPx 或 entryPx")

            for asset_pos in asset_positions:
                position = asset_pos.get("position", {})

                szi = position.get("szi", "0")
                if szi and szi != "0" and float(szi) != 0:
                    position_size = float(szi)
                    entry_price = float(position.get("entryPx", 0))
                    unrealized_pnl = float(position.get("unrealizedPnl", 0))
                    leverage = int(position.get("leverage", {}).get("value", 1))
                    liquidation_price = float(position.get("liquidationPx", 0))

                    # 从API获取保证金和收益率
                    margin_used = float(position.get("marginUsed", 0)) if position.get("marginUsed") else None
                    return_on_equity = float(position.get("returnOnEquity", 0)) if position.get("returnOnEquity") else None

                    # 获取币种名称 - 直接使用coin字段
                    coin = position.get("coin", "")

                    if not coin:
                        continue

                    # 记录当前持仓的币种
                    current_coins.add(coin)

                    # 确定持仓方向
                    side = "long" if position_size > 0 else "short"

                    # 优先从缓存获取开仓时间，如果没有则使用当前时间并更新缓存
                    open_time = self._get_position_open_time(coin, side)

                    if open_time is None:
                        # 缓存中没有，使用当前时间作为开仓时间
                        open_time = int(time.time() * 1000)
                        # 更新缓存
                        self._update_position_cache(coin, side, abs(position_size), open_time)
                        logger.info(f"新持仓 {coin} {side}，设置开仓时间为当前时间: {open_time}")
                    else:
                        logger.debug(f"从缓存获取 {coin} {side} 开仓时间: {open_time}")

                    # 获取当前价格（标记价）- 优先使用 position 中的 markPx
                    mark_price = float(position.get("markPx", 0)) if position.get("markPx") else None
                    if not mark_price:
                        # 从预获取的 all_mids 中获取价格
                        mark_price = float(all_mids.get(coin, entry_price))

                    # 从挂单中获取止盈止损信息
                    take_profit_price = tpsl_map.get(coin, {}).get("tp")
                    stop_loss_price = tpsl_map.get(coin, {}).get("sl")


                    result.append(PositionInfo(
                        symbol=coin,
                        side=side,
                        position_amt=position_size,  # ⚠️ 保留符号，用于判断持仓方向
                        entry_price=entry_price,
                        mark_price=mark_price,
                        un_realized_profit=unrealized_pnl,
                        leverage=leverage,
                        liquidation_price=liquidation_price,
                        margin_used=margin_used,
                        return_on_equity=return_on_equity,
                        take_profit_price=take_profit_price,
                        stop_loss_price=stop_loss_price,
                        open_time=open_time,
                    ))

            # 清理已平仓的缓存（不在当前持仓中的币种）
            cached_coins = set(self._position_cache.keys())
            cleared_coins = cached_coins - current_coins
            if cleared_coins:
                for coin in cleared_coins:
                    self._clear_position_cache(coin)
                logger.debug(f"清理已平仓的缓存: {cleared_coins}")

            return result

        except Exception as e:
            # 连接失败时返回空列表，不抛出异常
            logger.error(f"获取持仓失败，返回空列表: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return []

    async def get_open_positions_symbols(self) -> Dict[str, dict]:
        """获取当前持仓的币种列表(用于交易配对)。

        返回格式: {"BTC": {"szi": "0.5", "unrealizedPnl": "100"}, ...}

        Returns:
            Dict[str, dict]: {symbol: position_info}
        """
        try:
            # 确保连接有效
            await self._ensure_connection()

            # 应用请求限流
            await self._rate_limit()

            # 获取用户状态
            user_state = await self._retry_on_429(self.info.user_state, self.address)

            asset_positions = user_state.get("assetPositions", [])

            open_positions = {}
            for asset_pos in asset_positions:
                position = asset_pos.get("position", {})
                coin = position.get("coin", "")
                szi = position.get("szi", "0")  # 持仓数量(字符串,带符号)

                # 只返回非零持仓
                if coin and szi != "0":
                    open_positions[coin] = {
                        "szi": szi,
                        "unrealizedPnl": position.get("unrealizedPnl", "0"),
                        "leverage": position.get("leverage", {}).get("value", "1"),
                    }

            return open_positions

        except Exception as e:
            logger.error(f"获取当前持仓失败: {e}")
            raise

    async def set_leverage(self, symbol: str, leverage: int) -> bool:
        """设置杠杆倍数。"""
        if not 1 <= leverage <= self.MAX_LEVERAGE:
            raise ValueError(f"杠杆必须在1-{self.MAX_LEVERAGE}之间")

        try:
            # 确保连接有效
            await self._ensure_connection()

            # 移除后缀获取币种名称
            coin = symbol.replace("USDT", "").replace("-PERP", "")

            # 使用SDK的leverage设置功能
            # update_leverage(leverage, name, is_cross=True)
            result = self.exchange.update_leverage(
                leverage=leverage,
                name=coin,
                is_cross=False  # 使用隔离保证金
            )

            if result.get("status") == "ok":
                logger.info(f"{symbol} 杠杆设置为 {leverage}x")
                return True
            else:
                logger.error(f"设置杠杆失败: {result}")
                return False

        except Exception as e:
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
            # 确保连接有效
            await self._ensure_connection()

            # 设置杠杆
            try:
                await self.set_leverage(symbol, leverage)
            except Exception as e:
                logger.warning(f"设置杠杆失败，继续下单: {e}")

            # 移除后缀获取币种名称
            coin = symbol.replace("USDT", "").replace("-PERP", "")

            # 格式化数量精度
            formatted_quantity = await self.format_quantity(symbol, quantity)
            logger.info(f"开多仓数量格式化: {symbol}, 原始={quantity}, 格式化后={formatted_quantity}")

            # 使用SDK的market_open函数
            # market_open(name, is_buy, sz, px, slippage, cloid, builder)
            result = self.exchange.market_open(
                name=coin,  # 币种名称
                is_buy=True,  # 买入（做多）
                sz=formatted_quantity,  # 格式化后的数量
                slippage=0.01  # 1%滑点
            )

            # 解析响应
            if isinstance(result, dict):
                status = result.get("status", "")

                if status == "ok":
                    response = result.get("response", {})
                    data = response.get("data", {})
                    statuses = data.get("statuses", [])

                    if statuses and len(statuses) > 0:
                        order_status = statuses[0]

                        # 检查是否有错误
                        if "error" in order_status:
                            return OrderResult(
                                symbol=symbol,
                                quantity=quantity,
                                status="failed",
                                error=order_status["error"]
                            )

                        # 检查是否成交
                        if "filled" in order_status:
                            filled_data = order_status["filled"]

                            # 更新持仓缓存 - 记录开仓时间
                            self._update_position_cache(coin, "long", float(filled_data.get("totalSz", quantity)))

                            # 使挂单缓存失效（因为可能产生了新的挂单）
                            self._invalidate_open_orders_cache()

                            return OrderResult(
                                order_id=filled_data.get("oid"),
                                symbol=symbol,
                                price=float(filled_data.get("avgPx", 0)),
                                quantity=float(filled_data.get("totalSz", quantity)),
                                status="filled"
                            )

                        # 检查是否挂单
                        if "resting" in order_status:
                            return OrderResult(
                                order_id=order_status["resting"].get("oid"),
                                symbol=symbol,
                                price=0.0,
                                quantity=quantity,
                                status="pending"
                            )

            logger.info(f"开多仓成功: {symbol} {quantity} @{leverage}x")

            return OrderResult(
                order_id=None,
                symbol=symbol,
                price=0.0,
                quantity=quantity,
                status="filled"
            )

        except Exception as e:
            logger.error(f"开多仓失败 ({symbol}): {e}")
            return OrderResult(
                symbol=symbol,
                quantity=quantity,
                status="failed",
                error=str(e)
            )

    async def open_short(
        self,
        symbol: str,
        quantity: float,
        leverage: int
    ) -> OrderResult:
        """开空仓。"""
        try:
            # 确保连接有效
            await self._ensure_connection()

            # 设置杠杆
            try:
                await self.set_leverage(symbol, leverage)
            except Exception as e:
                logger.warning(f"设置杠杆失败，继续下单: {e}")

            # 移除后缀获取币种名称
            coin = symbol.replace("USDT", "").replace("-PERP", "")

            # 格式化数量精度
            formatted_quantity = await self.format_quantity(symbol, quantity)
            logger.info(f"开空仓数量格式化: {symbol}, 原始={quantity}, 格式化后={formatted_quantity}")

            # 使用SDK的market_open函数
            result = self.exchange.market_open(
                name=coin,
                is_buy=False,  # 卖出（做空）
                sz=formatted_quantity,
                slippage=0.01
            )

            # 解析响应（与开多仓相同）
            if isinstance(result, dict):
                status = result.get("status", "")

                if status == "ok":
                    response = result.get("response", {})
                    data = response.get("data", {})
                    statuses = data.get("statuses", [])

                    if statuses and len(statuses) > 0:
                        order_status = statuses[0]

                        if "error" in order_status:
                            return OrderResult(
                                symbol=symbol,
                                quantity=quantity,
                                status="failed",
                                error=order_status["error"]
                            )

                        if "filled" in order_status:
                            filled_data = order_status["filled"]

                            # 更新持仓缓存 - 记录开仓时间
                            self._update_position_cache(coin, "short", float(filled_data.get("totalSz", quantity)))

                            # 使挂单缓存失效（因为可能产生了新的挂单）
                            self._invalidate_open_orders_cache()

                            return OrderResult(
                                order_id=filled_data.get("oid"),
                                symbol=symbol,
                                price=float(filled_data.get("avgPx", 0)),
                                quantity=float(filled_data.get("totalSz", quantity)),
                                status="filled"
                            )

            logger.info(f"开空仓成功: {symbol} {quantity} @{leverage}x")

            return OrderResult(
                order_id=None,
                symbol=symbol,
                price=0.0,
                quantity=quantity,
                status="filled"
            )

        except Exception as e:
            logger.error(f"开空仓失败 ({symbol}): {e}")
            return OrderResult(
                symbol=symbol,
                quantity=quantity,
                status="failed",
                error=str(e)
            )

    async def close_long(
        self,
        symbol: str,
        quantity: float = 0
    ) -> OrderResult:
        """平多仓。"""
        try:
            # 确保连接有效
            await self._ensure_connection()

            if quantity == 0:
                positions = await self.get_positions()
                # 移除后缀用于比较（因为pos.symbol返回的是币种名称，如"ETH"）
                target_coin = symbol.replace("USDT", "").replace("-PERP", "")
                logger.info(f"查找多仓: symbol={symbol}, target_coin={target_coin}, 持仓数={len(positions)}")
                for pos in positions:
                    logger.info(f"  检查持仓: {pos.symbol} {pos.side} (数量: {pos.position_amt})")
                    if pos.symbol == target_coin and pos.side == "long":
                        # 取绝对值确保是正数（long应该是正数，但保险起见）
                        quantity = abs(pos.position_amt)
                        logger.info(f"找到多仓: {symbol}, 原始数量: {pos.position_amt}, 平仓数量: {quantity}")
                        break

            if quantity == 0:
                return OrderResult(
                    symbol=symbol,
                    quantity=0,
                    status="failed",
                    error="没有找到多仓"
                )

            # 移除后缀获取币种名称
            coin = symbol.replace("USDT", "").replace("-PERP", "")

            # 确保数量是正数（market_close需要正数）
            close_quantity = abs(quantity)

            # 使用SDK的market_close函数
            result = self.exchange.market_close(coin=coin, sz=close_quantity)

            # 解析响应
            if isinstance(result, dict):
                status = result.get("status", "")

                if status == "ok":
                    # 清除持仓缓存
                    self._clear_position_cache(coin)

                    # 使挂单缓存失效（因为可能产生了新的挂单）
                    self._invalidate_open_orders_cache()

                    logger.info(f"平多仓成功: {symbol} {quantity}")
                    return OrderResult(
                        order_id=None,
                        symbol=symbol,
                        quantity=quantity,
                        status="filled"
                    )

            return OrderResult(
                symbol=symbol,
                quantity=quantity,
                status="failed",
                error="平仓失败"
            )

        except Exception as e:
            logger.error(f"平多仓失败 ({symbol}): {e}")
            return OrderResult(
                symbol=symbol,
                quantity=quantity,
                status="failed",
                error=str(e)
            )

    async def close_short(
        self,
        symbol: str,
        quantity: float = 0
    ) -> OrderResult:
        """平空仓。"""
        try:
            # 确保连接有效
            await self._ensure_connection()

            if quantity == 0:
                positions = await self.get_positions()
                # 移除后缀用于比较（因为pos.symbol返回的是币种名称，如"ETH"）
                target_coin = symbol.replace("USDT", "").replace("-PERP", "")
                for pos in positions:
                    if pos.symbol == target_coin and pos.side == "short":
                        # 取绝对值，因为position_amt对于short是负数
                        quantity = abs(pos.position_amt)
                        logger.info(f"找到空仓: {symbol}, 数量: {pos.position_amt}, 平仓数量: {quantity}")
                        break

            if quantity == 0:
                return OrderResult(
                    symbol=symbol,
                    quantity=0,
                    status="failed",
                    error="没有找到空仓"
                )

            # 移除后缀获取币种名称
            coin = symbol.replace("USDT", "").replace("-PERP", "")

            # 确保数量是正数（market_close需要正数）
            close_quantity = abs(quantity)

            # 使用SDK的market_close函数
            result = self.exchange.market_close(coin=coin, sz=close_quantity)

            # 解析响应
            if isinstance(result, dict):
                status = result.get("status", "")

                if status == "ok":
                    # 清除持仓缓存
                    self._clear_position_cache(coin)

                    # 使挂单缓存失效（因为可能产生了新的挂单）
                    self._invalidate_open_orders_cache()

                    logger.info(f"平空仓成功: {symbol} {quantity}")
                    return OrderResult(
                        order_id=None,
                        symbol=symbol,
                        quantity=quantity,
                        status="filled"
                    )

            return OrderResult(
                symbol=symbol,
                quantity=quantity,
                status="failed",
                error="平仓失败"
            )

        except Exception as e:
            logger.error(f"平空仓失败 ({symbol}): {e}")
            return OrderResult(
                symbol=symbol,
                quantity=quantity,
                status="failed",
                error=str(e)
            )

    async def get_market_price(self, symbol: str) -> float:
        """获取当前市场价格。"""
        try:
            # 确保连接有效
            await self._ensure_connection()

            # 应用请求限流
            await self._rate_limit()

            # 获取所有市场价格（带重试机制）
            all_mids = await self._retry_on_429(self.info.all_mids)

            # 移除可能的后缀
            coin = symbol.replace("USDT", "").replace("-PERP", "")

            if coin in all_mids:
                return float(all_mids[coin])

            raise SymbolNotFound(f"无法获取{symbol}的价格")

        except Exception as e:
            logger.error(f"获取市场价格失败 ({symbol}): {e}")
            return 0.0

    async def cancel_all_orders(self, symbol: str = None) -> bool:
        """取消所有订单。

        Args:
            symbol: 可选，指定交易对

        Returns:
            bool: 是否成功
        """
        try:
            if symbol:
                asset_index = self._get_asset_index(symbol)
                # 取消特定币种的所有订单
                result = self.exchange.cancel_all_orders_for_asset(asset_index)
            else:
                # 取消所有订单
                result = self.exchange.cancel_all_orders()

            return result.get("status") == "ok"

        except Exception as e:
            logger.error(f"取消订单失败: {e}")
            return False

    async def format_quantity(self, symbol: str, quantity: float) -> float:
        """格式化数量精度。"""
        try:
            # 从meta获取币种信息
            coin = symbol.replace("USDT", "").replace("-PERP", "")
            asset_index = self._get_asset_index(symbol)

            universe = self._meta.get('universe', [])

            if asset_index < len(universe):
                asset_info = universe[asset_index]

                if isinstance(asset_info, dict):
                    sz_decimals = asset_info.get('szDecimals', 4)
                    return round(quantity, sz_decimals)

            return round(quantity, 4)

        except Exception as e:
            logger.warning(f"格式化数量失败: {e}")
            return quantity

    async def get_order_history(
        self,
        symbol: str,
        limit: int = 100,
        order_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """获取Hyperliquid订单历史。

        用于查找被动平仓（止损、强平）的实际成交价格。

        Args:
            symbol: 交易对符号（如 "BTCUSDT"）
            limit: 返回记录数量限制
            order_id: 可选，查询特定订单ID

        Returns:
            订单历史列表
        """
        try:
            await self._rate_limit()

            # 获取币种名称（移除USDT后缀）
            coin = symbol.replace("USDT", "").replace("-PERP", "")

            # Hyperliquid SDK: info.user_fills() 获取用户成交历史
            fills_response = self.info.user_fills(
                address=self.address
            )

            # 过滤指定交易对
            fills = [
                f for f in fills_response
                if f.get("coin") == coin
            ][:limit]

            result = []
            for fill in fills:
                # Hyperliquid的fills中，正数表示买入，负数表示卖出
                sz = float(fill.get("sz", 0))
                side = "BUY" if sz > 0 else "SELL"

                result.append({
                    "order_id": str(fill.get("oid", "")),
                    "symbol": symbol,
                    "side": side,
                    "order_type": "MARKET",  # Hyperliquid主要使用市价单
                    "quantity": abs(sz),
                    "filled_quantity": abs(sz),
                    "avg_price": float(fill.get("px", 0)),
                    "status": "FILLED",
                    "time": int(fill.get("time", 0) * 1000),  # 转换为毫秒
                    "commission": float(fill.get("fee", 0)),
                    "realized_pnl": float(fill.get("closedPnl", 0)) if "closedPnl" in fill else 0.0
                })

            logger.debug(f"获取到 {len(result)} 条订单历史: {symbol}")
            return result

        except Exception as e:
            logger.error(f"获取Hyperliquid订单历史失败 ({symbol}): {e}")
            raise NetworkError(f"网络错误: {e}")

    def _round_price_to_sigfigs(self, price: float, sigfigs: int = 5) -> float:
        """将价格四舍五入到指定有效数字位数。

        Hyperliquid要求价格使用5位有效数字（significant figures）。

        Args:
            price: 原始价格
            sigfigs: 有效数字位数（默认5位）

        Returns:
            四舍五入后的价格

        Examples:
            >>> _round_price_to_sigfigs(93000.123)
            93000.0
            >>> _round_price_to_sigfigs(0.123456789)
            0.12346
            >>> _round_price_to_sigfigs(1234567)
            1234600.0
        """
        if price == 0:
            return 0

        # 计算价格的数量级
        magnitude = abs(price)
        multiplier = 1.0

        # 调整到 [1, 10) 范围
        while magnitude >= 10:
            magnitude /= 10
            multiplier /= 10

        while magnitude < 1:
            magnitude *= 10
            multiplier *= 10

        # 应用有效数字精度
        for _ in range(sigfigs - 1):
            multiplier *= 10

        # 四舍五入
        rounded = int(price * multiplier + 0.5) / multiplier
        return rounded

    def _get_sz_decimals(self, coin: str) -> int:
        """获取币种的数量精度（小数位数）。

        Args:
            coin: 币种符号（如 "BTC"）

        Returns:
            小数位数

        Examples:
            >>> _get_sz_decimals("BTC")
            3
            >>> _get_sz_decimals("ETH")
            2
        """
        # 从 meta 信息获取精度
        if self._meta and 'universe' in self._meta:
            for asset in self._meta['universe']:
                if isinstance(asset, dict) and asset.get('name') == coin:
                    return asset.get('szDecimals', 4)

        # 默认精度
        logger.warning(f"未找到 {coin} 的精度信息，使用默认值4")
        return 4

    def _round_to_sz_decimals(self, coin: str, quantity: float) -> float:
        """将数量四舍五入到币种要求的精度。

        Args:
            coin: 币种符号（如 "BTC"）
            quantity: 原始数量

        Returns:
            四舍五入后的数量
        """
        sz_decimals = self._get_sz_decimals(coin)

        # 计算倍数
        multiplier = 10.0 ** sz_decimals

        # 四舍五入
        rounded = int(quantity * multiplier + 0.5) / multiplier
        return rounded

    def calculate_tiered_stop_loss(
        self,
        entry_price: float,
        mark_price: float,
        position_side: str,
        leverage: float = 1.0
    ) -> float:
        """计算分级止损价格。

        分级止损逻辑：
        - 盈利 < 5% → 止损设在 -5%（最大允许亏损5%）
        - 盈利 5-10% → 止损设在 5%（保护5%利润）
        - 盈利 10-15% → 止损设在 10%（保护10%利润）
        - 盈利 15-20% → 止损设在 15%（保护15%利润）
        - 盈利 20-25% → 止损设在 20%（保护20%利润）
        - 盈利 > 25% → 每10%一级，无上限（25%, 35%, 45%, ...）

        示例：
        - 当前盈利 +3% → 止损设在 -5%
        - 当前盈利 +26% → 止损设在 +25%（>25%，每10%一级）
        - 当前盈利 +12% → 止损设在 +10%

        Args:
            entry_price: 入场价格
            mark_price: 标记价格
            position_side: 持仓方向 ("long" or "short")
            leverage: 杠杆倍数（默认1.0）

        Returns:
            计算后的止损价格
        """
        # 计算当前价格变动百分比（未考虑杠杆）
        price_change_pct = 0
        if entry_price > 0:
            if position_side == "long":
                price_change_pct = ((mark_price - entry_price) / entry_price) * 100
            else:  # short
                price_change_pct = ((entry_price - mark_price) / entry_price) * 100

        # 计算当前的杠杆盈亏比例
        current_pnl_pct = price_change_pct * leverage

        # 根据当前盈利确定止损级别
        if current_pnl_pct < 5.0:
            # 盈利 < 5%：固定 -5% 止损（最大允许亏损）
            stop_loss_level = -5.0
        elif current_pnl_pct <= 25.0:
            # 盈利 5%-25%（含）：每5%一级，向下取整
            stop_loss_level = int(current_pnl_pct / 5.0) * 5.0
            if stop_loss_level > 20.0:
                stop_loss_level = 20.0
        else:
            # 盈利 >25%：无上限，每10%一级
            # 例如：26% → 25%, 35% → 35%, 46% → 45%
            stop_loss_level = 25.0 + int((current_pnl_pct - 25.0) / 10.0) * 10.0

        # 将止损级别转换回价格
        target_price_change_pct = stop_loss_level / leverage

        if position_side == "long":
            # 多仓：止损价格 = 入场价 * (1 + 目标价格变动%)
            stop_loss_price = entry_price * (1 + target_price_change_pct / 100)
        else:
            # 空仓：止损价格 = 入场价 * (1 - 目标价格变动%)
            stop_loss_price = entry_price * (1 - target_price_change_pct / 100)

        return stop_loss_price

    async def _get_existing_stop_loss(self, coin: str) -> dict:
        """获取指定币种的现有止损单。

        Args:
            coin: 币种符号（如 "BTC"）

        Returns:
            止损单信息，如果不存在则返回None
        """
        try:
            orders = await self._get_open_orders_cached()  # 使用缓存减少API调用

            for order in orders:
                if (order.get("coin") == coin and
                    order.get("order_type") == "stop_loss" and
                    order.get("is_position_tpsl")):
                    return order

            return None
        except Exception as e:
            logger.error(f"查找现有止损单失败: {e}")
            return None

    async def _cancel_stop_loss(self, order: dict) -> bool:
        """取消止损订单。

        Args:
            order: 订单信息

        Returns:
            bool: 是否取消成功
        """
        try:
            order_id = order.get("order_id")
            coin = order.get("coin")

            # ⚠️ 使用官方SDK的cancel方法（避免422错误）
            result = self.exchange.cancel(name=coin, oid=order_id)

            if result and isinstance(result, dict):
                status = result.get('status', '')
                if status == 'ok':
                    response = result.get('response', {})
                    data = response.get('data', {})
                    statuses = data.get('statuses', [])

                    # 检查取消结果
                    if statuses and len(statuses) > 0:
                        if 'error' in statuses[0]:
                            logger.error(f"取消止损单失败: {statuses[0]['error']}")
                            return False

                    logger.info(f"✅ 止损单已取消: {coin} (订单ID: {order_id})")
                    return True
                else:
                    logger.error(f"❌ 取消止损单失败: {result}")
                    return False

            return False

        except Exception as e:
            logger.error(f"取消止损单异常: {e}")
            import traceback
            traceback.print_exc()
            return False

    async def set_stop_loss(
        self,
        symbol: str,
        position_side: str = None,
        quantity: float = None,
        stop_price: float = None,
        price: float = None,
        auto_calculate: bool = False,
        use_tiered: bool = False
    ) -> bool:
        """设置止损订单（支持动态计算和去重）。

        基于生产环境实现参考：
        https://github.com/the-dev-z/alpha-trading/blob/z-dev-v2/trader/hyperliquid_trader.go

        Args:
            symbol: 交易对符号（如 "BTCUSDT"）
            position_side: 持仓方向 ("LONG" 或 "SHORT")，用于符合 BaseExchange 接口
            quantity: 数量（可选，默认自动查找持仓）
            stop_price: 止损价格（符合 BaseExchange 接口）
            price: 止损价格（向后兼容参数，如果为None且auto_calculate=True，则自动计算）
            auto_calculate: 是否自动计算止损价
            use_tiered: 是否使用分级止损逻辑（默认False，使用当前盈亏-5%逻辑）

        Returns:
            bool: 是否设置成功
        """
        try:
            await self._ensure_connection()

            # 参数兼容性处理：stop_price 和 price 互为别名
            if stop_price is not None:
                price = stop_price
            # 如果两者都为None，且启用auto_calculate，后续会自动计算

            # 移除后缀获取币种
            coin = symbol.replace("USDT", "").replace("-PERP", "")

            # 获取持仓信息
            positions = await self.get_positions()
            target_position = None
            for pos in positions:
                if pos.symbol == coin:
                    target_position = pos
                    break

            if not target_position:
                logger.warning(f"未找到持仓: {symbol}")
                return False

            # 确定持仓方向：优先使用 position_side 参数，否则从持仓获取
            if position_side is not None:
                is_long = position_side.upper() == "LONG"
            else:
                is_long = target_position.position_amt > 0

            # 如果未提供quantity，使用持仓数量
            if quantity is None:
                quantity = abs(target_position.position_amt)

            # 如果启用自动计算，计算止损价
            if price is None and auto_calculate:
                if use_tiered:
                    # 使用分级止损逻辑
                    price = self.calculate_tiered_stop_loss(
                        entry_price=target_position.entry_price,
                        mark_price=target_position.mark_price,
                        position_side=target_position.side,
                        leverage=target_position.leverage
                    )

                    # 计算当前盈亏用于日志
                    price_change_pct = 0
                    if target_position.entry_price > 0:
                        if target_position.side == "long":
                            price_change_pct = ((target_position.mark_price - target_position.entry_price) / target_position.entry_price) * 100
                        else:
                            price_change_pct = ((target_position.entry_price - target_position.mark_price) / target_position.entry_price) * 100
                    current_pnl_pct = price_change_pct * target_position.leverage

                    logger.info(f"分级止损价: ${price:.2f} (入场: ${target_position.entry_price:.2f}, "
                               f"标记: ${target_position.mark_price:.2f}, 杠杆: {target_position.leverage}x, "
                               f"当前盈亏: {current_pnl_pct:+.2f}%)")
                else:
                    # 使用"当前盈亏-5%"逻辑
                    price = self.calculate_dynamic_stop_loss(
                        entry_price=target_position.entry_price,
                        mark_price=target_position.mark_price,
                        position_side=target_position.side,
                        unrealized_pnl=target_position.un_realized_profit,
                        leverage=target_position.leverage
                    )
                    logger.info(f"动态止损价: ${price:.2f} (入场: ${target_position.entry_price:.2f}, "
                               f"标记: ${target_position.mark_price:.2f}, 杠杆: {target_position.leverage}x, "
                               f"盈亏: ${target_position.un_realized_profit:.2f})")

            # 检查是否已存在止损单
            existing_stop_loss = await self._get_existing_stop_loss(coin)

            if existing_stop_loss:
                # 存在旧止损单，先取消
                logger.info(f"发现已有止损单 (触发价: ${existing_stop_loss.get('trigger_price', 'N/A')})，准备取消")
                cancel_success = await self._cancel_stop_loss(existing_stop_loss)

                if not cancel_success:
                    logger.error(f"取消旧止损单失败")
                    return False

                logger.info(f"旧止损单已取消，创建新止损单")

            # 如果提供了数量参数，使用参数值；否则使用持仓数量
            if quantity is not None:
                quantity = abs(quantity)

            # ⚠️ 关键1：根据币种精度要求，四舍五入数量（参考Go实现 roundToSzDecimals）
            rounded_quantity = self._round_to_sz_decimals(coin, quantity)

            # ⚠️ 关键2：价格处理为5位有效数字（参考Go实现 roundPriceToSigfigs）
            rounded_price = self._round_price_to_sigfigs(price)

            # ⚠️ 调试信息：打印持仓方向
            logger.info(f"🔍 调试信息: coin={coin}, position_amt={target_position.position_amt}, "
                       f"is_long={is_long}, 持仓方向={'多仓' if is_long else '空仓'}")

            # ⚠️ 关键3：多仓止损=卖出，空仓止损=买入
            # 如果提供了 position_side 参数，使用它；否则根据持仓判断
            if position_side is not None:
                is_buy = position_side.upper() == "SHORT"  # 空仓平仓需要买入
            else:
                is_buy = not is_long  # 向后兼容：从持仓方向判断

            # ⚠️ 调试信息：打印订单方向
            logger.info(f"🔍 调试信息: is_buy={is_buy}, 订单方向={'买入' if is_buy else '卖出'}, "
                       f"预期: {'Close Short' if not is_long else 'Close Long'}")

            # 构建止损订单
            # ⚠️ 关键发现：尝试使用0作为sz值,表示"整个持仓"
            stop_order = {
                "coin": coin,
                "is_buy": is_buy,
                "sz": 0,  # ⚠️ 使用0表示"整个持仓"(根据官方文档,positionTpsl默认平掉整个持仓)
                "limit_px": rounded_price,  # ⚠️ Price 和 TriggerPx 使用相同值
                "order_type": {
                    "trigger": {
                        "isMarket": True,  # ⚠️ 第1位：触发后使用市价成交
                        "triggerPx": rounded_price,  # ⚠️ 第2位：触发价格
                        "tpsl": "sl"  # ⚠️ 第3位：stop-loss
                    }
                },
                "reduce_only": True
            }

            # ⚠️ 调试信息：打印订单请求
            logger.info(f"🔍 订单请求: {stop_order}")

            logger.info(f"创建止损单: {symbol}, 方向={'买入' if is_buy else '卖出'}, "
                       f"触发价={rounded_price}, 数量={rounded_quantity}")

            # ⚠️ 关键：绕过SDK的bulk_orders，直接调用API以支持grouping参数
            # 原因：SDK的bulk_orders方法硬编码了grouping="na"，不支持positionTpsl
            from hyperliquid.utils.signing import (
                order_request_to_order_wire,
                sign_l1_action,
                get_timestamp_ms
            )

            # 转换为 OrderWire 格式
            asset = self.exchange.info.name_to_asset(coin)
            order_wire = order_request_to_order_wire(stop_order, asset)

            # ⚠️ 调试信息：打印 OrderWire
            logger.info(f"🔍 OrderWire 类型: {type(order_wire)}")
            logger.info(f"🔍 OrderWire 内容: {order_wire}")

            # 尝试打印 is_buy 字段
            if hasattr(order_wire, 'is_buy'):
                logger.info(f"🔍 OrderWire.is_buy: {order_wire.is_buy}")
            if hasattr(order_wire, 'side'):
                logger.info(f"🔍 OrderWire.side: {order_wire.side}")


            # ⚠️ 手动构建 action，使用 grouping="positionTpsl" 与持仓关联
            timestamp = get_timestamp_ms()
            order_action = {
                "type": "order",
                "orders": [order_wire],
                "grouping": "positionTpsl"  # ⚠️ 关键：与持仓关联的TP/SL
            }

            # 签名
            signature = sign_l1_action(
                self.exchange.wallet,
                order_action,
                self.exchange.vault_address,
                timestamp,
                self.exchange.expires_after,
                not self.testnet  # ✅ 修复：is_mainnet 参数（testnet=False => is_mainnet=True）
            )

            # 发送请求（完全模拟 SDK 的 _post_action 方法）
            payload = {
                "action": order_action,
                "nonce": timestamp,
                "signature": signature,
                "vaultAddress": self.exchange.vault_address,  # SDK 也总是包含此字段
                "expiresAfter": self.exchange.expires_after,  # ✅ 添加缺失的 expiresAfter 字段
            }

            result = self.exchange.post("/exchange", payload)

            # 调试：打印完整的API响应
            logger.info(f"止损单API响应: {result}")

            if result and isinstance(result, dict):
                status = result.get('status', '')
                if status == 'ok':
                    response = result.get('response', {})
                    data = response.get('data', {})
                    statuses = data.get('statuses', [])

                    # 调试：打印订单状态
                    logger.info(f"止损单状态: {statuses}")

                    # 检查每个订单的状态
                    for i, order_status in enumerate(statuses):
                        if 'error' in order_status:
                            logger.error(f"止损单 #{i+1} 失败: {order_status['error']}")
                            return False

                    logger.info(f"✅ 止损单设置成功（持仓关联）: {symbol} @${rounded_price}, 数量={rounded_quantity}")
                    return True
                else:
                    logger.error(f"❌ 止损单设置失败: {result}")
                    return False

            return False

        except Exception as e:
            logger.error(f"设置止损失败: {e}")
            import traceback
            traceback.print_exc()
            return False

    async def set_take_profit(
        self,
        symbol: str,
        price: float,
        quantity: float = None
    ) -> bool:
        """设置止盈订单。

        基于生产环境实现参考：
        https://github.com/the-dev-z/alpha-trading/blob/z-dev-v2/trader/hyperliquid_trader.go

        Args:
            symbol: 交易对符号（如 "BTCUSDT"）
            price: 止盈价格
            quantity: 数量（可选，默认自动查找持仓）

        Returns:
            bool: 是否设置成功
        """
        try:
            await self._ensure_connection()

            # 移除后缀获取币种
            coin = symbol.replace("USDT", "").replace("-PERP", "")

            # 获取持仓信息
            is_long = False
            if quantity is None:
                # None：自动查找持仓数量
                positions = await self.get_positions()
                target_coin = coin
                for pos in positions:
                    if pos.symbol == target_coin:
                        quantity = abs(pos.position_amt)
                        is_long = pos.position_amt > 0
                        break
                else:
                    logger.warning(f"未找到持仓: {symbol}")
                    return False
            elif quantity == 0:
                # 0：全仓止盈（需要获取持仓方向，但数量保持为0）
                positions = await self.get_positions()
                for pos in positions:
                    if pos.symbol == coin:
                        is_long = pos.position_amt > 0
                        break
                else:
                    logger.warning(f"无法判断持仓方向: {symbol}")
                    return False
            else:
                # 提供了具体数量，需要判断持仓方向
                positions = await self.get_positions()
                for pos in positions:
                    if pos.symbol == coin:
                        is_long = pos.position_amt > 0
                        break
                else:
                    logger.warning(f"无法判断持仓方向: {symbol}")
                    return False

            quantity = abs(quantity)

            # ⚠️ 关键1：根据币种精度要求，四舍五入数量（参考Go实现 roundToSzDecimals）
            rounded_quantity = self._round_to_sz_decimals(coin, quantity)

            # ⚠️ 关键2：价格处理为5位有效数字（参考Go实现 roundPriceToSigfigs）
            rounded_price = self._round_price_to_sigfigs(price)

            # ⚠️ 关键3：多仓止盈=卖出，空仓止盈=买入
            is_buy = not is_long

            # 构建止盈订单
            # ⚠️ 使用实际数量，如果quantity为None或0则自动适配整个持仓
            order_sz = rounded_quantity if quantity and quantity > 0 else 0
            tp_order = {
                "coin": coin,
                "is_buy": is_buy,
                "sz": order_sz,  # 指定数量或0表示整个持仓
                "limit_px": rounded_price,  # ⚠️ Price 和 TriggerPx 使用相同值
                "order_type": {
                    "trigger": {
                        "isMarket": True,  # ⚠️ 第1位：触发后使用市价成交
                        "triggerPx": rounded_price,  # ⚠️ 第2位：触发价格
                        "tpsl": "tp"  # ⚠️ 第3位：take-profit
                    }
                },
                "reduce_only": True
            }

            logger.info(f"创建止盈单: {symbol}, 方向={'买入' if is_buy else '卖出'}, "
                       f"触发价={rounded_price}, 数量={rounded_quantity}")

            # ⚠️ 关键：绕过SDK的bulk_orders，直接调用API以支持grouping参数
            # 原因：SDK的bulk_orders方法硬编码了grouping="na"，不支持positionTpsl
            from hyperliquid.utils.signing import (
                order_request_to_order_wire,
                sign_l1_action,
                get_timestamp_ms
            )

            # 转换为 OrderWire 格式
            asset = self.exchange.info.name_to_asset(coin)
            order_wire = order_request_to_order_wire(tp_order, asset)

            # ⚠️ 手动构建 action，使用 grouping="positionTpsl" 与持仓关联
            timestamp = get_timestamp_ms()
            order_action = {
                "type": "order",
                "orders": [order_wire],
                "grouping": "positionTpsl"  # ⚠️ 关键：与持仓关联的TP/SL
            }

            # 签名
            signature = sign_l1_action(
                self.exchange.wallet,
                order_action,
                self.exchange.vault_address,
                timestamp,
                self.exchange.expires_after,
                not self.testnet  # ✅ 修复：is_mainnet 参数（testnet=False => is_mainnet=True）
            )

            # 发送请求（完全模拟 SDK 的 _post_action 方法）
            payload = {
                "action": order_action,
                "nonce": timestamp,
                "signature": signature,
                "vaultAddress": self.exchange.vault_address,  # SDK 也总是包含此字段
                "expiresAfter": self.exchange.expires_after,  # ✅ 添加缺失的 expiresAfter 字段
            }

            result = self.exchange.post("/exchange", payload)

            if result and isinstance(result, dict):
                status = result.get('status', '')
                if status == 'ok':
                    response = result.get('response', {})
                    data = response.get('data', {})
                    statuses = data.get('statuses', [])

                    # 检查每个订单的状态
                    for i, order_status in enumerate(statuses):
                        if 'error' in order_status:
                            logger.error(f"止盈单 #{i+1} 失败: {order_status['error']}")
                            return False

                    logger.info(f"✅ 止盈单设置成功（持仓关联）: {symbol} @${rounded_price}, 数量={rounded_quantity}")
                    return True
                else:
                    logger.error(f"❌ 止盈单设置失败: {result}")
                    return False

            return False

        except Exception as e:
            logger.error(f"设置止盈失败: {e}")
            import traceback
            traceback.print_exc()
            return False

    async def get_open_orders(self, symbol: str = None) -> List[dict]:
        """获取挂单（包含止盈止损单）。

        Args:
            symbol: 可选的交易对，如果为None则获取所有挂单

        Returns:
            挂单列表，每个挂单包含: {coin, side, price, quantity, order_id, order_type, tp_px, sl_px}
        """
        try:
            logger.info(f"开始获取挂单，symbol={symbol}")

            # 确保连接有效
            await self._ensure_connection()

            # 应用请求限流
            await self._rate_limit()

            # 优先使用 frontend_open_orders，它包含止盈止损信息（带重试机制）
            orders = await self._retry_on_429(self.info.frontend_open_orders, self.address)

            result = []
            for order in orders:
                # 解析订单信息
                coin = order.get("coin", "")

                # 如果指定了symbol，则过滤
                if symbol:
                    target_coin = symbol.replace("USDT", "").replace("-PERP", "")
                    if coin != target_coin:
                        continue

                # 判断订单类型
                order_type = "limit"
                take_profit_price = None
                stop_loss_price = None

                # 检查是否是止盈止损单
                if order.get("isPositionTpsl", False):
                    # 这是持仓止盈止损单
                    order_type = "tpsl"

                    # 获取触发价格
                    trigger_px = order.get("triggerPx")
                    if trigger_px:
                        trigger_px = float(trigger_px)

                        # 根据 orderType 判断是止盈还是止损
                        order_type_str = order.get("orderType", "")
                        if "take profit" in order_type_str.lower():
                            take_profit_price = trigger_px
                            order_type = "take_profit"
                        elif "stop" in order_type_str.lower():
                            stop_loss_price = trigger_px
                            order_type = "stop_loss"

                order_data = {
                    "coin": coin,
                    "side": order.get("side", ""),  # "B" or "A" (Buy/Ask)
                    "price": float(order.get("limitPx", 0)),
                    "quantity": float(order.get("sz", 0)),
                    "order_id": order.get("oid", 0),
                    "order_type": order_type,
                    "trigger_price": float(order.get("triggerPx", 0)) if order.get("triggerPx") else None,
                    "tp_px": take_profit_price,
                    "sl_px": stop_loss_price,
                    "is_position_tpsl": order.get("isPositionTpsl", False),
                    "is_trigger": order.get("isTrigger", False),
                    "order_type_display": order.get("orderType", "")
                }

                result.append(order_data)

            return result

        except Exception as e:
            logger.error(f"获取挂单失败: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return []

    # ============================================================================
    # 市场数据方法
    # ============================================================================

    async def get_klines(
        self,
        symbol: str,
        interval: str = "1h",
        limit: int = 100
    ) -> List[dict]:
        """获取K线数据。

        Args:
            symbol: 交易对符号（如"BTC"或"BTCUSDT"）
            interval: 时间周期（1m, 5m, 15m, 30m, 1h, 4h, 1d）
            limit: 数据数量

        Returns:
            List[dict]: K线数据列表，每个包含time, open, high, low, close, volume

        Raises:
            ExchangeError: 获取失败
            ValueError: 不支持的参数
        """
        try:
            # 标准化币种符号（移除USDT等后缀）
            coin = symbol.replace("USDT", "").replace("-PERP", "")

            # 确保连接有效
            await self._ensure_connection()

            # 应用请求限流
            await self._rate_limit()

            # 验证时间间隔
            valid_intervals = ["1m", "3m", "5m", "15m", "30m", "1h", "2h", "4h", "6h", "8h", "12h", "1d"]
            if interval not in valid_intervals:
                raise ValueError(
                    f"不支持的时间间隔: {interval}. "
                    f"支持的间隔: {', '.join(valid_intervals)}"
                )

            # 计算时间范围
            # Hyperliquid的candles_snapshot需要startTime和endTime（毫秒时间戳）
            end_time = int(time.time() * 1000)

            # 根据interval计算每根K线的毫秒数
            interval_ms = self._interval_to_milliseconds(interval)
            start_time = end_time - (limit * interval_ms)

            logger.info(f"获取K线数据: {coin} {interval} x{limit}")

            # 调用SDK获取K线数据（带重试机制）
            candles = await self._retry_on_429(
                self.info.candles_snapshot,
                coin,
                interval,
                start_time,
                end_time
            )

            if not candles:
                logger.warning(f"未获取到K线数据: {coin} {interval}")
                return []

            # 转换为标准格式
            result = []
            for candle in candles:
                try:
                    parsed = self._parse_candle_data(candle)
                    result.append(parsed)
                except Exception as e:
                    logger.warning(f"解析K线数据失败: {e}, 跳过此数据")
                    continue

            logger.info(f"成功获取 {len(result)} 条K线数据")

            return result

        except Exception as e:
            logger.error(f"获取K线数据失败 ({symbol}): {e}")
            raise ExchangeError(f"获取K线数据失败: {e}")

    async def get_orderbook(self, symbol: str, depth: int = 10) -> dict:
        """获取订单簿深度。

        Args:
            symbol: 交易对符号
            depth: 深度档数（默认10档）

        Returns:
            dict: 包含bids（买盘）和asks（卖盘）的列表
            格式: {bids: [[px, sz], ...], asks: [[px, sz], ...], timestamp: int}

        Raises:
            ExchangeError: 获取失败
        """
        try:
            # 标准化币种符号
            coin = symbol.replace("USDT", "").replace("-PERP", "")

            # 确保连接有效
            await self._ensure_connection()

            # 应用请求限流
            await self._rate_limit()

            logger.info(f"获取订单簿: {coin} (深度: {depth})")

            # 调用SDK获取订单簿（带重试机制）
            orderbook = await self._retry_on_429(self.info.l2_snapshot, coin)

            if not orderbook:
                logger.warning(f"未获取到订单簿数据: {coin}")
                result = {
                    "bids": [],
                    "asks": [],
                    "timestamp": int(time.time() * 1000)
                }
                return result

            # 解析订单簿数据
            result = self._parse_orderbook_data(orderbook, depth)

            logger.info(
                f"成功获取订单簿: 买盘{len(result['bids'])}档, "
                f"卖盘{len(result['asks'])}档"
            )

            return result

        except Exception as e:
            logger.error(f"获取订单簿失败 ({symbol}): {e}")
            raise ExchangeError(f"获取订单簿失败: {e}")

    async def get_funding_rate(self, symbol: str) -> dict:
        """获取最新资金费率。

        Args:
            symbol: 交易对符号

        Returns:
            dict: 包含以下字段:
                - symbol: 币种名称
                - funding_rate: 最新资金费率
                - timestamp: 更新时间（毫秒时间戳）
                - time: 人类可读时间字符串

        Raises:
            ExchangeError: 获取失败
        """
        try:
            # 标准化币种符号
            coin = symbol.replace("USDT", "").replace("-PERP", "")

            # 确保连接有效
            await self._ensure_connection()

            # 应用请求限流
            await self._rate_limit()

            logger.info(f"获取资金费率: {coin}")

            # 计算时间范围（获取最近24小时的资金费率）
            end_time = int(time.time() * 1000)
            start_time = end_time - (24 * 60 * 60 * 1000)  # 24小时前

            # 调用SDK获取资金费率历史（带重试机制）
            funding_history = await self._retry_on_429(
                self.info.funding_history,
                coin,
                start_time,
                end_time
            )

            if not funding_history or len(funding_history) == 0:
                logger.warning(f"未获取到资金费率数据: {coin}")
                result = {
                    "symbol": coin,
                    "funding_rate": 0.0,
                    "timestamp": end_time,
                    "time": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(end_time / 1000))
                }
                return result

            # 获取最新的资金费率（列表最后一个）
            latest_funding = funding_history[-1]

            result = {
                "symbol": coin,
                "funding_rate": float(latest_funding.get("fundingRate", 0)),
                "timestamp": int(latest_funding.get("time", end_time)),
                "time": time.strftime(
                    "%Y-%m-%d %H:%M:%S",
                    time.gmtime(int(latest_funding.get("time", end_time)) / 1000)
                )
            }

            logger.info(
                f"成功获取资金费率: {coin} = {result['funding_rate']:.6f} "
                f"({result['time']})"
            )

            return result

        except Exception as e:
            logger.error(f"获取资金费率失败 ({symbol}): {e}")
            raise ExchangeError(f"获取资金费率失败: {e}")

    async def get_ticker_24h(self, symbol: str) -> dict:
        """获取24小时ticker数据（通过组合多个API调用构建）。

        注意：Hyperliquid没有直接的24h ticker API，此方法通过组合其他数据构建。

        Args:
            symbol: 交易对符号

        Returns:
            dict: 包含以下字段:
                - symbol: 币种名称
                - last_price: 最新价格
                - price_change_24h: 24小时价格变化（估算）
                - price_change_percent_24h: 24小时涨跌幅（估算）
                - volume_24h: 24小时成交量（估算）
                - high_24h: 24小时最高价（从K线计算）
                - low_24h: 24小时最低价（从K线计算）
                - timestamp: 数据时间戳

        Raises:
            ExchangeError: 获取失败
        """
        try:
            # 标准化币种符号
            coin = symbol.replace("USDT", "").replace("-PERP", "")

            logger.info(f"构建24h ticker数据: {coin}")

            # 获取当前价格
            current_price = await self.get_market_price(symbol)

            # 获取24小时K线数据（用于计算高低价和涨跌幅）
            klines = await self.get_klines(symbol, interval="1h", limit=24)

            if not klines or len(klines) == 0:
                # 如果无法获取K线，返回基础数据
                return {
                    "symbol": coin,
                    "last_price": current_price,
                    "price_change_24h": 0.0,
                    "price_change_percent_24h": 0.0,
                    "volume_24h": 0.0,
                    "high_24h": current_price,
                    "low_24h": current_price,
                    "timestamp": int(time.time() * 1000)
                }

            # 计算统计数据
            high_24h = max(k["high"] for k in klines)
            low_24h = min(k["low"] for k in klines)
            volume_24h = sum(k["volume"] for k in klines)

            # 24小时前的价格（第一根K线的开盘价）
            price_24h_ago = klines[0]["open"]
            price_change = current_price - price_24h_ago
            price_change_percent = (price_change / price_24h_ago * 100) if price_24h_ago > 0 else 0.0

            result = {
                "symbol": coin,
                "last_price": current_price,
                "price_change_24h": price_change,
                "price_change_percent_24h": price_change_percent,
                "volume_24h": volume_24h,
                "high_24h": high_24h,
                "low_24h": low_24h,
                "timestamp": int(time.time() * 1000)
            }

            logger.info(
                f"成功构建ticker数据: {coin} = ${current_price:.2f} "
                f"({price_change_percent:+.2f}%)"
            )

            return result

        except Exception as e:
            logger.error(f"获取ticker数据失败 ({symbol}): {e}")
            raise ExchangeError(f"获取ticker数据失败: {e}")

    def _interval_to_milliseconds(self, interval: str) -> int:
        """将时间间隔转换为毫秒。

        Args:
            interval: 时间间隔字符串（如"1h", "5m", "1d"）

        Returns:
            int: 毫秒数

        Raises:
            ValueError: 不支持的时间间隔
        """
        # 定义时间单位到毫秒的映射
        unit_to_ms = {
            "m": 60 * 1000,           # 分钟
            "h": 60 * 60 * 1000,      # 小时
            "d": 24 * 60 * 60 * 1000  # 天
        }

        # 解析间隔字符串
        if len(interval) < 2:
            raise ValueError(f"无效的时间间隔格式: {interval}")

        # 提取数字和单位
        try:
            value = int(interval[:-1])
            unit = interval[-1]

            if unit not in unit_to_ms:
                raise ValueError(f"不支持的时间单位: {unit}")

            return value * unit_to_ms[unit]

        except ValueError as e:
            raise ValueError(f"无效的时间间隔: {interval}") from e

    def _parse_candle_data(self, candle: dict) -> dict:
        """将Hyperliquid K线数据转换为标准格式。

        Args:
            candle: SDK返回的原始K线数据

        Returns:
            dict: 标准格式的K线数据

        Raw format:
            {t, i, s, o, c, h, l, v, n}

        Standard format:
            {time, open, high, low, close, volume}
        """
        try:
            return {
                "time": int(candle.get("t", 0)),
                "interval": candle.get("i", ""),
                "symbol": candle.get("s", ""),
                "open": float(candle.get("o", 0)),
                "high": float(candle.get("h", 0)),
                "low": float(candle.get("l", 0)),
                "close": float(candle.get("c", 0)),
                "volume": float(candle.get("v", 0)),
                "trades": int(candle.get("n", 0))
            }
        except (ValueError, TypeError) as e:
            logger.warning(f"解析K线数据失败: {e}, 数据: {candle}")
            raise

    def _parse_orderbook_data(self, orderbook: dict, depth: int) -> dict:
        """将Hyperliquid订单簿数据转换为标准格式。

        Args:
            orderbook: SDK返回的原始订单簿数据
            depth: 需要返回的深度档数

        Returns:
            dict: 标准格式的订单簿数据

        Standard format:
            {
                bids: [[px, sz], ...],  # 买盘
                asks: [[px, sz], ...],  # 卖盘
                timestamp: int
            }

        Hyperliquid l2_snapshot格式:
            {
                'coin': 'BTC',
                'time': timestamp,
                'levels': [
                    [买盘levels...],  # levels[0]是买盘列表
                    [卖盘levels...]   # levels[1]是卖盘列表
                ]
            }

        每个level格式: {'px': price, 'sz': size, 'n': num_orders}
        """
        try:
            # 获取时间戳（使用订单簿的时间戳）
            timestamp = int(orderbook.get("time", time.time() * 1000))

            bids = []
            asks = []

            # Hyperliquid的levels格式：levels[0]是买盘，levels[1]是卖盘
            if "levels" in orderbook:
                levels = orderbook["levels"]

                # levels应该是一个包含两个元素的列表
                if isinstance(levels, list) and len(levels) >= 2:
                    # levels[0]是买盘
                    bid_levels = levels[0]
                    # levels[1]是卖盘
                    ask_levels = levels[1]

                    # 解析买盘
                    for level in bid_levels:
                        if isinstance(level, dict):
                            price = float(level.get("px", 0))
                            size = float(level.get("sz", 0))
                            if price > 0 and size > 0:
                                bids.append([price, size])

                    # 解析卖盘
                    for level in ask_levels:
                        if isinstance(level, dict):
                            price = float(level.get("px", 0))
                            size = float(level.get("sz", 0))
                            if price > 0 and size > 0:
                                asks.append([price, size])

            # 排序并限制深度
            # 买盘按价格降序（最高的在前）
            bids.sort(key=lambda x: x[0], reverse=True)
            bids = bids[:depth]

            # 卖盘按价格升序（最低的在前）
            asks.sort(key=lambda x: x[0])
            asks = asks[:depth]

            return {
                "bids": bids,
                "asks": asks,
                "timestamp": timestamp
            }

        except Exception as e:
            logger.error(f"解析订单簿数据失败: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return {
                "bids": [],
                "asks": [],
                "timestamp": int(time.time() * 1000)
            }
