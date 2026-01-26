"""AI 经验分析器。

使用 AI 分析交易数据，生成交易经验总结。
"""

from typing import List, Dict
from datetime import datetime

from app.services.ai_service import AIService, AIMessage, create_ai_service
from app.config import settings
from app.utils.logger import logger


class ExperienceAnalyzer:
    """经验分析器。

    使用 AI 分析交易历史数据，生成可操作的交易经验。
    """

    def __init__(
        self,
        ai_provider: str = None,
        ai_api_key: str = None
    ):
        """初始化分析器。

        Args:
            ai_provider: AI 服务提供商，默认从 settings 读取
            ai_api_key: API 密钥
        """
        if ai_provider is None:
            ai_provider = settings.DEFAULT_AI_PROVIDER

        # 获取 API 密钥
        if ai_api_key is None:
            # 根据提供商获取对应的 API 密钥
            if ai_provider == "deepseek":
                # DeepSeek 使用 OPENAI_API_KEY（通过 OpenAI 兼容接口）
                ai_api_key = settings.OPENAI_API_KEY.get_secret_value() if hasattr(settings, 'OPENAI_API_KEY') else None
            elif ai_provider == "openai":
                ai_api_key = settings.OPENAI_API_KEY.get_secret_value() if hasattr(settings, 'OPENAI_API_KEY') else None
            elif ai_provider == "anthropic":
                ai_api_key = settings.ANTHROPIC_API_KEY.get_secret_value() if hasattr(settings, 'ANTHROPIC_API_KEY') else None

        # 直接创建 AIService 实例，传递所有参数
        # 对于 deepseek 和 openai，使用 custom provider 和自定义 base_url
        if ai_provider in ["deepseek", "openai"]:
            # 构建完整的 API 端点
            if hasattr(settings, 'OPENAI_BASE_URL'):
                base_url = settings.OPENAI_BASE_URL
                # 如果 base_url 不包含 /chat/completions，添加它
                if not base_url.endswith("/chat/completions"):
                    base_url = base_url.rstrip('/') + "/chat/completions"
            else:
                base_url = "https://api.deepseek.com/v1/chat/completions"

            model = settings.OPENAI_DEFAULT_MODEL if hasattr(settings, 'OPENAI_DEFAULT_MODEL') else "deepseek-chat"

            self.ai_service = AIService(
                provider="custom",  # 使用 custom 绕过默认 key 查找
                api_key=ai_api_key,
                base_url=base_url,
                model=model,
                timeout=180  # 增加超时时间到 3 分钟
            )
        else:
            self.ai_service = create_ai_service(
                provider=ai_provider,
                api_key=ai_api_key
            )

        logger.info(f"ExperienceAnalyzer 初始化完成: AI提供商={ai_provider}")

    async def analyze_trades(self, trades: List[dict]) -> str:
        """分析交易数据，生成经验总结。

        Args:
            trades: 交易数据列表

        Returns:
            str: AI 生成的经验总结文本
        """
        if not trades:
            return "暂无交易数据可供分析。"

        try:
            logger.info(f"开始分析 {len(trades)} 笔交易数据")

            # 构建分析提示词
            system_prompt = self._build_system_prompt()
            user_prompt = self._build_user_prompt(trades)

            # 调用 AI
            messages = [
                AIMessage(role="system", content=system_prompt),
                AIMessage(role="user", content=user_prompt)
            ]

            response = await self.ai_service.chat(messages)
            experience = response.content

            logger.info(f"AI 分析完成，生成经验长度: {len(experience)} 字符")

            return experience

        except Exception as e:
            logger.error(f"AI 分析失败: {e}")
            return f"经验分析失败: {str(e)}"

    def _build_system_prompt(self) -> str:
        """构建系统提示词。"""
        return """你是一位专业的加密货币交易分析师，擅长从真实交易数据中总结经验和教训。

你的任务是分析用户的 Hyperliquid 交易历史，找出盈利和亏损的原因，提供具体可行的改进建议。

**分析原则**:
1. 数据驱动：基于实际交易数据，不要凭空猜测
2. 客观中立：既要指出优点，也要指出问题
3. 可操作性：提供建议必须具体可执行，避免空泛
4. 简洁明了：使用清晰的结构和语言

**输出格式**:
使用 Markdown 格式，包含以下部分：
- 📊 交易概览（数据统计）
- ✅ 成功经验（盈利交易的共同特征）
- ❌ 失败教训（亏损交易的问题）
- 💡 改进建议（3-5条具体建议）
- ⚠️ 风险警示（当前策略的潜在风险）

**重要**: 输出必须是中文，语气专业但友好。"""

    def _build_user_prompt(self, trades: List[dict]) -> str:
        """构建用户提示词。

        Args:
            trades: 交易数据列表

        Returns:
            str: 用户提示词
        """
        # 计算基础统计
        closed_trades = [t for t in trades if t.get("closed_pnl") is not None]

        if closed_trades:
            pnls = [t["closed_pnl"] for t in closed_trades]
            total_pnl = sum(pnls)
            winning_trades = [pnl for pnl in pnls if pnl > 0]
            losing_trades = [pnl for pnl in pnls if pnl < 0]
            win_rate = (len(winning_trades) / len(pnls)) * 100 if pnls else 0

            # 按币种统计
            coin_stats = {}
            for t in closed_trades:
                coin = t["coin"]
                if coin not in coin_stats:
                    coin_stats[coin] = {"count": 0, "pnl": 0}
                coin_stats[coin]["count"] += 1
                coin_stats[coin]["pnl"] += t["closed_pnl"]
        else:
            total_pnl = 0
            winning_trades = []
            losing_trades = []
            win_rate = 0
            coin_stats = {}

        # 构建提示词
        prompt_lines = [
            f"# 交易数据分析请求",
            f"",
            f"## 基础统计",
            f"- 总交易数: {len(trades)} 笔",
            f"- 已平仓: {len(closed_trades)} 笔",
            f"- 总盈亏: ${total_pnl:.2f}",
            f"- 胜率: {win_rate:.1f}%",
            f"- 盈利交易: {len(winning_trades)} 笔",
            f"- 亏损交易: {len(losing_trades)} 笔",
        ]

        # 添加币种统计
        if coin_stats:
            prompt_lines.extend([
                f"",
                f"## 按币种统计",
            ])
            for coin, stats in sorted(coin_stats.items(), key=lambda x: x[1]["pnl"], reverse=True):
                prompt_lines.append(f"- **{coin}**: {stats['count']}笔, 盈亏 ${stats['pnl']:.2f}")

        # 添加详细交易数据（最近15笔，减少上下文长度）
        prompt_lines.extend([
            f"",
            f"## 详细交易记录（最近15笔）",
            f"",
        ])

        recent_trades = trades[:15] if len(trades) > 15 else trades
        for i, trade in enumerate(recent_trades, 1):
            if trade.get("closed_pnl") is not None:
                pnl_str = f", 盈亏 ${trade['closed_pnl']:.2f}"
                pnl_emoji = "✅" if trade["closed_pnl"] > 0 else "❌"
            else:
                pnl_str = ", 未平仓"
                pnl_emoji = "⏳"

            prompt_lines.append(
                f"{i}. **{pnl_emoji} {trade['symbol']}** {trade['side']} | "
                f"${trade['price']:.2f} × {trade['quantity']:.4f} | "
                f"{trade.get('time_readable', trade['time'])}"
                f"{pnl_str}"
            )

        prompt_lines.extend([
            f"",
            f"## 分析要求",
            f"",
            f"请基于以上数据，提供：",
            f"1. **📊 交易概览**: 总结整体表现和主要问题",
            f"2. **✅ 成功经验**: 盈利交易有什么共同特征？（入场时机、币种选择、持仓时间等）",
            f"3. **❌ 失败教训**: 亏损交易的主要问题是什么？（过早平仓、追涨杀跌、仓位管理等）",
            f"4. **💡 改进建议**: 3-5条具体的策略优化建议（必须可操作）",
            f"5. **⚠️ 风险警示**: 当前策略有哪些潜在风险？",
            f"",
            f"请用中文回答，使用清晰的格式和具体的建议。"
        ])

        return "\n".join(prompt_lines)

    async def close(self):
        """关闭 AI 服务连接。"""
        await self.ai_service.close()
