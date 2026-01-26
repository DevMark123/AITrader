"""
模拟AI返回数据测试

模拟真实的AI决策响应，测试决策引擎和执行流程
"""

import asyncio
import json
from app.core.decision_engine import DecisionEngine
from app.core.trader import Trader, TraderConfig
from app.exchanges import get_connection_pool
from app.core.execution_engine import create_executor


# 模拟AI响应（包含思维链和决策JSON）
MOCK_AI_RESPONSE = """
# 📊 市场分析

当前BTC价格$91,429，24h涨幅+1%。从技术面看：
- BTC处于短期高位，RSI14达到68，接近超买区域
- MACD出现顶背离，上涨动能减弱
- 成交量有所萎缩，上涨乏力
- 关键阻力位在$92,000附近

**ETH持仓**: 当前浮盈+3.59%，持仓10分钟。ETH价格$3,101.70接近24h高点$3,143.15，短期可能面临回调。

**交易决策**: 平仓ETH锁定利润，同时做空BTC，捕捉回调机会。

```json
[
  {
    "symbol": "ETHUSDT",
    "action": "close_long",
    "position_size_usd": 5000.0,
    "reasoning": "ETH获利3.59%，到达阻力位，平仓锁定利润"
  },
  {
    "symbol": "BTCUSDT",
    "action": "open_short",
    "leverage": 10,
    "position_size_usd": 8000.0,
    "stop_loss": 93000.0,
    "take_profit": 88000.0,
    "confidence": 72,
    "risk_usd": 320.0,
    "reasoning": "BTC处于高位，RSI超买，MACD顶背离，做空捕捉回调"
  }
]
```
"""


async def test_with_mock_ai_response():
    """测试1: 使用模拟AI响应"""

    print("=" * 80)
    print("测试1: 模拟AI响应 - 平仓ETH + 开BTC空仓")
    print("=" * 80)

    # 创建决策引擎
    engine = DecisionEngine(
        ai_provider="deepseek",
        ai_api_key="dummy"  # 不会真正调用API
    )

    # 模拟上下文
    context = {
        "account": {
            "total_equity": 10000.0,
            "available": 5000.0,
            "margin_used": 5000.0,
        },
        "positions": [
            {
                "symbol": "ETH",
                "side": "long",
                "quantity": 0.5,
                "entry_price": 3000.0,
                "mark_price": 3101.70,
                "unrealized_pnl": 50.0,
                "leverage": 10,
                "position_margin": 150.0,
                "liquidation_price": 2700.0,
                "open_time": 1736428800000,
            }
        ],
        "screened_list": [],
    }

    print("\n📥 当前持仓:")
    print(f"  ETH LONG: 0.5 @ $3000.00, 浮盈: +$50.00 (+3.59%)")

    # 解析模拟响应
    print("\n📤 模拟AI响应:")
    print(MOCK_AI_RESPONSE)

    # 使用_parse_response解析
    cot_trace, decisions = engine._parse_response(MOCK_AI_RESPONSE)

    print("\n" + "=" * 80)
    print("解析结果:")
    print("=" * 80)
    print(f"思维链长度: {len(cot_trace)} 字符")
    print(f"决策数量: {len(decisions)}")

    for i, decision in enumerate(decisions, 1):
        print(f"\n决策 #{i}:")
        print(f"  币种: {decision.symbol}")
        print(f"  操作: {decision.action}")
        print(f"  仓位: ${decision.position_size_usd:.2f}" if decision.position_size_usd else "  仓位: N/A")
        print(f"  杠杆: {decision.leverage}x" if decision.leverage else "  杠杆: N/A")
        print(f"  信心度: {decision.confidence}" if decision.confidence else "  信心度: N/A")
        print(f"  理由: {decision.reasoning}")
        if decision.stop_loss:
            print(f"  止损: ${decision.stop_loss:.2f}")
        if decision.take_profit:
            print(f"  止盈: ${decision.take_profit:.2f}")
        if decision.risk_usd:
            print(f"  风险: ${decision.risk_usd:.2f}")

    # 验证决策
    print("\n" + "=" * 80)
    print("验证决策:")
    print("=" * 80)

    valid_decisions, errors = engine._validate_decisions(
        decisions=decisions,
        account_equity=10000.0,
        btc_eth_leverage=10,
        altcoin_leverage=10,
        current_positions=context["positions"]
    )

    print(f"\n原始决策数: {len(decisions)}")
    print(f"有效决策数: {len(valid_decisions)}")
    print(f"验证错误数: {len(errors)}")

    if errors:
        print(f"\n❌ 验证错误:")
        for i, error in enumerate(errors, 1):
            print(f"  {i}. {error}")

    if valid_decisions:
        print(f"\n✅ 有效决策:")
        for i, decision in enumerate(valid_decisions, 1):
            print(f"\n  决策 #{i}: {decision.symbol} - {decision.action}")
            print(f"    仓位: ${decision.position_size_usd:.2f}" if decision.position_size_usd else "    仓位: N/A")
            print(f"    理由: {decision.reasoning}")

    return valid_decisions, cot_trace


