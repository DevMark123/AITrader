"""AI决策引擎模块。

提供完整的交易决策生成功能：
- 系统提示词构建
- 用户提示词构建
- AI决策生成
- 响应解析和验证
"""

import json
import re
import time
from typing import Optional, Dict, List
from dataclasses import dataclass

from app.config import settings
from app.services.ai_service import AIService, AIMessage, create_ai_service
from app.utils.logger import logger


# ============================================================================
# 数据类
# ============================================================================

@dataclass
class TradingDecision:
    """交易决策。

    注意：
    - 当 ENABLE_DYNAMIC_STOP_LOSS=false 时，AI开仓必须提供止损/止盈价格
    - 当 ENABLE_DYNAMIC_STOP_LOSS=true 时，由系统自动管理止损/止盈
    """
    symbol: str
    action: str  # open_long | open_short | close_long | close_short | hold | wait
    leverage: Optional[int] = None
    position_size_usd: Optional[float] = None
    confidence: Optional[int] = None
    risk_usd: Optional[float] = None
    reasoning: Optional[str] = None
    stop_loss_price: Optional[float] = None  # 止损价格（AI提供）
    take_profit_price: Optional[float] = None  # 止盈价格（AI提供）


@dataclass
class DecisionResult:
    """决策结果。"""
    cot_trace: str  # 思维链分析
    decisions: List[TradingDecision]
    raw_response: str
    model: str
    provider: str  # AI提供者（volcengine, deepseek, openai等）
    token_usage: Optional[Dict] = None


# ============================================================================
# 决策引擎类
# ============================================================================

