"""交易器类 - 管理单个交易实例的交易逻辑。"""

from datetime import datetime
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, field
from uuid import uuid4
import asyncio

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.decision_engine import DecisionEngine, create_decision_engine
from app.core.execution_engine import (
    create_executor,
    ExecutionMode,
    BaseExecutor,
    TradeResult
)
from app.core.position_monitor import PositionMonitor, PositionSnapshot
from app.core.order_manager import OrderManager
from app.core.performance import PerformanceAnalyzer, Trade as PerfTrade
from app.utils.logger import logger


@dataclass
class TraderConfig:
    """交易器配置。"""
    trader_id: str
    name: str
    account_equity: float = 50.0
    btc_eth_leverage: int = None  # 从settings读取，None表示使用默认值
    altcoin_leverage: int = None  # 从settings读取，None表示使用默认值
    max_positions: int = None  # 从settings读取，None表示使用默认值
    min_risk_reward_ratio: float = None  # 从settings读取，None表示使用默认值
    cycle_interval_seconds: int = 180  # 3分钟
    ai_provider: Optional[str] = None  # 默认从settings读取
    ai_api_key: Optional[str] = None
    custom_strategy: Optional[str] = None

    # 交易执行配置
    execution_mode: str = "paper"  # "paper" or "live"
    exchange_name: str = "binance"  # "binance", "okx", etc.
    exchange_config: Optional[Dict[str, Any]] = None  # 交易所API配置

    # 市场监控配置
    watch_symbols: List[str] = None  # 监控的币种列表，如 ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
    candidate_coins: List[Dict[str, Any]] = None  # 候选币种列表，如 [{"symbol": "BTCUSDT", "sources": ["ai500"]}]

    def __post_init__(self):
        """初始化后处理，设置默认值。"""
        # 从settings读取默认值
        if self.btc_eth_leverage is None:
            self.btc_eth_leverage = settings.MAX_LEVERAGE_BTC_ETH
        if self.altcoin_leverage is None:
            self.altcoin_leverage = settings.MAX_LEVERAGE_ALTCOIN
        if self.max_positions is None:
            self.max_positions = settings.MAX_POSITIONS
        if self.min_risk_reward_ratio is None:
            self.min_risk_reward_ratio = settings.MIN_RISK_REWARD_RATIO
        # 如果未指定ai_provider，使用默认配置（现在从数据库读取）
        if self.ai_provider is None:
            self.ai_provider = "deepseek"  # 默认使用 deepseek

        if self.watch_symbols is None:
            # 默认监控主流币种
            self.watch_symbols = ["BTCUSDC", "ETHUSDC", "SOLUSDC", "BNBUSDC", "AVAXUSDC"]

        if self.candidate_coins is None:
            # 默认候选币种
            self.candidate_coins = [
                {"symbol": "BTCUSDC", "sources": ["ai500"]},
                {"symbol": "ETHUSDC", "sources": ["ai500"]},
                {"symbol": "SOLUSDC", "sources": ["ai500"]},
            ]


@dataclass
class TraderStatus:
    """交易器状态。"""
    is_running: bool = False
    start_time: Optional[datetime] = None
    cycle_count: int = 0
    last_cycle_time: Optional[datetime] = None
    last_decision_time: Optional[datetime] = None
    total_decisions: int = 0
    total_errors: int = 0
    last_error: Optional[str] = None


