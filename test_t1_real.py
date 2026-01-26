"""
t1交易员真实交易测试

直接使用真实API下单
"""

import asyncio
import os
from app.core.trader import Trader, TraderConfig
from app.core.decision_engine import DecisionEngine
from app.exchanges import get_connection_pool


# 真实AI响应（t1交易员的决策）
T1_AI_RESPONSE = """
# 市场分析

BTC当前价格$91,429，RSI14达到68接近超买，MACD出现顶背离，上涨动能减弱。
ETH当前持仓浮盈+3.59%，价格接近阻力位。

# 决策

平仓ETH锁定利润，开BTC空仓捕捉回调。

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


async def test_t1_real_trading():
    """t1交易员真实交易"""

    print("=" * 80)
    print(" " * 30 + "t1交易员真实交易")
    print("=" * 80)

    # 检查API密钥
    api_key = os.environ.get("HYPERLIQUID_API_KEY")
    api_secret = os.environ.get("HYPERLIQUID_API_SECRET")

    if not api_key or not api_secret:
        print("\n❌ 错误: 未找到Hyperliquid API密钥")
        print("\n设置方法:")
        print("  Windows:")
        print("    set HYPERLIQUID_API_KEY=your-key")
        print("    set HYPERLIQUID_API_SECRET=your-secret")
        print("  Linux/Mac:")
        print("    export HYPERLIQUID_API_KEY=your-key")
        print("    export HYPERLIQUID_API_SECRET=your-secret")
        return

    print(f"\n✅ API密钥已配置: {api_key[:10]}...{api_secret[-4:]}")

    # 创建t1交易员配置
    config = TraderConfig(
        trader_id="t1",
        name="t1交易员",
        account_equity=10000.0,
        btc_eth_leverage=10,
        altcoin_leverage=10,
        max_positions=5,
        exchange_name="hyperliquid",
        exchange_config={
            "api_key": api_key,
            "api_secret": api_secret
        },
        execution_mode="live"  # 真实交易
    )

    print(f"\n交易员配置:")
    print(f"  ID: {config.trader_id}")
    print(f"  账户净值: ${config.account_equity:.2f}")
    print(f"  执行模式: {config.execution_mode}")

    # 创建交易员
    trader = Trader(config)

    try:
        # 初始化
        print(f"\n初始化交易员...")
        await trader.initialize()
        print(f"✅ 初始化成功")

        # 查询当前状态
        print(f"\n" + "-" * 80)
        print("当前状态")
        print("-" * 80)

        pool = get_connection_pool()
        exchange = await pool.get_or_create(config.trader_id, config.exchange_name, config.exchange_config)

        balance = await exchange.get_balance()
        print(f"\n账户净值: ${balance.total_equity:.2f}")
        print(f"可用余额: ${balance.available:.2f}")

        positions = await exchange.get_positions()
        print(f"\n当前持仓: {len(positions)}个")

        for pos in positions:
            pnl_pct = (pos.unrealized_pnl / (pos.entry_price * pos.quantity)) * 100 if pos.quantity > 0 else 0
            print(f"  {pos.symbol} {pos.side}: {pos.quantity:.4f} @ ${pos.entry_price:.2f} | P&L: ${pos.unrealized_pnl:.2f} ({pnl_pct:+.2f}%)")

        # 解析AI响应
        print(f"\n" + "-" * 80)
        print("AI决策")
        print("-" * 80)

        engine = DecisionEngine(ai_provider="deepseek", ai_api_key="dummy")
        cot_trace, decisions = engine._parse_response(T1_AI_RESPONSE)

        print(f"\n思维链: {len(cot_trace)} 字符")
        print(f"决策数量: {len(decisions)}")

        for i, decision in enumerate(decisions, 1):
            print(f"\n决策 #{i}: {decision.symbol} - {decision.action}")
            if decision.position_size_usd:
                print(f"  仓位: ${decision.position_size_usd:.2f}")
            if decision.leverage:
                print(f"  杠杆: {decision.leverage}x")
            if decision.stop_loss:
                print(f"  止损: ${decision.stop_loss:.2f}")
            if decision.take_profit:
                print(f"  止盈: ${decision.take_profit:.2f}")
            print(f"  理由: {decision.reasoning}")

        # 验证决策
        print(f"\n" + "-" * 80)
        print("验证决策")
        print("-" * 80)

        valid_decisions, errors = engine._validate_decisions(
            decisions=decisions,
            account_equity=config.account_equity,
            btc_eth_leverage=config.btc_eth_leverage,
            altcoin_leverage=config.altcoin_leverage,
            current_positions=positions
        )

        print(f"\n原始决策: {len(decisions)}")
        print(f"有效决策: {len(valid_decisions)}")
        print(f"验证错误: {len(errors)}")

        if errors:
            print(f"\n错误:")
            for error in errors:
                print(f"  - {error}")

        if not valid_decisions:
            print(f"\n❌ 没有有效决策")
            return

        # 执行决策
        print(f"\n" + "-" * 80)
        print("执行交易")
        print("-" * 80)

        print(f"\n⚠️  即将执行 {len(valid_decisions)} 个真实交易!")

        for i, decision in enumerate(valid_decisions, 1):
            print(f"\n  {i}. {decision.symbol} - {decision.action}")
            if decision.position_size_usd:
                print(f"     仓位: ${decision.position_size_usd:.2f}")

        print(f"\n按Ctrl+C取消，或等待5秒自动继续...")
        try:
            await asyncio.sleep(5)
        except asyncio.CancelledError:
            print(f"\n已取消")
            return

        # 执行
        executed_count = await trader._execute_decisions(valid_decisions)

        print(f"\n✅ 执行完成: {executed_count}/{len(valid_decisions)}")

        # 查询结果
        print(f"\n" + "-" * 80)
        print("交易结果")
        print("-" * 80)

        await asyncio.sleep(2)  # 等待订单处理

        new_positions = await exchange.get_positions()
        print(f"\n当前持仓: {len(new_positions)}个")

        for pos in new_positions:
            pnl_pct = (pos.unrealized_pnl / (pos.entry_price * pos.quantity)) * 100 if pos.quantity > 0 else 0
            print(f"\n  {pos.symbol} {pos.side}:")
            print(f"    数量: {pos.quantity:.6f}")
            print(f"    入场价: ${pos.entry_price:.2f}")
            print(f"    标记价: ${pos.mark_price:.2f}")
            print(f"    未实现盈亏: ${pos.unrealized_pnl:.2f} ({pnl_pct:+.2f}%)")
            print(f"    杠杆: {pos.leverage}x")

        # 查询订单
        orders = await exchange.get_open_orders()
        if orders:
            print(f"\n挂单: {len(orders)}个")
            for order in orders:
                print(f"  {order.get('coin')}: {order.get('sz')} @ ${order.get('limitPx', '市价')}")
        else:
            print(f"\n无挂单")

    except Exception as e:
        print(f"\n❌ 错误: {e}")
        import traceback
        traceback.print_exc()


async def main():
    print("\n" + "=" * 80)
    print(" " * 25 + "t1交易员真实交易测试")
    print("=" * 80)

    print("\n⚠️  警告: 这将进行真实交易!")
    print("\n请确保:")
    print("  1. 已配置Hyperliquid API密钥")
    print("  2. 了解交易风险")
    print("  3. 有足够余额")

    print("\n设置API密钥:")
    print("  Windows:")
    print("    set HYPERLIQUID_API_KEY=your-key")
    print("    set HYPERLIQUID_API_SECRET=your-secret")
    print("  Linux/Mac:")
    print("    export HYPERLIQUID_API_KEY=your-key")
    print("    export HYPERLIQUID_API_SECRET=your-secret")

    await test_t1_real_trading()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\n已取消")