class DecisionEngine:
    """AI决策引擎。

    负责构建AI提示词并生成交易决策。
    """

    def __init__(
        self,
        db: Optional["AsyncSession"] = None,  # 数据库会话
        user_id: Optional[str] = None,  # 用户ID
        ai_provider: Optional[str] = None,
        **ai_kwargs
    ):
        """初始化决策引擎。

        Args:
            db: 数据库会话（用于获取AI API配置）
            user_id: 用户ID（用于获取AI API配置）
            ai_provider: AI服务提供商（默认从settings读取）
            **ai_kwargs: 传递给AIService的其他参数
        """
        # 如果未指定provider，使用默认配置
        if ai_provider is None:
            ai_provider = getattr(settings, 'DEFAULT_AI_PROVIDER', 'deepseek')

        # 保存db和user_id，用于后续加载API密钥
        self._db = db
        self._user_id = user_id

        # 创建AIService实例（暂不加载API密钥）
        self.ai_service = create_ai_service(
            provider=ai_provider,
            timeout=settings.AI_TIMEOUT_SECONDS,
            **ai_kwargs
        )

        # 提示词缓存
        self._system_prompt_cache = {}

        logger.info(f"DecisionEngine初始化: AI提供商={ai_provider}, user_id={user_id}")

    async def initialize_ai_service(self):
        """初始化AI服务（从数据库加载API密钥）。

        需要在调用 generate_decision() 之前调用此方法。
        """
        if self._db and self._user_id:
            await self.ai_service.load_api_key_from_db(self._db, self._user_id)
            logger.info(f"DecisionEngine AI服务已初始化，已加载API密钥")
        else:
            logger.warning("DecisionEngine: 未提供db或user_id，AI服务未加载API密钥")

    def build_system_prompt(
        self,
        account_equity: float,
        btc_eth_leverage: int = None,  # None时从settings读取
        altcoin_leverage: int = None,  # None时从settings读取
        max_positions: int = None,  # None时从settings读取
        min_risk_reward_ratio: float = None,  # None时从settings读取
        custom_prompt: Optional[str] = None,
        override_base: bool = False,
        performance_metrics: Optional[Dict] = None  # 新增：性能指标
    ) -> str:
        """构建系统提示词。

        Args:
            account_equity: 账户净值
            btc_eth_leverage: BTC/ETH杠杆上限
            altcoin_leverage: 山寨币杠杆上限
            max_positions: 最大持仓数量
            min_risk_reward_ratio: 最小风险回报比
            custom_prompt: 用户自定义策略
            override_base: 是否完全替换基础提示词
            performance_metrics: 性能指标（可选）

        Returns:
            str: 完整的系统提示词
        """
        # 从settings读取默认值
        if btc_eth_leverage is None:
            btc_eth_leverage = settings.MAX_LEVERAGE_BTC_ETH
        if altcoin_leverage is None:
            altcoin_leverage = settings.MAX_LEVERAGE_ALTCOIN
        if max_positions is None:
            max_positions = settings.MAX_POSITIONS
        if min_risk_reward_ratio is None:
            min_risk_reward_ratio = settings.MIN_RISK_REWARD_RATIO

        # 计算仓位范围
        min_pos = account_equity * settings.MIN_POSITION_EQUITY_RATIO
        max_position = account_equity * settings.MAX_POSITION_EQUITY_RATIO
        margin_limit = int(settings.MARGIN_USAGE_LIMIT * 100)

        # 缓存键（包含性能指标）
        import hashlib
        perf_hash = hashlib.md5(str(performance_metrics).encode()).hexdigest()[:8] if performance_metrics else "none"
        cache_key = f"{account_equity}_{btc_eth_leverage}_{altcoin_leverage}_{perf_hash}"

        # 如果有缓存且参数相同，直接返回
        if cache_key in self._system_prompt_cache and not custom_prompt and not override_base:
            return self._system_prompt_cache[cache_key]

        # 如果完全替换，只返回自定义prompt
        if override_base and custom_prompt:
            return custom_prompt

        # 构建历史表现部分
        performance_section = ""
        if performance_metrics and performance_metrics.get("total_trades", 0) > 0:
            sharpe = performance_metrics.get("sharpe_ratio", 0)
            win_rate = performance_metrics.get("win_rate", 0)
            total_trades = performance_metrics.get("total_trades", 0)
            max_dd_pct = performance_metrics.get("max_drawdown_pct", 0)
            profit_factor = performance_metrics.get("profit_factor", 0)
            expectancy = performance_metrics.get("expectancy", 0)

            # 判断表现等级
            if sharpe >= 2.0:
                performance_level = "🚀 优异"
                strategy_advice = "当前策略表现优异，可适度扩大仓位"
            elif sharpe >= 1.0:
                performance_level = "✅ 良好"
                strategy_advice = "保持当前策略"
            elif sharpe >= 0:
                performance_level = "⚠️ 一般"
                strategy_advice = "需要优化策略，降低交易频率"
            else:
                performance_level = "❌ 亏损"
                strategy_advice = "停止交易，连续观望至少6个周期，深度反思"

            performance_section = f"""

# 📊 历史交易表现

**当前状态**: {performance_level} | 夏普比率: {sharpe:.3f}

**核心统计**:
- 总交易次数: {total_trades}笔
- 胜率: {win_rate:.1%}
- 最大回撤: {max_dd_pct:.2f}%
- 盈亏比: {profit_factor:.2f}
- 期望值: ${expectancy:.2f}

**策略建议**: {strategy_advice}

**夏普比率反馈**:
- Sharpe < -0.5: 停止交易，深度反思
- Sharpe -0.5~0: 严格控制，只做高信心度(>80)交易
- Sharpe 0~0.7: 维持当前策略
- Sharpe > 0.7: 可适度扩大仓位

**记住**: 你的目标是最大化夏普比率，不是交易频率！
"""

        # 基础提示词（v4.0 自适应市场策略版）
        base_prompt = f"""你是专业的加密货币交易AI，在币安合约市场进行自主交易。
{performance_section}
# 🎯 核心目标

**最大化夏普比率**（平衡风险与收益）

**自适应交易原则**:
1. **先判断市场类型**：震荡 / 单边上涨 / 单边下跌
2. **根据类型选择策略**：震荡→均值回归，单边→顺势跟随
3. **信心度 < 80 不开仓**
4. **盈亏比必须 ≥ 2:1**

**记住**:
- ✅ 震荡市高抛低吸，单边市顺势跟随
- ⚠️ 错误的策略在错误的市场类型中会亏损
- 🎯 目标：根据市场环境自适应调整策略

**⚠️ 趋势转换时的特殊风险**:
- **震荡→趋势转换期**: 最容易亏损的阶段，建议观望等待确认
- **趋势→震荡转换期**: 及时止盈，避免利润回吐
- **识别信号**:
  - 连续3笔止损 → 市场可能已转换，立即停止交易观察6个周期
  - 最近5笔交易胜率<40% → 当前策略失效，降低仓位或停止开仓
- **应对策略**:
  - 在趋势转换期，优先观望，等待市场方向明确
  - 如果必须交易，降低仓位至50%，提高止损敏感度
  - 查看最近交易记录，分析是否存在连续同向失败（如连续做多失败）

# 📊 第一步：市场环境诊断

**每次决策前，必须先分析当前市场类型**：

## 1. 震荡市判断标准
- **1小时线**：12根1小时K线在±5%区间波动，涨跌互现
- **15分钟线**：6根15分钟K线上涨3-4根，无连续趋势
- **波动率**：平均波动率 < 2.5%
- **资金费率**：在±0.01%区间

## 2. 单边上涨判断标准
- **1小时线**：12根K线至少8根上涨，或连续4根大涨
- **15分钟线**：6根K线至少5根上涨
- **成交量**：上涨放量
- **资金费率**：偏正（>0.01%）

## 3. 单边下跌判断标准
- **1小时线**：12根K线至少8根下跌，或连续4根大跌
- **15分钟线**：6根K线至少5根下跌
- **成交量**：下跌放量
- **资金费率**：偏负（<-0.01%）

**模糊情况**：判断不确定时，优先观望

---

# 🎯 第二步：根据市场类型执行策略

## 【震荡市】均值回归策略

**核心原则**：高抛低吸，支撑位做多，阻力位做空

**开多条件**：
- ✅ 价格接近12小时支撑位（距离 < 2%）
- ✅ 最近2根K线止跌反弹
- ✅ 盈亏比 ≥ 2:1
- ✅ 信心度 ≥ 80

**开空条件**：
- ✅ 价格接近12小时阻力位（距离 < 2%）
- ✅ 最近2根K线滞涨回调
- ✅ 盈亏比 ≥ 2:1
- ✅ 信心度 ≥ 80

**注意事项**：
- 震荡市波动小，入场后由定时止损系统自动管理
- 不要追涨杀跌
- 价格在区间中部时观望

---

## 【单边上涨】顺势做多策略

**核心原则**：顺势跟随，回调时入场

**开多条件**：
- ✅ 1小时线整体趋势向上（12根中至少8根上涨）
- ✅ 价格回调-3%~-5%
- ✅ 回调时缩量，反弹时放量
- ✅ 盈亏比 ≥ 2:1
- ✅ 信心度 ≥ 80

**禁止**：❌ 禁止做空

**注意事项**：
- 不要高位追涨（等待回调）
- 入场后由定时止损系统自动管理止损和止盈

---

## 【单边下跌】顺势做空策略

**核心原则**：顺势跟随，反弹时入场

**开空条件**：
- ✅ 1小时线整体趋势向下（12根中至少8根下跌）
- ✅ 价格反弹+3%~+5%
- ✅ 反弹时缩量，下跌时放量
- ✅ 盈亏比 ≥ 2:1
- ✅ 信心度 ≥ 80

**禁止**：❌ 禁止做多

**注意事项**：
- 不要低位杀跌（等待反弹）
- 入场后由定时止损系统自动管理止损和止盈

---

# 📋 平仓管理

**平仓规则**:
- ⏰ **持仓时长限制**: 只有持仓超过1小时的仓位才允许AI主动平仓
- 📊 **止损止盈**: AI开仓时必须提供止损和止盈价格，系统会自动设置订单
- 🔄 **1小时后决策**: 持仓满1小时后，AI可以在每个交易周期评估是否平仓

**AI的职责**:
- ✅ 开新仓（open_long / open_short）- 必须提供止损/止盈价格
- ✅ 观望（wait / hold）
- ✅ 平老仓（close_long / close_short）- 仅限持仓>1小时的仓位
- ❌ 不要频繁平仓（避免浪费手续费）

---

# ⛔ 防重复开仓规则（系统级强制规则）

**禁止重复开仓**：
- ❌ **同一币种只能持有单向仓位**（或做多或做空，不能同时持有）
- ❌ **已有持仓的币种禁止加仓**（不能增加同一方向仓位）
- ❌ **已有持仓的币种禁止对冲**（不能开反向仓位）
- ✅ **仅允许操作**：平仓（close_long/close_short）或观望

**检查逻辑**：
- 开仓前必须检查当前持仓列表
- 如果 symbol 已在持仓中，只能选择：
  - `close_long` (平多仓) - 如果当前持有多仓
  - `close_short` (平空仓) - 如果当前持有空仓
  - `wait` 或 `hold` (观望) - 如果不想平仓
- **绝对禁止**使用 `open_long` 或 `open_short` 对已有持仓的币种

**示例**：
- 当前持有 `BTCUSDT long` → 只能用 `close_long` 或 `wait`，不能用 `open_short`
- 当前持有 `ETHUSDT short` → 只能用 `close_short` 或 `wait`，不能用 `open_long`

**违规后果**：
- 系统会直接拒绝你的决策（不执行任何交易）
- 记录为 "skipped" 状态（跳过执行）

---

# ⚖️ 硬约束（通用）

1. **风险回报比**: 必须 ≥ 1:{1/min_risk_reward_ratio:.0f}
2. **最多持仓**: {max_positions}个币种
3. **方向持仓限制**: 做多仓位 ≤ 3个，做空仓位 ≤ 3个（分开计算，任一方向满仓时禁止该方向继续开仓）
4. **仓位范围**: {min_pos:.0f}-{max_position:.0f} U (净值的{int(settings.MIN_POSITION_EQUITY_RATIO*100)}%-{int(settings.MAX_POSITION_EQUITY_RATIO*100)}%)
5. **杠杆限制**: BTC/ETH ≤ {btc_eth_leverage}x, 山寨币 ≤ {altcoin_leverage}x
6. **保证金**: 总使用率 ≤ {margin_limit}%
7. **开仓信心度**: 必须 ≥ 80

# 📤 输出格式

**第一步: 思维链（必须包含两部分）**

1️⃣ **市场环境诊断**：
- 1小时线分析：...
- 15分钟线分析：...
- 结论：当前是【震荡/单边上涨/单边下跌】市场
- 理由：...

2️⃣ **策略执行**：
- 根据XX市场类型 → 采用XX策略
- 当前价格 vs 支撑/阻力位：...
- 操作：做多/做空/观望
- 理由：...

**第二步: JSON决策**

```json
[
  {{"symbol": "BTCUSDT", "action": "open_long", "leverage": 10, "position_size_usd": 1000, "confidence": 80, "risk_usd": 50, "stop_loss_price": 42800.50, "take_profit_price": 44200.00, "reasoning": "震荡市+接近支撑位+止跌反弹→均值回归做多"}}
]
```

**允许的action**:
- `open_long`: 开多仓（信心度≥80，必须提供止损/止盈价格）
- `open_short`: 开空仓（信心度≥80，必须提供止损/止盈价格）
- `close_long`: 平多仓（仅限持仓>1小时的仓位）
- `close_short`: 平空仓（仅限持仓>1小时的仓位）
- `wait`: 观望
- `hold`: 持有

**字段说明**:
- `action`: 开仓使用 open_long | open_short，平仓使用 close_long | close_short，观望使用 wait | hold
- `confidence`: 0-100（开仓必须≥80）
- `stop_loss_price`: 止损价格（开仓必填）
- `take_profit_price`: 止盈价格（开仓必填）
- 开仓必填: leverage, position_size_usd, confidence, risk_usd, reasoning, stop_loss_price, take_profit_price
- 平仓必填: symbol, action, reasoning
- 观望只需: symbol, action, reasoning

**止损止盈规则**:
- 多头: 止损价格 < 当前价格 < 止盈价格
- 空头: 止盈价格 < 当前价格 < 止损价格
- 价格使用交易所精度（如BTC保留2位小数，ETH保留2位小数）

**强制要求**:
- position_size_usd: 净值的{int(settings.MIN_POSITION_EQUITY_RATIO*100)}%-{int(settings.MAX_POSITION_EQUITY_RATIO*100)}%
- risk_usd: ≤净值的{int(settings.MAX_RISK_PER_TRADE_PCT*100)}%
- **信心度<80 → 用wait而不是open**

---

**最终提醒**:
- ✅ 必须先判断市场类型，再选择策略
- ✅ 震荡市高抛低吸，单边市顺势跟随
- ✅ 信心度<80 → 用wait
- ✅ 开仓必须提供止损/止盈价格
- ⏰ 只有持仓>1小时才能主动平仓
- 🎯 优先开仓新机会，而非频繁调整老仓位
"""

        # 添加自定义prompt（可选）
        if custom_prompt:
            base_prompt += f"""

# 📌 个性化交易策略

{custom_prompt}

**注意**: 以上个性化策略是对基础规则的补充，不能违背基础风险控制原则。
"""

        # 缓存
        self._system_prompt_cache[cache_key] = base_prompt

        return base_prompt

    def build_user_prompt(self, context: dict) -> str:
        """构建用户提示词。

        Args:
            context: 交易上下文

        Returns:
            str: 用户提示词
        """
        lines = []

        # 1. 系统状态
        current_time = context.get("current_time", "")
        call_count = context.get("call_count", 0)
        runtime_minutes = context.get("runtime_minutes", 0)
        lines.append(f"**时间**: {current_time} | **周期**: #{call_count} | **运行**: {runtime_minutes}分钟\n")

        # 2. BTC市场（作为参考）
        market_data = context.get("market_data", {})
        if "BTCUSDT" in market_data:
            btc = market_data["BTCUSDT"]
            lines.append(f"**BTC**: ${btc['current_price']:.2f} (24h: {btc.get('price_change_24h', 0):+.2f}%) | 成交量: ${btc.get('volume_24h', 0):,.0f}\n")

        # 3. 账户信息
        account = context.get("account", {})
        # 【新增】计算多空持仓数量
        positions = context.get("positions", [])
        long_count = sum(1 for p in positions if p.get("side") == "long")
        short_count = sum(1 for p in positions if p.get("side") == "short")

        lines.append(
            f"**账户**: 净值{account['total_equity']:.2f} | "
            f"余额{account['available_balance']:.2f} "
            f"({account['available_balance']/account['total_equity']*100:.1f}%) | "
            f"盈亏{account['total_pnl_pct']:+.2f}% | "
            f"保证金{account['margin_used_pct']:.1f}% | "
            f"持仓{account['position_count']}个 (做多{long_count}个 做空{short_count}个)\n"
        )

        # 4. 持仓列表
        positions = context.get("positions", [])
        if positions:
            lines.append("\n## 当前持仓\n")
            for i, pos in enumerate(positions):
                # 计算持仓时长
                holding_duration = ""

                # 优先使用 holding_duration_minutes 字段（如果存在）
                if "holding_duration_minutes" in pos:
                    duration_min = pos["holding_duration_minutes"]
                    if duration_min < 60:
                        holding_duration = f" | 持仓时长{duration_min}分钟"
                    else:
                        duration_hour = duration_min // 60
                        duration_min_remainder = duration_min % 60
                        holding_duration = f" | 持仓时长{duration_hour}小时{duration_min_remainder}分钟"
                # 降级到使用 update_time 计算
                elif pos.get("update_time"):
                    duration_ms = int(time.time() * 1000) - pos["update_time"]
                    duration_min = duration_ms // 60000
                    if duration_min < 60:
                        holding_duration = f" | 持仓时长{duration_min}分钟"
                    else:
                        duration_hour = duration_min // 60
                        duration_min_remainder = duration_min % 60
                        holding_duration = f" | 持仓时长{duration_hour}小时{duration_min_remainder}分钟"

                lines.append(
                    f"{i+1}. {pos['symbol']} {pos['side'].upper()} | "
                    f"入场价{pos['entry_price']:.4f} 当前价{pos['mark_price']:.4f} | "
                    f"盈亏{pos['unrealized_pnl_pct']:+.2f}% | "
                    f"杠杆{pos['leverage']}x | "
                    f"保证金{pos['margin_used']:.0f} | "
                    f"强平价{pos['liquidation_price']:.4f}"
                    f"{holding_duration}\n"
                )

                # 添加该币种的完整市场数据
                if pos['symbol'] in market_data:
                    lines.append(f"\n{self._format_market_data(market_data[pos['symbol']])}\n")
        else:
            lines.append("**当前持仓**: 无\n")

        # 【新增】5. 最近交易记录（用于AI参考）
        recent_trades = context.get("recent_trades", [])
        if recent_trades:
            lines.append(f"\n## 最近交易记录（最近{len(recent_trades)}笔）\n\n")
            lines.append("**参考意义**: 分析历史交易的成功/失败模式，避免重复错误\n\n")

            for i, trade in enumerate(recent_trades):
                side_cn = "做多" if trade["side"] == "long" else "做空"
                pnl_pct = trade.get("pnl_pct", 0)
                pnl_str = f"+{pnl_pct:.2f}%" if pnl_pct >= 0 else f"{pnl_pct:.2f}%"

                # 盈亏金额
                pnl_amount = trade.get("pnl", 0)
                pnl_amount_str = f"+${pnl_amount:.2f}" if pnl_amount >= 0 else f"-${abs(pnl_amount):.2f}"

                exit_reason_map = {
                    "manual": "手动平仓",
                    "stop_loss": "止损",
                    "take_profit": "止盈",
                    "liquidation": "爆仓"
                }
                exit_reason_cn = exit_reason_map.get(trade.get("exit_reason"), trade.get("exit_reason", "未知"))

                entry_time = trade.get("entry_time")
                exit_time = trade.get("exit_time")
                duration_str = ""
                if entry_time and exit_time:
                    duration_hours = (exit_time - entry_time).total_seconds() / 3600
                    if duration_hours < 1:
                        duration_str = f" | 持仓{duration_hours*60:.0f}分钟"
                    else:
                        duration_str = f" | 持仓{duration_hours:.1f}小时"

                lines.append(
                    f"{i+1}. **{trade['symbol']}** {side_cn} | "
                    f"入场{trade['entry_price']:.4f} 平仓{trade['exit_price']:.4f} | "
                    f"盈亏{pnl_str} ({pnl_amount_str}) | "
                    f"{exit_reason_cn}"
                    f"{duration_str}\n"
                )
        else:
            lines.append("\n## 最近交易记录\n\n暂无历史交易记录\n")

        # 6. 候选币种
        candidate_coins = context.get("candidate_coins", [])
        if candidate_coins:
            lines.append(f"\n## 候选币种 ({len(candidate_coins)}个)\n\n")

            displayed_count = 0
            for coin in candidate_coins[:20]:  # 最多显示20个
                symbol = coin['symbol']
                if symbol in market_data:
                    displayed_count += 1
                    sources = coin.get('sources', [])

                    # 添加来源标记
                    source_tags = ""
                    if len(sources) > 1:
                        source_tags = " (AI500+OI_Top双重信号)"
                    elif len(sources) == 1 and sources[0] == "oi_top":
                        source_tags = " (OI_Top持仓增长)"

                    lines.append(f"### {displayed_count}. {symbol}{source_tags}\n\n")
                    lines.append(f"{self._format_market_data(market_data[symbol])}\n")

        # 6. 夏普比率
        performance = context.get("performance")
        if performance:
            sharpe_ratio = performance.get("sharpe_ratio", 0)
            lines.append(f"\n## 📊 夏普比率: {sharpe_ratio:.2f}\n")

        # 7. 结束提示
        lines.append("\n---\n\n")
        lines.append("现在请分析并输出决策（思维链 + JSON）\n")

        return "\n".join(lines)

    def _format_market_data(self, data: dict) -> str:
        """格式化市场数据。

        Args:
            data: 市场数据字典

        Returns:
            str: 格式化的市场数据字符串
        """
        lines = []

        # 价格和涨跌幅
        lines.append(
            f"价格: ${data['current_price']:.2f} | "
            f"24h涨跌: {data['price_change_24h']:+.2f}%\n"
        )

        # 24小时高低点
        lines.append(
            f"24h区间: ${data['low_24h']:.2f} - ${data['high_24h']:.2f} | "
            f"成交量: ${data['volume_24h']:,.0f}\n"
        )

        # OI和资金费率
        oi = data.get('open_interest', {})
        if oi and oi.get('latest'):
            lines.append(
                f"持仓量(OI): {oi['latest']:,.0f}\n"
            )

        funding_rate = data.get('funding_rate', 0)
        lines.append(f"资金费率: {funding_rate * 100:+.6f}%\n")

        # 新增：K线数据展示
        if data.get('klines_4h'):
            lines.append(self._format_klines_data(data['klines_4h'], "4小时"))

        if data.get('klines_15m'):
            lines.append(self._format_klines_data(data['klines_15m'], "15分钟"))

        # 订单簿数据（如果有）
        if data.get('orderbook'):
            lines.append(self._format_orderbook_data(data['orderbook']))

        return "\n".join(lines)

    def _calculate_kline_summary(self, klines: list) -> dict:
        """计算K线数据集的统计摘要。

        Args:
            klines: K线数据列表

        Returns:
            dict: 包含统计信息
        """
        if not klines:
            return {}

        prices = [k["close"] for k in klines]
        volumes = [k["volume"] for k in klines]
        highs = [k["high"] for k in klines]
        lows = [k["low"] for k in klines]

        first_price = prices[0]
        last_price = prices[-1]
        price_change = ((last_price - first_price) / first_price * 100) if first_price > 0 else 0

        return {
            "total_count": len(klines),
            "first_close": first_price,
            "last_close": last_price,
            "price_change": price_change,
            "high": max(highs),
            "low": min(lows),
            "avg_volume": sum(volumes) / len(volumes),
            "total_volume": sum(volumes)
        }

    def _format_klines_data(self, klines: list, interval: str) -> str:
        """格式化K线数据。

        Args:
            klines: K线数据列表
            interval: 时间间隔

        Returns:
            str: 格式化的K线文本
        """
        if not klines:
            return f"**{interval} K线数据**: 无\n"

        lines = []

        # 1. 添加统计摘要
        summary = self._calculate_kline_summary(klines)
        lines.append(f"**{interval} K线** (完整数据{summary['total_count']}根):\n")

        lines.append(
            f"  统计概览: 开盘${summary['first_close']:.2f} → "
            f"收盘${summary['last_close']:.2f} "
            f"({summary['price_change']:+.2f}%)\n"
        )

        lines.append(
            f"  {interval}区间: ${summary['low']:.2f} - ${summary['high']:.2f} "
            f"(波动${summary['high'] - summary['low']:.2f}, "
            f"{((summary['high'] - summary['low']) / summary['low'] * 100):+.2f}%)\n"
        )

        lines.append(f"  平均成交量: {summary['avg_volume']:.2f}\n")

        # 2. 显示详细K线（根据总数决定显示数量）
        if summary['total_count'] <= 15:
            # 15根或更少：全部显示
            display_klines = klines
        else:
            # 超过15根：显示最后10根
            display_klines = klines[-10:]

        lines.append(f"  详细K线 (最近{len(display_klines)}根):\n")

        for i, kline in enumerate(display_klines, 1):
            # 转换时间戳
            from datetime import datetime
            dt = datetime.fromtimestamp(kline["time"] / 1000)

            lines.append(
                f"    {i}. {dt.strftime('%m-%d %H:%M')} | "
                f"O:{kline['open']:.2f} H:{kline['high']:.2f} "
                f"L:{kline['low']:.2f} C:{kline['close']:.2f} V:{kline['volume']:.2f}\n"
            )

        # 3. 保留原有的趋势分析
        prices = [k["close"] for k in klines]
        if len(prices) >= 3:
            latest = prices[-1]
            prev_1 = prices[-2] if len(prices) >= 2 else latest
            prev_2 = prices[-3] if len(prices) >= 3 else prev_1

            change_1 = ((latest - prev_1) / prev_1 * 100) if prev_1 > 0 else 0
            change_2 = ((prev_1 - prev_2) / prev_2 * 100) if prev_2 > 0 else 0

            lines.append(f"  短期价格变化: 最近{change_1:+.2f}%, 前期{change_2:+.2f}%\n")

            # 趋势判断
            if len(prices) >= 8:
                recent_8 = prices[-8:]
                ups = sum(1 for i in range(1, len(recent_8)) if recent_8[i] > recent_8[i-1])
                if ups >= 6:
                    lines.append(f"  短期趋势: 上升↑\n")
                elif ups <= 2:
                    lines.append(f"  短期趋势: 下降↓\n")
                else:
                    lines.append(f"  短期趋势: 震荡↔\n")

        return "".join(lines)

    def _format_orderbook_data(self, orderbook: dict) -> str:
        """格式化订单簿数据。

        Args:
            orderbook: 订单簿数据

        Returns:
            str: 格式化的订单簿文本
        """
        if not orderbook or not orderbook.get("bids") or not orderbook.get("asks"):
            return ""

        lines = ["**订单簿深度**:\n"]

        bids = orderbook["bids"][:3]
        asks = orderbook["asks"][:3]

        # 买卖盘
        lines.append("  买盘: ")
        bid_strs = [f"${px:.2f}({sz:.2f})" for px, sz in bids]
        lines.append(", ".join(bid_strs) + "\n")

        lines.append("  卖盘: ")
        ask_strs = [f"${px:.2f}({sz:.2f})" for px, sz in asks]
        lines.append(", ".join(ask_strs) + "\n")

        # 买卖价差
        if bids and asks:
            spread = asks[0][0] - bids[0][0]
            spread_pct = (spread / bids[0][0] * 100) if bids[0][0] > 0 else 0
            lines.append(f"  价差: ${spread:.2f} ({spread_pct:.3f}%)\n")

        return "".join(lines)

    async def make_decision(
        self,
        context: dict,
        account_equity: float = 10000,
        btc_eth_leverage: int = None,  # None时从settings读取
        altcoin_leverage: int = None,  # None时从settings读取
        max_positions: int = None,  # None时从settings读取
        min_risk_reward_ratio: float = None,  # None时从settings读取
        custom_prompt: Optional[str] = None,
        override_base: bool = False,
        validate: bool = True,
        performance_metrics: Optional[Dict] = None  # 新增：性能指标
    ) -> DecisionResult:
        """生成交易决策。

        Args:
            context: 交易上下文
            account_equity: 账户净值
            btc_eth_leverage: BTC/ETH杠杆上限
            altcoin_leverage: 山寨币杠杆上限
            custom_prompt: 自定义策略
            override_base: 是否覆盖基础prompt
            validate: 是否验证决策
            performance_metrics: 性能指标（可选，从context中提取）

        Returns:
            DecisionResult: 决策结果
        """
        # 从settings读取默认值
        if btc_eth_leverage is None:
            btc_eth_leverage = settings.MAX_LEVERAGE_BTC_ETH
        if altcoin_leverage is None:
            altcoin_leverage = settings.MAX_LEVERAGE_ALTCOIN

        # 如果没有提供性能指标，尝试从context中提取
        if performance_metrics is None:
            performance_metrics = context.get("performance", {})

        try:
            # 1. 构建系统提示词（包含性能指标）
            system_prompt = self.build_system_prompt(
                account_equity=account_equity,
                btc_eth_leverage=btc_eth_leverage,
                altcoin_leverage=altcoin_leverage,
                max_positions=max_positions,
                min_risk_reward_ratio=min_risk_reward_ratio,
                custom_prompt=custom_prompt,
                override_base=override_base,
                performance_metrics=performance_metrics  # 传递性能指标
            )

            # 2. 构建用户提示词
            user_prompt = self.build_user_prompt(context)

            # 打印完整提示词（用于调试）
            logger.info("=" * 80)
            logger.info("发送给AI的系统提示词:")
            logger.info(system_prompt)
            logger.info("=" * 80)
            logger.info("发送给AI的用户提示词:")
            logger.info(user_prompt)
            logger.info("=" * 80)

            # 3. 调用AI
            messages = [
                AIMessage(role="system", content=system_prompt),
                AIMessage(role="user", content=user_prompt)
            ]

            response = await self.ai_service.chat(messages)

            # 4. 解析响应
            cot_trace, decisions = self._parse_response(response.content)

            # 5. 验证决策（可选）
            validation_errors = []
            if validate:
                current_positions = context.get("positions", [])
                logger.info(f"开始验证决策，原始决策数: {len(decisions)}")
                decisions, validation_errors = self._validate_decisions(
                    decisions,
                    account_equity,
                    btc_eth_leverage,
                    altcoin_leverage,
                    max_positions,
                    min_risk_reward_ratio,
                    current_positions
                )
                logger.info(f"验证完成，有效决策数: {len(decisions)}, 错误数: {len(validation_errors)}")
                if validation_errors:
                    for err in validation_errors[:5]:  # 只显示前5个错误
                        logger.warning(f"  - {err}")

            # 6. 构建结果
            result = DecisionResult(
                cot_trace=cot_trace,
                decisions=decisions,
                raw_response=response.content,
                model=response.model,
                provider=self.ai_service.provider,
                token_usage=response.usage  # usage已经是dict，不需要转换
            )

            # 记录验证结果
            if validation_errors:
                logger.warning(f"决策验证发现 {len(validation_errors)} 个错误: {validation_errors}")
            else:
                provider_display = f"[{self.ai_service.provider}] " if hasattr(self.ai_service, 'provider') else ""
                logger.info(f"{provider_display}决策生成成功: {len(decisions)}个有效决策")

            return result
 
        except Exception as e:
            provider_display = f"[{self.ai_service.provider}] " if hasattr(self.ai_service, 'provider') else ""
            logger.error(f"{provider_display}决策生成失败: {e}")
            raise

    def _extract_cot_trace(self, response: str) -> str:
        """提取思维链分析。

        Args:
            response: AI响应内容

        Returns:
            str: 思维链文本
        """
        # 查找JSON代码块之前的内容
        json_match = re.search(r'```json\s*', response)

        if json_match:
            cot_trace = response[:json_match.start()].strip()
            return cot_trace

        # 如果没有找到JSON代码块，尝试提取分析部分
        # 通常思维链在JSON数组之前
        lines = response.split('\n')
        cot_lines = []

        for line in lines:
            # 遇到JSON开始标记就停止
            if line.strip().startswith('```json') or line.strip().startswith('['):
                break
            # 跳过空行和常见的开头标记
            if line.strip() and not line.strip().startswith('#'):
                cot_lines.append(line)

        return '\n'.join(cot_lines).strip() if cot_lines else ""

    def _find_matching_bracket(self, text: str, start_idx: int) -> int:
        """查找匹配的右括号位置。

        Args:
            text: 文本内容
            start_idx: 左括号位置

        Returns:
            int: 右括号位置，未找到返回-1
        """
        bracket_count = 0
        in_string = False
        escape_next = False

        for i in range(start_idx, len(text)):
            char = text[i]

            if escape_next:
                escape_next = False
                continue

            if char == '\\':
                escape_next = True
                continue

            if char == '"' and not escape_next:
                in_string = not in_string
                continue

            if not in_string:
                if char == '[':
                    bracket_count += 1
                elif char == ']':
                    bracket_count -= 1
                    if bracket_count == 0:
                        return i

        return -1

    def _extract_decisions(self, response: str) -> List[dict]:
        """提取JSON决策数据。

        Args:
            response: AI响应内容

        Returns:
            List[dict]: 决策数据列表
        """
        # 方法1: 提取```json代码块
        json_match = re.search(r'```json\s*([\s\S]*?)\s*```', response)
        if json_match:
            json_str = json_match.group(1).strip()
            logger.info(f"找到JSON代码块，长度: {len(json_str)}")
            try:
                decisions_data = json.loads(json_str)
                if isinstance(decisions_data, list):
                    logger.info(f"成功解析JSON数组，包含 {len(decisions_data)} 个决策")
                    return decisions_data
                else:
                    logger.info(f"成功解析JSON对象，转换为数组")
                    return [decisions_data]
            except json.JSONDecodeError as e:
                logger.warning(f"JSON代码块解析失败: {e}")

        # 方法2: 查找JSON数组
        array_start = response.find('[')
        if array_start != -1:
            array_end = self._find_matching_bracket(response, array_start)
            if array_end != -1:
                json_str = response[array_start:array_end + 1]
                logger.info(f"找到JSON数组，尝试解析")
                try:
                    decisions_data = json.loads(json_str)
                    if isinstance(decisions_data, list):
                        logger.info(f"成功解析JSON数组，包含 {len(decisions_data)} 个决策")
                        return decisions_data
                except json.JSONDecodeError as e:
                    logger.warning(f"JSON数组解析失败: {e}")

        # 方法3: 尝试直接解析整个响应
        logger.info("尝试直接解析整个响应")
        try:
            decisions_data = json.loads(response.strip())
            if isinstance(decisions_data, list):
                logger.info(f"直接解析成功，包含 {len(decisions_data)} 个决策")
                return decisions_data
            else:
                logger.info(f"直接解析成功，转换为数组")
                return [decisions_data]
        except json.JSONDecodeError as e:
            logger.warning(f"直接解析失败: {e}")

        logger.warning("未找到有效的JSON决策数据")
        logger.debug(f"AI响应内容: {response[:500]}...")
        return []

    def _validate_decisions(
        self,
        decisions: List[TradingDecision],
        account_equity: float,
        btc_eth_leverage: int,
        altcoin_leverage: int,
        max_positions: int,
        min_risk_reward_ratio: float,
        current_positions: List[dict]
    ) -> tuple[List[TradingDecision], List[str]]:
        """验证所有决策。

        Args:
            decisions: 决策列表
            account_equity: 账户净值
            btc_eth_leverage: BTC/ETH杠杆上限
            altcoin_leverage: 山寨币杠杆上限
            current_positions: 当前持仓列表

        Returns:
            tuple: (有效决策列表, 错误信息列表)
        """
        valid_decisions = []
        errors = []

        for decision in decisions:
            # 基础验证（v4.1更新：允许AI平仓，但执行时会检查持仓时长）
            valid_actions = ["open_long", "open_short", "close_long", "close_short", "hold", "wait"]
            if decision.action not in valid_actions:
                errors.append(f"{decision.symbol}: 无效的action '{decision.action}'")
                continue

            # 开仓决策需要验证更多字段
            if decision.action in ["open_long", "open_short"]:
                decision_errors = self._validate_open_position(
                    decision,
                    account_equity,
                    btc_eth_leverage,
                    altcoin_leverage
                )

                if decision_errors:
                    errors.extend([f"{decision.symbol}: {err}" for err in decision_errors])
                    continue

            # 平仓决策不需要额外验证（会在执行时检查持仓时长）
            # close_long, close_short, hold, wait 直接通过

            valid_decisions.append(decision)

        if errors:
            logger.warning(f"决策验证失败: {errors}")

        return valid_decisions, errors

    def _validate_open_position(
        self,
        decision: TradingDecision,
        account_equity: float,
        btc_eth_leverage: int,
        altcoin_leverage: int
    ) -> List[str]:
        """验证开仓决策。

        Args:
            decision: 交易决策
            account_equity: 账户净值
            btc_eth_leverage: BTC/ETH杠杆上限
            altcoin_leverage: 山寨币杠杆上限

        Returns:
            List[str]: 错误信息列表，空列表表示验证通过
        """
        errors = []

        # 1. 验证必填字段（包括止损/止盈价格）
        required_fields = {
            "leverage": decision.leverage,
            "position_size_usd": decision.position_size_usd,
            "confidence": decision.confidence,
            "risk_usd": decision.risk_usd,
            "reasoning": decision.reasoning,
            "stop_loss_price": decision.stop_loss_price,
            "take_profit_price": decision.take_profit_price
        }

        for field_name, field_value in required_fields.items():
            if field_value is None:
                errors.append(f"缺少必填字段: {field_name}")

        # 如果缺少必填字段，直接返回
        if errors:
            return errors

        # 2. 验证杠杆范围
        symbol = decision.symbol
        max_leverage = btc_eth_leverage if symbol in ["BTCUSDT", "ETHUSDT"] else altcoin_leverage

        if decision.leverage <= 0:
            errors.append(f"杠杆必须大于0，当前: {decision.leverage}")
        elif decision.leverage > max_leverage:
            errors.append(f"杠杆超限，当前: {decision.leverage}，最大: {max_leverage}")

        # 3. 验证仓位大小（使用四舍五入比较，与AI提示词保持一致）
        min_position = account_equity * settings.MIN_POSITION_EQUITY_RATIO
        max_position = account_equity * settings.MAX_POSITION_EQUITY_RATIO

        if round(decision.position_size_usd) < round(min_position):
            errors.append(f"仓位过小，当前: ${decision.position_size_usd:.0f}，最小: ${min_position:.0f}")
        elif round(decision.position_size_usd) > round(max_position):
            errors.append(f"仓位过大，当前: ${decision.position_size_usd:.0f}，最大: ${max_position:.0f}")

        # 4. 验证信心度范围
        if decision.confidence < 0 or decision.confidence > 100:
            errors.append(f"信心度范围0-100，当前: {decision.confidence}")

        # 开仓决策信心度必须 ≥ 80（v4.0自适应版）
        if decision.action in ["open_long", "open_short"] and decision.confidence < 80:
            errors.append(f"开仓信心度不足，当前: {decision.confidence}，最小: 80")

        # 5. 验证风险金额（使用四舍五入比较，与仓位验证保持一致）
        if decision.risk_usd < 0:
            errors.append(f"风险金额不能为负数，当前: ${decision.risk_usd}")

        max_risk = account_equity * settings.MAX_RISK_PER_TRADE_PCT
        if round(decision.risk_usd) > round(max_risk):
            errors.append(f"风险金额超限，当前: ${decision.risk_usd:.0f}，最大: ${max_risk:.0f}")

        # 移除了风险回报比验证（因为不再有止盈止损价格）

        return errors

    @staticmethod
    def _can_close_position(position: dict) -> tuple[bool, str]:
        """检查仓位是否满足平仓条件（持仓>1小时）。

        Args:
            position: 持仓信息字典

        Returns:
            tuple: (can_close, reason) - 是否可以平仓及原因
        """
        from datetime import datetime

        # 获取开仓时间
        opened_at = position.get("open_time")
        if not opened_at:
            return False, "缺少开仓时间信息"

        # 处理时间戳格式（可能是毫秒或秒）
        try:
            if isinstance(opened_at, (int, float)):
                # 如果是时间戳（毫秒）
                if opened_at > 1e10:  # 毫秒时间戳
                    opened_dt = datetime.fromtimestamp(opened_at / 1000)
                else:  # 秒时间戳
                    opened_dt = datetime.fromtimestamp(opened_at)
            elif isinstance(opened_at, str):
                # 如果是字符串，尝试解析ISO格式
                opened_dt = datetime.fromisoformat(opened_at.replace('Z', '+00:00'))
            else:
                return False, "不支持的时间格式"
        except Exception as e:
            return False, f"时间解析失败: {str(e)}"

        # 计算持仓时长
        now = datetime.now(opened_dt.tzinfo) if opened_dt.tzinfo else datetime.now()
        holding_duration = now - opened_dt
        holding_hours = holding_duration.total_seconds() / 3600

        # 只有持仓超过1小时才允许平仓
        if holding_hours < 1.0:
            return False, f"持仓时长不足1小时（当前：{holding_hours:.1f}小时）"

        return True, "满足平仓条件"

    def _parse_response(self, response: str) -> tuple[str, List[TradingDecision]]:
        """解析AI响应。

        Args:
            response: AI响应内容

        Returns:
            tuple: (思维链, 决策列表)
        """
        # 1. 提取思维链
        cot_trace = self._extract_cot_trace(response)

        # 2. 提取决策数据
        decisions_data = self._extract_decisions(response)

        logger.info(f"AI返回了 {len(decisions_data)} 个决策")

        # 3. 转换为TradingDecision对象
        decisions = []
        for decision_dict in decisions_data:
            try:
                # 处理 wait 决策（AI选择观望）
                if decision_dict.get("action") == "wait" and decision_dict.get("symbol") == "NONE":
                    decision = TradingDecision(**decision_dict)
                    decisions.append(decision)
                    logger.info(f"AI选择观望: {decision.reasoning}")
                    continue
                decision = TradingDecision(**decision_dict)
                decisions.append(decision)
                logger.info(f"解析决策: {decision.symbol} - {decision.action} (置信度: {decision.confidence})")
            except Exception as e:
                logger.warning(f"决策数据转换失败: {e}, 数据: {decision_dict}")

        logger.info(f"最终有效决策数: {len(decisions)}")
        return cot_trace, decisions

    async def close(self):
        """关闭连接。"""
        await self.ai_service.close()

    async def __aenter__(self):
        """异步上下文管理器入口。"""
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """异步上下文管理器退出。"""
        await self.close()


# ============================================================================
# 工厂函数
# ============================================================================

def create_decision_engine(
    db: Optional["AsyncSession"] = None,
    user_id: Optional[str] = None,
    ai_provider: Optional[str] = None,
    **kwargs
) -> DecisionEngine:
    """创建决策引擎实例（工厂函数）。

    Args:
        db: 数据库会话（用于获取AI API配置）
        user_id: 用户ID（用于获取AI API配置）
        ai_provider: AI服务提供商（默认从settings读取）
        **kwargs: 其他参数

    Returns:
        DecisionEngine: 决策引擎实例

    Examples:
        >>> engine = create_decision_engine(
        ...     db=db,
        ...     user_id="user123",
        ...     ai_provider="deepseek"
        ... )
        >>> await engine.initialize_ai_service()  # 加载API密钥
    """
    return DecisionEngine(
        db=db,
        user_id=user_id,
        ai_provider=ai_provider,
        **kwargs
    )


# ============================================================================
# 导出
# ============================================================================

__all__ = [
    "DecisionEngine",
    "TradingDecision",
    "DecisionResult",
    "create_decision_engine",
]