class Trader:
    """交易器类 - 负责单个交易实例的交易逻辑。"""

    def __init__(self, config: TraderConfig, db: Optional["AsyncSession"] = None, user_id: Optional[str] = None):
        """初始化交易器。

        Args:
            config: 交易器配置
            db: 数据库会话（用于获取AI API配置）
            user_id: 用户ID（用于数据库记录和API配置）
        """
        self.config = config
        self.db = db  # 保存数据库会话
        self.user_id = user_id or "default_user"  # 默认用户ID
        self.status = TraderStatus()

        # 创建决策引擎
        self.decision_engine: Optional[DecisionEngine] = None

        # 创建交易执行器
        self.executor: Optional[BaseExecutor] = None

        # 新增：持仓监控和性能分析组件
        self.position_monitor = PositionMonitor(trader_id=config.trader_id)
        self.order_manager: Optional[OrderManager] = None  # 在initialize中创建
        self.performance_analyzer = PerformanceAnalyzer()

        # 用于跟踪活跃交易的字典（symbol_side -> trade_id）
        self.active_trades: Dict[str, str] = {}

        logger.info(f"交易器初始化: {config.trader_id} - {config.name} (mode={config.execution_mode})")

    async def initialize(self):
        """初始化交易器（创建决策引擎和执行器）。"""
        try:
            # 1. 创建决策引擎（传入db和user_id用于获取API配置）
            self.decision_engine = create_decision_engine(
                db=self.db,
                user_id=self.user_id,
                ai_provider=self.config.ai_provider
            )

            # 1.1 初始化AI服务（从数据库加载API密钥）
            await self.decision_engine.initialize_ai_service()

            # 2. 创建交易执行器
            mode = ExecutionMode.PAPER if self.config.execution_mode == "paper" else ExecutionMode.LIVE

            exchange = None
            if mode == ExecutionMode.LIVE:
                # 真实交易：使用连接池获取交易所实例
                from app.exchanges.connection_pool import get_connection_pool

                pool = get_connection_pool()
                exchange = await pool.get_or_create(
                    self.config.trader_id,
                    self.config.exchange_name,
                    self.config.exchange_config or {}
                )

                self.executor = create_executor(
                    mode,
                    exchange=exchange,
                    initial_balance=self.config.account_equity
                )

            else:
                # 模拟交易
                self.executor = create_executor(
                    mode,
                    initial_balance=self.config.account_equity
                )

            # 3. 创建订单管理器（需要交易所实例）
            if exchange:
                self.order_manager = OrderManager(
                    trader_id=self.config.trader_id,
                    user_id=self.user_id,
                    exchange=exchange
                )
                logger.info(f"订单管理器已创建: {self.config.trader_id}")

            # 4. 从数据库加载历史交易（如果有的话）
            await self._load_historical_trades_from_db()

            logger.info(f"交易器初始化完成: {self.config.trader_id}")

        except Exception as e:
            logger.error(f"交易器初始化失败: {self.config.trader_id}, {e}")
            raise

    async def run_cycle(self) -> Dict[str, Any]:
        """执行一个交易周期。

        Returns:
            周期执行结果
        """
        cycle_start = datetime.now()
        result = {
            "trader_id": self.config.trader_id,
            "cycle_number": self.status.cycle_count + 1,
            "start_time": cycle_start,
            "success": False,
            "decisions_made": 0,
            "error": None
        }

        try:
            logger.info(f"交易周期开始: {self.config.trader_id} #{self.status.cycle_count + 1}")

            # 1. 收集交易上下文
            context = await self._collect_context()

            # 2. 【新增】检查持仓是否已满，如果已满则跳过AI决策以节省API费用
            current_position_count = context["account"]["position_count"]
            max_positions = self.config.max_positions

            if current_position_count >= max_positions:
                logger.info(
                    f"持仓已满 ({current_position_count}/{max_positions})，"
                    f"跳过AI决策以节省API费用"
                )

                # 递增周期计数
                self.status.cycle_count += 1
                self.status.last_cycle_time = datetime.now()

                # 返回完整的result字典（skipped状态）
                result.update({
                    "success": True,
                    "decisions": [],
                    "raw_response": f"持仓已满({current_position_count}/{max_positions})，跳过AI决策",
                    "executed_count": 0,
                    "decisions_made": 0,
                    "end_time": datetime.now(),
                    "duration_seconds": (datetime.now() - cycle_start).total_seconds(),
                    "skipped": True,
                    "skip_reason": "position_limit"
                })
                return result

            logger.info(f"当前持仓: {current_position_count}/{max_positions}，继续AI决策")

            # 3. 获取性能指标（传递给AI）
            performance_metrics = await self.get_performance_metrics()

            # 更新context中的performance数据
            context["performance"] = performance_metrics

            # 4. 使用实时账户净值（从context获取，而不是静态初始值）
            real_account_equity = context["account"]["total_equity"]
            logger.info(f"实时账户净值: ${real_account_equity:.2f} (初始: ${self.config.account_equity:.2f})")

            # 5. 调用决策引擎生成决策（使用实时净值）- 添加超时保护
            try:
                logger.info(f"开始AI决策调用（超时设置: {settings.AI_TIMEOUT_SECONDS}秒）")
                decision_start = datetime.now()

                decision_result = await asyncio.wait_for(
                    self.decision_engine.make_decision(
                        context=context,
                        account_equity=real_account_equity,  # 使用实时净值
                        btc_eth_leverage=self.config.btc_eth_leverage,
                        altcoin_leverage=self.config.altcoin_leverage,
                        max_positions=self.config.max_positions,
                        min_risk_reward_ratio=self.config.min_risk_reward_ratio,
                        custom_prompt=self.config.custom_strategy,
                        validate=True,
                        performance_metrics=performance_metrics  # 传递性能指标
                    ),
                    timeout=settings.AI_TIMEOUT_SECONDS  # 超时设置
                )

                decision_duration = (datetime.now() - decision_start).total_seconds()
                logger.info(f"AI决策完成，耗时: {decision_duration:.2f}秒")

            except asyncio.TimeoutError:
                error_msg = f"AI决策超时（超过{settings.AI_TIMEOUT_SECONDS}秒），跳过此周期"
                logger.error(f"交易周期失败: {self.config.trader_id}, {error_msg}")
                raise TimeoutError(error_msg)

            # 4. 执行交易决策
            executed_count = await self._execute_decisions(decision_result.decisions)

            # 4.5. 执行交易后，触发历史持仓同步（仅Hyperliquid）
            # 这样可以确保每次AI决策执行后，都会同步最新的历史交易记录
            await self._sync_history_after_decision()

            # 5. 更新状态
            self.status.cycle_count += 1
            self.status.last_cycle_time = datetime.now()
            self.status.last_decision_time = datetime.now()
            self.status.total_decisions += len(decision_result.decisions)

            # 序列化决策对象
            from dataclasses import asdict
            decisions_list = [asdict(d) for d in decision_result.decisions]

            # 构建结果
            result.update({
                "success": True,
                "decisions": decisions_list,  # 添加决策详情
                "raw_response": decision_result.raw_response,  # 添加原始响应
                "executed_count": executed_count,
                "decisions_made": executed_count,
                "end_time": datetime.now(),
                "duration_seconds": (datetime.now() - cycle_start).total_seconds(),
                "token_usage": decision_result.token_usage
            })

            logger.info(
                f"交易周期完成: {self.config.trader_id} #{self.status.cycle_count}, "
                f"决策数: {executed_count}, "
                f"耗时: {result['duration_seconds']:.2f}秒"
            )

            # 记录AI原始响应（用于调试）
            if decision_result.raw_response:
                logger.info(f"AI原始响应: {decision_result.raw_response[:500]}...")  # 只显示前500字符

        except Exception as e:
            self.status.total_errors += 1
            self.status.last_error = str(e)

            result.update({
                "error": str(e),
                "end_time": datetime.now(),
                "duration_seconds": (datetime.now() - cycle_start).total_seconds()
            })

            logger.error(f"交易周期失败: {self.config.trader_id}, {e}")

        return result

    async def _collect_context(self) -> Dict[str, Any]:
        """收集交易上下文。

        Returns:
            交易上下文数据
        """
        # 根据exchange_name选择数据源
        exchange_name = self.config.exchange_name.lower()

        if exchange_name == "hyperliquid":
            # 使用Hyperliquid数据源
            return await self._collect_context_hyperliquid()
        else:
            # 使用默认的币安数据源
            return await self._collect_context_binance()

    async def _collect_context_hyperliquid(self) -> Dict[str, Any]:
        """收集交易上下文（使用Hyperliquid数据源）。

        Returns:
            交易上下文数据
        """
        # 方案A：复用交易器已建立的SDK连接，避免重复连接
        from app.core.hyperliquid_market_data import fetch_market_data_via_exchange

        # 获取账户信息（从模拟执行器）
        account_status = await self.executor.get_account_status()
        account_info = {
            "total_equity": account_status["total_balance"],
            "available_balance": account_status["available_balance"],
            "total_pnl_pct": account_status.get("total_pnl_pct", 0),
            "margin_used_pct": account_status.get("margin_used_pct", 0),
            "position_count": len(account_status.get("positions", []))
        }

        # 获取真实持仓（从模拟执行器）
        all_positions = account_status.get("positions", [])
        positions = []
        for pos in all_positions:
            # 计算持仓时长
            holding_duration_minutes = 0
            if pos.get("open_time"):
                import time
                current_time_ms = int(time.time() * 1000)
                holding_duration_ms = current_time_ms - pos["open_time"]
                holding_duration_minutes = holding_duration_ms // 60000

            positions.append({
                "symbol": pos["symbol"],
                "side": pos["side"],
                "entry_price": pos["entry_price"],
                "mark_price": pos["current_price"],
                "unrealized_pnl_pct": pos.get("unrealized_pnl_pct", 0),
                "leverage": pos.get("leverage", 1),
                "margin_used": pos.get("margin_used", 0),
                "liquidation_price": pos.get("liquidation_price", 0),
                "take_profit_price": pos.get("take_profit_price"),
                "stop_loss_price": pos.get("stop_loss_price"),
                "open_time": pos.get("open_time", 0),
                "holding_duration_minutes": holding_duration_minutes,
                "update_time": pos.get("open_time", 0)
            })

        logger.info(f"当前持仓数量: {len(positions)}")

        # 获取市场数据 - 复用执行器的SDK连接（避免重复连接）
        try:
            import asyncio
            # 复用交易器已建立的SDK连接
            exchange_sdk = self.executor.exchange

            # 获取市场数据
            market_data = await asyncio.wait_for(
                fetch_market_data_via_exchange(
                    exchange_sdk,
                    self.config.watch_symbols
                ),
                timeout=60.0  # 60秒总超时
            )
            logger.info(f"从Hyperliquid获取市场数据完成，币种数: {len(market_data)}")
        except asyncio.TimeoutError:
            logger.error("⏰ 获取市场数据超时（60秒），使用空数据继续")
            market_data = {}
        except Exception as e:
            logger.error(f"❌ 获取市场数据失败: {e}，使用空数据继续")
            market_data = {}

        # 候选币种
        candidate_coins = self.config.candidate_coins

        # 性能指标
        total_pnl = sum(pos.get("unrealized_pnl", 0) for pos in all_positions)
        total_balance = account_status["total_balance"]
        initial_balance = self.config.account_equity

        return_pct = ((total_balance - initial_balance) / initial_balance * 100) if initial_balance > 0 else 0

        performance = {
            "sharpe_ratio": 0.0,
            "total_return_pct": return_pct,
            "total_pnl": total_pnl
        }

        # 【新增】获取最近交易记录（用于AI参考）
        recent_trades = []
        try:
            from app.services.crud import get_recent_trades_for_prompt
            from app.database import get_db

            db_gen = get_db()
            db = await db_gen.__anext__()
            try:
                recent_trades = await get_recent_trades_for_prompt(
                    db=db,
                    user_id=self.user_id,
                    trader_id=self.config.trader_id,
                    limit=5
                )
                logger.info(f"获取到最近{len(recent_trades)}条交易记录")
            finally:
                await db.close()
        except Exception as e:
            logger.warning(f"获取历史交易记录失败: {e}，继续执行（历史交易为空）")
            recent_trades = []

        context = {
            "current_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "call_count": self.status.cycle_count,
            "runtime_minutes": (datetime.now() - self.status.start_time).total_seconds() / 60 if self.status.start_time else 0,
            "account": account_info,
            "positions": positions,
            "market_data": market_data,
            "candidate_coins": candidate_coins,
            "performance": performance,
            "recent_trades": recent_trades,  # 【新增】历史交易记录
            "exchange": "hyperliquid"  # 标记数据源
        }

        logger.info(f"交易上下文收集完成（Hyperliquid数据源）")
        return context

    async def _collect_context_binance(self) -> Dict[str, Any]:
        """收集交易上下文（使用币安数据源）。

        Returns:
            交易上下文数据
        """
        from app.core.market_data import MarketDataService

        # 使用 async with 确保 connection 被正确关闭
        async with MarketDataService() as market_service:
            # 获取账户信息（从模拟执行器）
            account_status = await self.executor.get_account_status()
            account_info = {
                "total_equity": account_status["total_balance"],
                "available_balance": account_status["available_balance"],
                "total_pnl_pct": account_status.get("total_pnl_pct", 0),
                "margin_used_pct": account_status.get("margin_used_pct", 0),
                "position_count": len(account_status.get("positions", []))
            }

            # 获取真实持仓（从模拟执行器）
            all_positions = account_status.get("positions", [])
            positions = []
            for pos in all_positions:
                # 计算持仓时长（如果有开仓时间）
                holding_duration_minutes = 0
                if pos.get("open_time"):
                    import time
                    current_time_ms = int(time.time() * 1000)
                    holding_duration_ms = current_time_ms - pos["open_time"]
                    holding_duration_minutes = holding_duration_ms // 60000

                positions.append({
                    "symbol": pos["symbol"],
                    "side": pos["side"],
                    "entry_price": pos["entry_price"],
                    "mark_price": pos["current_price"],
                    "unrealized_pnl_pct": pos.get("unrealized_pnl_pct", 0),
                    "leverage": pos.get("leverage", 1),
                    "margin_used": pos.get("margin_used", 0),
                    "liquidation_price": pos.get("liquidation_price", 0),
                    "take_profit_price": pos.get("take_profit_price"),
                    "stop_loss_price": pos.get("stop_loss_price"),
                    "open_time": pos.get("open_time", 0),
                    "holding_duration_minutes": holding_duration_minutes,
                    "update_time": pos.get("open_time", 0)  # 使用开仓时间作为更新时间
                })

            logger.info(f"当前持仓数量: {len(positions)}")

            # 获取市场数据 - 使用配置的监控币种列表
            market_data = {}
            symbols_to_fetch = self.config.watch_symbols

            logger.info(f"开始获取市场数据（币安），监控币种: {symbols_to_fetch}")

            for symbol in symbols_to_fetch:
                try:
                    data = await market_service.get_market_data(symbol)
                    if data:
                        # 币安数据不包含K线序列，仅包含基础统计数据
                        market_data[symbol] = {
                            "current_price": data.price,
                            "price_change_24h": data.change_24h,
                            "volume_24h": data.volume_24h,
                            "high_24h": data.high_24h,
                            "low_24h": data.low_24h,
                            "open_interest": {"latest": data.open_interest or 0, "average": data.open_interest or 0},
                            "funding_rate": data.funding_rate or 0.0,
                            "mark_price": data.mark_price,
                            "index_price": data.index_price,
                            "klines_1h": [],  # 币安数据源暂不提供K线序列
                            "klines_15m": [],
                            "orderbook": {},
                            "exchange": "binance"
                        }
                        logger.info(f"获取 {symbol} 市场数据成功: 价格={data.price}, 涨跌幅={data.change_24h:.2f}%")
                except Exception as e:
                    logger.warning(f"获取市场数据失败: {symbol}, {e}")

            # 候选币种 - 使用配置的候选币种列表
            candidate_coins = self.config.candidate_coins

            # 性能指标（基于真实交易数据）
            total_pnl = sum(pos.get("unrealized_pnl", 0) for pos in all_positions)
            total_balance = account_status["total_balance"]
            initial_balance = self.config.account_equity

            # 计算简单的收益率作为性能指标
            return_pct = ((total_balance - initial_balance) / initial_balance * 100) if initial_balance > 0 else 0

            performance = {
                "sharpe_ratio": 0.0,  # TODO: 实现真实夏普比率计算
                "total_return_pct": return_pct,
                "total_pnl": total_pnl
            }

            # 【新增】获取最近交易记录（用于AI参考）
            recent_trades = []
            try:
                from app.services.crud import get_recent_trades_for_prompt
                from app.database import get_db

                db_gen = get_db()
                db = await db_gen.__anext__()
                try:
                    recent_trades = await get_recent_trades_for_prompt(
                        db=db,
                        user_id=self.user_id,
                        trader_id=self.config.trader_id,
                        limit=5
                    )
                    logger.info(f"获取到最近{len(recent_trades)}条交易记录")
                finally:
                    await db.close()
            except Exception as e:
                logger.warning(f"获取历史交易记录失败: {e}，继续执行（历史交易为空）")
                recent_trades = []

            context = {
                "current_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "call_count": self.status.cycle_count,
                "runtime_minutes": self.status.get_runtime_minutes(),
                "account": account_info,
                "positions": positions,
                "market_data": market_data,
                "candidate_coins": candidate_coins,
                "performance": performance,
                "recent_trades": recent_trades,  # 【新增】历史交易记录
                "exchange": "binance"  # 标记数据源
            }

            logger.info(f"交易上下文收集完成（币安数据源）")
            return context

    async def _execute_decisions(
        self,
        decisions,
        db: Optional[AsyncSession] = None
    ) -> int:
        """执行交易决策。

        Args:
            decisions: 决策列表
            db: 数据库会话（可选）

        Returns:
            执行的决策数量
        """
        if not self.executor:
            logger.error("交易执行器未初始化")
            return 0

        logger.info(f"开始执行决策，共 {len(decisions)} 个决策")

        # 数据库会话管理 - 手动管理会话生命周期
        from app.database import get_db

        # 如果没有传入db，手动创建并管理会话
        if not db:
            db_gen = get_db()
            db = await db_gen.__anext__()
            try:
                return await self._execute_decisions_with_db(decisions, db)
            finally:
                await db.close()
        else:
            return await self._execute_decisions_with_db(decisions, db)

    async def _execute_decisions_with_db(
        self,
        decisions,
        db: AsyncSession
    ) -> int:
        """实际执行决策的方法（已有数据库会话）。

        Args:
            decisions: 决策列表
            db: 数据库会话

        Returns:
            执行的决策数量
        """
        executed_count = 0

        try:
            for idx, decision in enumerate(decisions):
                logger.info(f"决策 #{idx+1}: symbol={decision.symbol}, action={decision.action}, position_size={decision.position_size_usd}")
                try:
                    logger.info(
                        f"执行决策: {decision.symbol} - {decision.action}, "
                        f"杠杆: {decision.leverage}x, "
                        f"仓位: ${decision.position_size_usd}"
                    )

                    # 跳过wait和hold操作（不需要执行）
                    if decision.action in ["wait", "hold"]:
                        logger.info(f"跳过{decision.action}操作: {decision.symbol}")
                        continue

                    # 平仓操作：检查持仓时长（必须>1小时）
                    if decision.action in ["close_long", "close_short"]:
                        # 获取当前持仓列表
                        account_status = await self.executor.get_account_status()
                        current_positions = account_status.get("positions", [])

                        # 查找对应持仓
                        target_position = None
                        for pos in current_positions:
                            if pos["symbol"] == decision.symbol:
                                # 检查方向是否匹配
                                if decision.action == "close_long" and pos["side"] == "long":
                                    target_position = pos
                                    break
                                elif decision.action == "close_short" and pos["side"] == "short":
                                    target_position = pos
                                    break

                        # 如果找到持仓，检查时长
                        if target_position:
                            from app.core.decision_engine import DecisionEngine
                            can_close, reason = DecisionEngine._can_close_position(target_position)

                            if not can_close:
                                logger.warning(
                                    f"[{self.config.trader_id}] {decision.symbol} 平仓被拒绝: {reason}"
                                )
                                continue  # 跳过此决策

                    # 平仓操作不需要position_size_usd参数（会自动使用当前持仓数量）
                    is_close_action = decision.action in ["close_long", "close_short"]

                    # 检查仓位大小（仅对开仓操作）
                    if not is_close_action:
                        if decision.position_size_usd is None or decision.position_size_usd <= 0:
                            logger.warning(
                                f"仓位大小无效，跳过执行: {decision.symbol}, "
                                f"position_size_usd={decision.position_size_usd}"
                            )
                            continue

                    # 计算交易数量或获取交易所连接
                    # 从交易所获取当前价格
                    from app.exchanges import get_connection_pool
                    pool = get_connection_pool()
                    exchange = await pool.get_or_create(
                        self.config.trader_id,
                        self.config.exchange_name,
                        self.config.exchange_config
                    )

                    # 仅对开仓操作计算数量
                    if not is_close_action:
                        # 获取当前价格
                        try:
                            current_price = await exchange.get_market_price(decision.symbol)
                        except Exception as e:
                            # 如果无法获取价格，使用保守估算
                            logger.warning(f"无法获取{decision.symbol}价格: {e}，使用保守估算")
                            if "BTC" in decision.symbol:
                                current_price = 90000.0
                            elif "ETH" in decision.symbol:
                                current_price = 3000.0
                            else:
                                current_price = 100.0

                        quantity = decision.position_size_usd / current_price
                        logger.info(f"计算数量: {decision.symbol}, 价格=${current_price:.2f}, 数量={quantity:.6f}")
                    else:
                        # 平仓操作，quantity设为0（表示全部平仓）
                        quantity = 0
                        logger.info(f"平仓操作: {decision.symbol}, 将自动平仓全部持仓")

                    # 执行交易
                    result: TradeResult = None

                    # ==================== 防重复开仓检查 ====================
                    if decision.action in ["open_long", "open_short"]:
                        # 1. 获取当前持仓列表
                        account_status = await self.executor.get_account_status()
                        current_positions = account_status.get("positions", [])

                        # 2. 检查是否已有该币种的持仓
                        has_duplicate = False
                        duplicate_info = None

                        for pos in current_positions:
                            if pos["symbol"] == decision.symbol:
                                has_duplicate = True
                                duplicate_info = pos
                                break

                        # 3. 如果发现重复，跳过执行并记录
                        if has_duplicate:
                            current_side = duplicate_info["side"]
                            holding_minutes = duplicate_info.get("holding_duration_minutes", 0)

                            logger.warning(
                                f"[{self.config.trader_id}] ⛔ 防重复开仓规则触发:\n"
                                f"  └─ 交易对: {decision.symbol}\n"
                                f"  └─ 尝试操作: {decision.action}\n"
                                f"  └─ 当前持仓: {current_side} (入场价={duplicate_info['entry_price']:.2f})\n"
                                f"  └─ 仓位大小: {duplicate_info.get('quantity', 0):.4f} @ {duplicate_info.get('leverage', 1)}x\n"
                                f"  └─ 持仓时长: {holding_minutes}分钟\n"
                                f"  └─ 系统动作: 强制跳过（仅允许平仓或观望）"
                            )

                            # 4. 创建跳过结果（不执行交易）
                            result = TradeResult(
                                success=False,
                                symbol=decision.symbol,
                                action=decision.action,
                                order_id=None,
                                price=None,
                                quantity=0,
                                leverage=0,
                                error=f"重复开仓被拒绝: 当前已有{current_side}持仓，仅允许平仓操作",
                                execution_time=datetime.now()
                            )

                            # 5. 跳过后续执行逻辑，直接进入结果处理
                            # 注意：这里不使用 continue，而是让代码继续到下面的结果处理逻辑
                    # ==================== 检查结束 ====================

                    # 只有当 result 为 None 时才执行实际交易
                    if result is None:
                        if decision.action == "open_long":
                            result = await self.executor.open_long(
                                symbol=decision.symbol,
                                quantity=quantity,
                                leverage=decision.leverage,
                                stop_loss=decision.stop_loss_price,  # AI提供的止损价格
                                take_profit=decision.take_profit_price,  # AI提供的止盈价格
                                db=db,
                                trader_id=self.config.trader_id,
                                user_id=self.user_id
                            )

                        elif decision.action == "open_short":
                            result = await self.executor.open_short(
                                symbol=decision.symbol,
                                quantity=quantity,
                                leverage=decision.leverage,
                                stop_loss=decision.stop_loss_price,  # AI提供的止损价格
                                take_profit=decision.take_profit_price,  # AI提供的止盈价格
                                db=db,
                                trader_id=self.config.trader_id,
                                user_id=self.user_id
                            )

                        elif decision.action == "close_long":
                            # 平多仓：传入0表示自动查找持仓数量
                            result = await self.executor.close_long(
                                symbol=decision.symbol,
                                quantity=0,  # 0 = 平仓全部
                                db=db,
                                trader_id=self.config.trader_id,
                                user_id=self.user_id
                            )

                        elif decision.action == "close_short":
                            # 平空仓：传入0表示自动查找持仓数量
                            result = await self.executor.close_short(
                                symbol=decision.symbol,
                                quantity=0,  # 0 = 平仓全部
                                db=db,
                                trader_id=self.config.trader_id,
                                user_id=self.user_id
                            )

                    # 记录执行结果
                    if result and result.success:
                        executed_count += 1
                        price_str = f"${result.price:.2f}" if result.price is not None else "N/A"
                        order_id_str = str(result.order_id) if result.order_id is not None else "N/A"
                        logger.info(
                            f"执行成功: {decision.symbol} - {decision.action}, "
                            f"价格: {price_str}, 订单ID: {order_id_str}"
                        )

                        # 如果开仓成功，添加到PerformanceAnalyzer
                        if decision.action in ["open_long", "open_short"]:
                            side = "long" if decision.action == "open_long" else "short"

                            # 添加到PerformanceAnalyzer（开仓时的初始记录）
                            perf_trade = PerfTrade(
                                symbol=decision.symbol,
                                side=side,
                                entry_price=result.price,
                                exit_price=None,  # 开仓时没有exit_price
                                entry_time=datetime.utcnow(),
                                exit_time=None,
                                quantity=quantity,
                                pnl=0.0,
                                pnl_pct=0.0,
                                leverage=decision.leverage
                            )
                            self.performance_analyzer.add_trade(perf_trade)

                            # ==================== 新增：记录到active_trades字典 ====================
                            # 从数据库查询刚创建的trade_id
                            try:
                                from sqlalchemy import select
                                from app.models.database import Trade

                                trade_result = await db.execute(
                                    select(Trade).where(
                                        Trade.trader_id == self.config.trader_id,
                                        Trade.symbol == decision.symbol,
                                        Trade.side == side,
                                        Trade.entry_price == result.price,
                                        Trade.exit_price.is_(None)
                                    ).order_by(Trade.entry_time.desc()).limit(1)
                                )
                                trade = trade_result.scalars().first()

                                if trade:
                                    key = f"{decision.symbol}_{side}"
                                    self.active_trades[key] = trade.id
                                    logger.info(f"活跃交易已记录: {key} -> {trade.id}")
                            except Exception as e:
                                logger.error(f"记录活跃交易失败: {e}")
                            # ==================== 新增结束 ====================

                            logger.info(
                                f"开仓交易已添加到PerformanceAnalyzer: "
                                f"{decision.symbol} {side} @ {result.price}"
                            )

                        # ==================== 新增：平仓成功后更新PerformanceAnalyzer ====================
                        elif decision.action in ["close_long", "close_short"]:
                            side = "long" if decision.action == "close_long" else "short"

                            # ==================== 新增：从active_trades中移除 ====================
                            key = f"{decision.symbol}_{side}"
                            if key in self.active_trades:
                                del self.active_trades[key]
                                logger.info(f"活跃交易已移除: {key}")
                            # ==================== 新增结束 ====================

                            # 查找PerformanceAnalyzer中对应的交易记录
                            for perf_trade in self.performance_analyzer.trades:
                                if (perf_trade.symbol == decision.symbol and
                                    perf_trade.side == side and
                                    perf_trade.exit_price is None):  # 未平仓

                                    # 检查必要字段是否完整
                                    if (perf_trade.entry_price is not None and
                                        result.price is not None and
                                        perf_trade.leverage is not None and
                                        perf_trade.quantity is not None):

                                        # 更新平仓信息
                                        perf_trade.exit_price = result.price
                                        perf_trade.exit_time = datetime.utcnow()

                                        # 计算盈亏
                                        if perf_trade.side == "long":
                                            price_change_pct = ((result.price - perf_trade.entry_price) / perf_trade.entry_price) * 100
                                        else:  # short
                                            price_change_pct = ((perf_trade.entry_price - result.price) / perf_trade.entry_price) * 100

                                        perf_trade.pnl_pct = price_change_pct * perf_trade.leverage
                                        perf_trade.pnl = (perf_trade.pnl_pct / 100) * (perf_trade.quantity * perf_trade.entry_price)

                                        logger.info(
                                            f"PerformanceAnalyzer交易记录已更新: "
                                            f"{decision.symbol} {side} "
                                            f"entry=${perf_trade.entry_price:.2f} exit=${result.price:.2f} "
                                            f"PnL=${perf_trade.pnl:.2f} ({perf_trade.pnl_pct:+.2f}%)"
                                        )
                                    else:
                                        logger.warning(
                                            f"PerformanceAnalyzer 交易记录数据不完整，跳过更新: "
                                            f"{decision.symbol} {side} "
                                            f"entry_price={perf_trade.entry_price}, "
                                            f"leverage={perf_trade.leverage}, "
                                            f"quantity={perf_trade.quantity}"
                                        )
                                    break
                        # ==================== 新增结束 ====================
                    else:
                        logger.warning(
                            f"执行失败: {decision.symbol} - {decision.action}, "
                            f"错误: {result.error if result else 'Unknown'}"
                        )

                except Exception as e:
                    logger.error(f"执行决策异常: {decision.symbol} - {decision.action}, {e}")
                    self.status.total_errors += 1
                    self.status.last_error = str(e)

        except Exception as e:
            logger.error(f"执行决策失败: {e}")
            self.status.total_errors += 1
            self.status.last_error = str(e)

        # 不再需要finally块关闭连接，由调用者的上下文管理器负责
        return executed_count

    async def _sync_history_after_decision(self):
        """在AI决策执行后触发历史持仓同步（仅Hyperliquid）。

        这个方法会在每次AI决策执行完成后自动调用，
        确保历史交易记录保持最新状态。
        """
        # 只对Hyperliquid交易所执行同步
        if self.config.exchange_name.lower() != "hyperliquid":
            return

        # 检查是否有私钥配置
        if not self.config.exchange_config:
            logger.warning(f"Trader {self.config.trader_id} 缺少exchange_config，跳过历史同步")
            return

        private_key = self.config.exchange_config.get("private_key")
        if not private_key:
            logger.warning(f"Trader {self.config.trader_id} 缺少private_key，跳过历史同步")
            return

        testnet = self.config.exchange_config.get("testnet", False)

        try:
            from app.tasks.trade_sync_task import sync_hyperliquid_trades_task

            logger.info(f"开始历史持仓同步: trader_id={self.config.trader_id}")

            # 执行同步（使用配置的时间范围）
            result = await sync_hyperliquid_trades_task(
                user_id=self.user_id,
                trader_id=self.config.trader_id,
                private_key=private_key,
                testnet=testnet
            )

            logger.info(
                f"历史持仓同步完成: trader_id={self.config.trader_id}, "
                f"新增={result['new']}, 更新={result['updated']}, "
                f"跳过={result['skipped']}, 总计={result['total']}"
            )

        except Exception as e:
            # 同步失败不应该影响主交易流程，只记录错误
            logger.error(f"历史持仓同步失败: trader_id={self.config.trader_id}, {e}")

    async def start(self):
        """启动交易器。"""
        if self.status.is_running:
            logger.warning(f"交易器已在运行: {self.config.trader_id}")
            return

        # 初始化
        if not self.decision_engine:
            await self.initialize()

        self.status.is_running = True
        self.status.start_time = datetime.now()

        logger.info(f"交易器启动: {self.config.trader_id}")

    async def stop(self):
        """停止交易器。"""
        if not self.status.is_running:
            logger.warning(f"交易器未在运行: {self.config.trader_id}")
            return

        self.status.is_running = False

        logger.info(f"交易器停止: {self.config.trader_id}")

    def get_status(self) -> Dict[str, Any]:
        """获取交易器状态。

        Returns:
            状态信息
        """
        uptime_seconds = None
        if self.status.start_time:
            uptime_seconds = (datetime.now() - self.status.start_time).total_seconds()

        return {
            "trader_id": self.config.trader_id,
            "name": self.config.name,
            "is_running": self.status.is_running,
            "start_time": self.status.start_time,
            "uptime_seconds": uptime_seconds,
            "cycle_count": self.status.cycle_count,
            "last_cycle_time": self.status.last_cycle_time,
            "last_decision_time": self.status.last_decision_time,
            "total_decisions": self.status.total_decisions,
            "total_errors": self.status.total_errors,
            "last_error": self.status.last_error,
            "config": {
                "account_equity": self.config.account_equity,
                "btc_eth_leverage": self.config.btc_eth_leverage,
                "altcoin_leverage": self.config.altcoin_leverage,
                "max_positions": self.config.max_positions,
                "cycle_interval_seconds": self.config.cycle_interval_seconds,
                "ai_provider": self.config.ai_provider
            }
        }

    async def cleanup(self):
        """清理资源。"""
        if self.decision_engine:
            await self.decision_engine.close()

        logger.info(f"交易器清理完成: {self.config.trader_id}")

    # ============================================================================
    # 持仓监控和被动成交检测
    # ============================================================================

    async def _monitor_positions_and_orders(self, db: AsyncSession):
        """监控持仓和订单状态（定时任务调用）。

        Args:
            db: 数据库会话
        """
        try:
            from sqlalchemy import select
            from app.models.database import Trade

            # ==================== 增强日志记录 ====================
            monitor_time = datetime.utcnow()

            # 初始化监控计数器（如果不存在）
            if not hasattr(self, '_monitor_count'):
                self._monitor_count = 0
            self._monitor_count += 1

            # 1. 获取当前持仓
            # ✅ 监控场景：使用缓存减少API调用
            positions = await self.executor.get_positions(use_cache=True)
            logger.debug(
                f"[{self.config.trader_id}] 持仓监控检查: "
                f"当前持仓数={len(positions)}, "
                f"时间={monitor_time.strftime('%Y-%m-%d %H:%M:%S')}"
            )

            # 2. 检测持仓变化
            changes = await self.position_monitor.check_position_changes(positions)

            # 记录变化统计
            total_changes = (
                len(changes.get("new_positions", [])) +
                len(changes.get("closed_positions", [])) +
                len(changes.get("modified_positions", []))
            )

            if total_changes > 0:
                logger.info(
                    f"[{self.config.trader_id}] 检测到持仓变化: "
                    f"新增={len(changes.get('new_positions', []))}, "
                    f"平仓={len(changes.get('closed_positions', []))}, "
                    f"修改={len(changes.get('modified_positions', []))}"
                )

            # 3. 处理被动平仓（详细日志）
            for closed in changes.get("closed_positions", []):
                logger.warning(
                    f"[{self.config.trader_id}] 🔔 检测到被动平仓事件: "
                    f"symbol={closed.symbol}, side={closed.side}, "
                    f"entry_price=${closed.entry_price:.2f}, "
                    f"quantity={closed.quantity}, "
                    f"timestamp={closed.timestamp.strftime('%H:%M:%S')}"
                )

                # 在处理前记录当前未平仓交易
                result = await db.execute(
                    select(Trade).where(
                        Trade.trader_id == self.config.trader_id,
                        Trade.exit_price.is_(None)
                    )
                )
                open_trades = result.scalars().all()
                logger.info(
                    f"[{self.config.trader_id}] 当前未平仓交易数: {len(open_trades)}"
                )

                await self._handle_passive_closure(db, closed)

            # 4. 检查挂单状态（如果有订单管理器）
            if self.order_manager:
                order_changes = await self.order_manager.check_all_open_orders(db)
                if order_changes:
                    logger.info(
                        f"[{self.config.trader_id}] 订单状态变化: {len(order_changes)}个"
                    )

            # 5. 定期记录监控健康状态（每10次）
            if self._monitor_count % 10 == 0:
                logger.info(
                    f"[{self.config.trader_id}] ✅ 持仓监控任务运行正常: "
                    f"已执行{self._monitor_count}次, "
                    f"当前持仓数={len(positions)}"
                )
            # ==================== 增强日志结束 ====================

        except Exception as e:
            logger.error(f"[{self.config.trader_id}] 持仓监控失败: {e}")
            import traceback
            logger.error(traceback.format_exc())

    async def _handle_passive_closure(self, db: AsyncSession, position: PositionSnapshot):
        """处理被动平仓事件。

        Args:
            db: 数据库会话
            position: 已平仓的持仓快照
        """
        try:
            from sqlalchemy import select
            from app.models.database import Trade
            from app.models.database import Order as OrderModel

            logger.warning(
                f"[{self.config.trader_id}] 🔔 检测到被动平仓: "
                f"{position.symbol} {position.side} "
                f"entry_price=${position.entry_price:.2f} "
                f"quantity={position.quantity}"
            )

            # 查找对应的Trade记录
            result = await db.execute(
                select(Trade).where(
                    Trade.trader_id == self.config.trader_id,
                    Trade.symbol == position.symbol,
                    Trade.side == position.side,
                    Trade.exit_price.is_(None)
                ).order_by(Trade.entry_time.desc())
            )
            trade = result.scalars().first()

            if not trade:
                logger.warning(
                    f"[{self.config.trader_id}] 未找到对应的Trade记录: "
                    f"{position.symbol} {position.side}"
                )
                return

            # ==================== 核心修复：从交易所获取真实成交价格 ====================
            exit_price = None
            exit_reason = "unknown"

            # 方案1: 从交易所订单历史查询（仅真实交易）
            if self.config.execution_mode == "live" and hasattr(self.executor, 'exchange') and self.executor.exchange:
                logger.info(f"[{self.config.trader_id}] 尝试从交易所获取平仓价格...")
                exit_price = await self.position_monitor.detect_exit_price_from_exchange(
                    exchange=self.executor.exchange,
                    symbol=f"{position.symbol}USDT",  # 添加USDT后缀
                    side=position.side,
                    entry_time=trade.entry_time,
                    quantity=position.quantity
                )

            # 方案2: 如果交易所查询失败，尝试从订单表查询
            if exit_price is None:
                logger.info(f"[{self.config.trader_id}] 从订单表查询平仓价格...")
                close_side = "SELL" if position.side == "long" else "BUY"
                order_result = await db.execute(
                    select(OrderModel).where(
                        OrderModel.trader_id == self.config.trader_id,
                        OrderModel.symbol == f"{position.symbol}USDT",
                        OrderModel.side == close_side,
                        OrderModel.status == "filled",
                        OrderModel.order_category.in_(["exit", "stop_loss", "take_profit"]),
                        OrderModel.created_at >= trade.entry_time
                    ).order_by(OrderModel.created_at.desc()).limit(1)
                )
                order = order_result.scalars().first()

                if order and order.avg_fill_price:
                    exit_price = order.avg_fill_price
                    logger.info(f"从订单表找到平仓价格: ${exit_price:.2f}")

            # 方案3: 如果都失败，使用标记价格（last resort）
            if exit_price is None:
                logger.warning(
                    f"[{self.config.trader_id}] ⚠️ 无法获取实际平仓价格，"
                    f"使用position中的entry_price作为临时值（PnL将为0）"
                )
                exit_price = position.entry_price
                exit_reason = "price_not_found"
            # ==================== 核心修复结束 ====================

            # 计算盈亏
            pnl = self._calculate_pnl_for_trade(
                trade=trade,
                exit_price=exit_price
            )

            # 判断平仓原因（改进版）
            if exit_reason == "unknown":
                exit_reason = self._determine_exit_reason_enhanced(
                    trade=trade,
                    exit_price=exit_price,
                    position=position
                )

            # 更新Trade记录
            trade.exit_price = exit_price
            trade.exit_time = datetime.utcnow()
            trade.exit_reason = exit_reason
            trade.pnl = pnl["pnl"]
            trade.pnl_pct = pnl["pnl_pct"]

            await db.commit()

            # 同时添加到PerformanceAnalyzer
            perf_trade = PerfTrade(
                symbol=trade.symbol,
                side=trade.side,
                entry_price=trade.entry_price,
                exit_price=trade.exit_price,
                entry_time=trade.entry_time,
                exit_time=trade.exit_time,
                quantity=trade.quantity,
                pnl=trade.pnl,
                pnl_pct=trade.pnl_pct,
                leverage=trade.leverage
            )
            self.performance_analyzer.add_trade(perf_trade)

            # 从活跃交易字典中移除
            key = f"{trade.symbol}_{trade.side}"
            if key in self.active_trades:
                del self.active_trades[key]

            logger.info(
                f"[{self.config.trader_id}] ✅ 被动平仓已记录: {trade.symbol} {trade.side} "
                f"Reason: {exit_reason}, "
                f"Entry: ${trade.entry_price:.2f} -> Exit: ${exit_price:.2f}, "
                f"PnL: ${pnl['pnl']:.2f} ({pnl['pnl_pct']:.2f}%)"
            )

            # 发送告警（如果有重大损失）
            if pnl["pnl"] < -100:  # 损失超过$100
                logger.error(
                    f"[{self.config.trader_id}] ⚠️ 大额亏损告警: "
                    f"{trade.symbol} {trade.side} 损失 ${pnl['pnl']:.2f}"
                )

        except Exception as e:
            logger.error(f"[{self.config.trader_id}] 处理被动平仓失败: {e}")
            import traceback
            logger.error(traceback.format_exc())

    def _calculate_pnl_for_trade(self, trade: Any, exit_price: float) -> Dict[str, float]:
        """计算交易的盈亏。

        Args:
            trade: Trade对象
            exit_price: 平仓价格

        Returns:
            {"pnl": 盈亏金额, "pnl_pct": 盈亏百分比}
        """
        # 计算盈亏
        if trade.side == "long":
            pnl_pct = (exit_price - trade.entry_price) / trade.entry_price * trade.leverage * 100
        else:  # short
            pnl_pct = (trade.entry_price - exit_price) / trade.entry_price * trade.leverage * 100

        position_value_usd = trade.quantity * trade.entry_price * trade.leverage
        pnl = position_value_usd * pnl_pct / 100

        return {
            "pnl": pnl,
            "pnl_pct": pnl_pct
        }

    def _determine_exit_reason(self, trade: Any, exit_price: float) -> str:
        """判断平仓原因。

        Args:
            trade: Trade对象
            exit_price: 平仓价格

        Returns:
            平仓原因（manual/stop_loss/take_profit/liquidation）
        """
        # 检查是否接近止损价
        if trade.stop_loss_price:
            if abs(exit_price - trade.stop_loss_price) / trade.stop_loss_price < 0.01:
                return "stop_loss"

        # 检查是否接近止盈价
        if trade.take_profit_price:
            if abs(exit_price - trade.take_profit_price) / trade.take_profit_price < 0.01:
                return "take_profit"

        # TODO: 从交易所获取订单历史，确认是否强平
        # 暂时返回unknown
        return "unknown"

    def _determine_exit_reason_enhanced(
        self,
        trade: Any,
        exit_price: float,
        position: PositionSnapshot
    ) -> str:
        """增强版平仓原因判断。

        Args:
            trade: Trade对象
            exit_price: 平仓价格
            position: 持仓快照

        Returns:
            平仓原因（stop_loss/take_profit/liquidation/unknown）
        """
        # 1. 检查是否接近止损价（1%阈值）
        if trade.stop_loss_price and trade.stop_loss_price > 0:
            sl_diff_pct = abs(exit_price - trade.stop_loss_price) / trade.stop_loss_price * 100
            if sl_diff_pct < 1.0:
                logger.info(
                    f"[{self.config.trader_id}] 平仓原因判断: 接近止损价 "
                    f"(exit={exit_price:.2f}, sl={trade.stop_loss_price:.2f}, diff={sl_diff_pct:.2f}%)"
                )
                return "stop_loss"

        # 2. 检查是否接近止盈价（1%阈值）
        if trade.take_profit_price and trade.take_profit_price > 0:
            tp_diff_pct = abs(exit_price - trade.take_profit_price) / trade.take_profit_price * 100
            if tp_diff_pct < 1.0:
                logger.info(
                    f"[{self.config.trader_id}] 平仓原因判断: 接近止盈价 "
                    f"(exit={exit_price:.2f}, tp={trade.take_profit_price:.2f}, diff={tp_diff_pct:.2f}%)"
                )
                return "take_profit"

        # 3. 检查是否强平（价格接近强平价）
        # 注意: PositionSnapshot没有liquidation_price字段，需要从其他地方获取
        # 这里我们通过盈亏幅度推断
        if trade.side == "long":
            price_change = (exit_price - trade.entry_price) / trade.entry_price * 100
        else:  # short
            price_change = (trade.entry_price - exit_price) / trade.entry_price * 100

        leveraged_pnl_pct = price_change * trade.leverage

        # 大额亏损（>20%）很可能是强平或止损
        if leveraged_pnl_pct < -20:
            logger.info(
                f"[{self.config.trader_id}] 平仓原因判断: 大额亏损 ({leveraged_pnl_pct:.2f}%)，可能是强平或止损"
            )
            # 如果亏损非常严重（>40%），很可能是强平
            return "liquidation" if leveraged_pnl_pct < -40 else "stop_loss"

        # 大额盈利（>15%）很可能是止盈
        if leveraged_pnl_pct > 15:
            logger.info(
                f"[{self.config.trader_id}] 平仓原因判断: 大额盈利 ({leveraged_pnl_pct:.2f}%)，可能是止盈"
            )
            return "take_profit"

        # 默认返回unknown
        logger.debug(
            f"[{self.config.trader_id}] 平仓原因判断: 无法确定 (exit={exit_price:.2f}, pnl={leveraged_pnl_pct:.2f}%)"
        )
        return "unknown"

    async def _load_historical_trades_from_db(self):
        """从数据库加载历史交易到PerformanceAnalyzer。

        注意：这是可选功能，目前仅用于内存计算。
        完整实现需要添加数据库查询逻辑。
        """
        # TODO: 实现从数据库加载历史交易
        # from app.database import get_db
        # from app.models.database import Trade as TradeModel
        # from sqlalchemy import select
        #
        # async for db in get_db():
        #     result = await db.execute(
        #         select(TradeModel).where(
        #             TradeModel.trader_id == self.config.trader_id,
        #             TradeModel.exit_price.isnot(None)
        #         )
        #     )
        #     trades = result.scalars().all()
        #
        #     for trade in trades:
        #         perf_trade = PerfTrade(...)
        #         self.performance_analyzer.add_trade(perf_trade)
        #
        #     logger.info(f"加载了{len(trades)}笔历史交易")
        #     break

        pass

    async def get_performance_metrics(self) -> Dict[str, Any]:
        """获取性能指标。

        Returns:
            性能指标字典，包含：
            - total_trades: 总交易次数
            - win_rate: 胜率
            - sharpe_ratio: 夏普比率
            - max_drawdown_pct: 最大回撤百分比
            - profit_factor: 盈亏比
            - expectancy: 期望值
            - avg_win: 平均盈利
            - avg_loss: 平均亏损
            - calmar_ratio: 卡玛比率
        """
        metrics = self.performance_analyzer.calculate_metrics(
            account_equity=self.config.account_equity
        )

        return {
            "total_trades": metrics.total_trades,
            "winning_trades": metrics.winning_trades,
            "losing_trades": metrics.losing_trades,
            "win_rate": metrics.win_rate,
            "total_pnl": metrics.total_pnl,
            "total_pnl_pct": metrics.total_pnl_pct,
            "avg_win": metrics.avg_win,
            "avg_loss": metrics.avg_loss,
            "profit_factor": metrics.profit_factor,
            "max_drawdown": metrics.max_drawdown,
            "max_drawdown_pct": metrics.max_drawdown_pct,
            "sharpe_ratio": metrics.sharpe_ratio,
            "avg_trade_duration_hours": metrics.avg_trade_duration_hours,
            "expectancy": metrics.expectancy,
            "calmar_ratio": metrics.calmar_ratio
        }