async def test_with_trader_execution():
    """测试2: 使用真实Trader执行（模拟模式）"""

    print("\n\n" + "=" * 80)
    print("测试2: 真实Trader执行（模拟交易）")
    print("=" * 80)

    # 创建交易员配置（t1交易员）
    config = TraderConfig(
        trader_id="t1",
        name="测试交易员1",
        account_equity=10000.0,
        btc_eth_leverage=10,
        altcoin_leverage=10,
        max_positions=5,
        exchange_name="hyperliquid",
        exchange_config={
            # 使用模拟配置
            "testnet": True
        },
        execution_mode="paper"  # 模拟交易
    )

    print(f"\n交易员ID: {config.trader_id}")
    print(f"账户净值: ${config.account_equity:.2f}")
    print(f"执行模式: {config.execution_mode}")

    # 创建交易员实例
    trader = Trader(config)

    try:
        # 初始化（创建executor）
        await trader.initialize()

        print(f"\n✅ 交易员初始化成功")
        print(f"执行器类型: {type(trader.executor).__name__}")

        # 解析决策
        engine = DecisionEngine(ai_provider="deepseek", ai_api_key="dummy")
        cot_trace, decisions = engine._parse_response(MOCK_AI_RESPONSE)

        # 验证决策
        valid_decisions, errors = engine._validate_decisions(
            decisions=decisions,
            account_equity=config.account_equity,
            btc_eth_leverage=config.btc_eth_leverage,
            altcoin_leverage=config.altcoin_leverage,
            current_positions=[]
        )

        if not valid_decisions:
            print("\n❌ 没有有效决策可以执行")
            return

        print(f"\n准备执行 {len(valid_decisions)} 个决策...")

        # 执行决策
        executed_count = await trader._execute_decisions(valid_decisions)

        print(f"\n✅ 执行完成: {executed_count}/{len(valid_decisions)} 个决策")

        # 查看模拟持仓
        if hasattr(trader.executor, 'positions'):
            print(f"\n当前模拟持仓:")
            for symbol, pos in trader.executor.positions.items():
                print(f"  {symbol}: {pos.side} {pos.quantity:.4f} @ ${pos.entry_price:.2f}")

    except Exception as e:
        print(f"\n❌ 执行失败: {e}")
        import traceback
        traceback.print_exc()


async def test_save_to_file():
    """测试3: 保存模拟响应到文件"""

    print("\n\n" + "=" * 80)
    print("测试3: 保存模拟数据")
    print("=" * 80)

    # 解析AI响应
    engine = DecisionEngine(ai_provider="deepseek", ai_api_key="dummy")
    cot_trace, decisions = engine._parse_response(MOCK_AI_RESPONSE)

    # 验证决策
    valid_decisions, errors = engine._validate_decisions(
        decisions=decisions,
        account_equity=10000.0,
        btc_eth_leverage=10,
        altcoin_leverage=10,
        current_positions=[]
    )

    # 保存到文件
    output = {
        "trader_id": "t1",
        "cycle_number": 1,
        "timestamp": "2026-01-09T23:54:01",
        "account_equity": 10000.0,
        "ai_response": {
            "cot_trace": cot_trace,
            "raw_response": MOCK_AI_RESPONSE,
            "decisions": [
                {
                    "symbol": d.symbol,
                    "action": d.action,
                    "position_size_usd": d.position_size_usd,
                    "leverage": d.leverage,
                    "confidence": d.confidence,
                    "reasoning": d.reasoning,
                    "stop_loss": d.stop_loss,
                    "take_profit": d.take_profit,
                    "risk_usd": d.risk_usd,
                }
                for d in valid_decisions
            ]
        },
        "validation": {
            "total_decisions": len(decisions),
            "valid_decisions": len(valid_decisions),
            "errors": errors
        }
    }

    filename = "test_t1_decision.json"
    with open(filename, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print(f"\n✅ 已保存到: {filename}")
    print(f"   - 思维链: {len(cot_trace)} 字符")
    print(f"   - 决策数: {len(valid_decisions)}")
    print(f"   - 验证错误: {len(errors)}")


async def main():
    """主函数"""
    print("\n" + "=" * 80)
    print(" " * 25 + "AI决策引擎完整测试")
    print("=" * 80)
    print("\n模拟场景: t1交易员")
    print("  - 当前持仓: ETH LONG 0.5 @ $3000 (浮盈+3.59%)")
    print("  - 决策1: 平仓ETH，锁定利润")
    print("  - 决策2: 开BTC空仓，捕捉回调")

    # 测试1: 解析和验证
    valid_decisions, cot_trace = await test_with_mock_ai_response()

    # 测试2: 执行决策
    await test_with_trader_execution()

    # 测试3: 保存到文件
    await test_save_to_file()

    print("\n" + "=" * 80)
    print("测试完成！")
    print("=" * 80)
    print("\n📁 生成的文件:")
    print("  - test_t1_decision.json: 完整决策数据")
    print("\n💡 提示:")
    print("  - 查看test_t1_decision.json了解决策详情")
    print("  - 运行 python quick_test.py 进行快速验证测试")


if __name__ == "__main__":
    asyncio.run(main())
