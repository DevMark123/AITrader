"""测试分级止损逻辑。"""

import asyncio
import sys
from app.exchanges.hyperliquid_sdk import HyperliquidSDK

async def test():
    sdk = HyperliquidSDK({
        'private_key': 'REDACTED',
        'testnet': True
    })
    await sdk._ensure_connection()

    # 查询当前持仓
    print("=" * 80)
    print("查询当前持仓...")
    print("=" * 80)
    positions = await sdk.get_positions()

    if not positions:
        print("\n无持仓，无法测试分级止损")
        return

    # 分级止损规则说明
    print("\n" + "=" * 80)
    print("分级止损规则:")
    print("=" * 80)
    print("- 盈利 < 5%  → 止损设在 -5%  （最大允许亏损5%）")
    print("- 盈利 5-10% → 止损设在 5%   （保护5%利润）")
    print("- 盈利 10-15% → 止损设在 10%  （保护10%利润）")
    print("- 盈利 15-20% → 止损设在 15%  （保护15%利润）")
    print("- 盈利 ≥ 20% → 止损设在 20%  （保护20%利润，封顶）")
    print("=" * 80)

    for pos in positions:
        print(f"\n{pos.symbol} 持仓:")
        print(f"  方向: {pos.side}")
        print(f"  数量: {pos.position_amt}")
        print(f"  杠杆: {pos.leverage}x")
        print(f"  入场价: ${pos.entry_price:.2f}")
        print(f"  标记价: ${pos.mark_price:.2f}")
        print(f"  浮盈: ${pos.un_realized_profit:.2f}")

        # 计算当前盈亏比例（考虑杠杆）
        if pos.side == "long":
            price_change_pct = ((pos.mark_price - pos.entry_price) / pos.entry_price) * 100
        else:
            price_change_pct = ((pos.entry_price - pos.mark_price) / pos.entry_price) * 100

        leveraged_pnl_pct = price_change_pct * pos.leverage

        print(f"  价格变动: {price_change_pct:+.2f}%")
        print(f"  杠杆盈亏: {leveraged_pnl_pct:+.2f}%")

        # 计算分级止损级别
        if leveraged_pnl_pct < 5.0:
            stop_loss_level = -5.0
            level_desc = "固定 -5%（最大允许亏损）"
        else:
            stop_loss_level = int(leveraged_pnl_pct / 5.0) * 5.0
            if stop_loss_level > 20.0:
                stop_loss_level = 20.0
                level_desc = "封顶 20%（最大利润保护）"
            else:
                level_desc = f"保护 {stop_loss_level}% 利润"

        print(f"\n  分级止损策略:")
        print(f"    当前杠杆盈亏: {leveraged_pnl_pct:+.2f}%")
        print(f"    止损级别: {stop_loss_level:+.2f}% ({level_desc})")

        # 计算止损价
        stop_loss_price = sdk.calculate_tiered_stop_loss(
            entry_price=pos.entry_price,
            mark_price=pos.mark_price,
            position_side=pos.side,
            leverage=pos.leverage
        )

        print(f"    止损价格: ${stop_loss_price:.2f}")

        # 验证止损价对应的盈亏
        if pos.side == "long":
            price_change_at_stop = ((stop_loss_price - pos.entry_price) / pos.entry_price) * 100
        else:
            price_change_at_stop = ((pos.entry_price - stop_loss_price) / pos.entry_price) * 100

        leveraged_pnl_at_stop = price_change_at_stop * pos.leverage

        print(f"    验证: 止损价对应杠杆盈亏 {leveraged_pnl_at_stop:+.2f}%")

        # 计算价格需要变动多少才能触发止损
        if pos.side == "long":
            price_move_to_stop = ((stop_loss_price - pos.mark_price) / pos.mark_price) * 100
        else:
            price_move_to_stop = ((pos.mark_price - stop_loss_price) / pos.mark_price) * 100

        print(f"    触发条件: 价格需要{('上涨' if price_move_to_stop > 0 else '下跌')} {abs(price_move_to_stop):.2f}%")

        # 设置分级止损
        print(f"\n  设置分级止损...")
        success = await sdk.set_stop_loss(
            symbol=pos.symbol + "USDT",
            price=None,  # 不指定价格
            auto_calculate=True,  # 启用自动计算
            use_tiered=True  # 使用分级止损逻辑
        )

        if success:
            print(f"  [OK] 分级止损设置成功")
        else:
            print(f"  [X] 分级止损设置失败")

        # 测试重复调用（验证去重逻辑）
        print(f"\n  测试重复调用（验证去重）...")
        success2 = await sdk.set_stop_loss(
            symbol=pos.symbol + "USDT",
            price=None,
            auto_calculate=True,
            use_tiered=True
        )

        if success2:
            print(f"  [OK] 重复设置成功（旧单已取消，新单已创建）")
        else:
            print(f"  [X] 重复设置失败")

    # 查询挂单
    print("\n" + "=" * 80)
    print("查询挂单...")
    print("=" * 80)
    orders = await sdk.get_open_orders()

    print(f"\n挂单数量: {len(orders)}")
    for order in orders:
        if order['order_type'] == 'stop_loss':
            print(f"\n币种: {order['coin']}")
            print(f"  触发价: ${order.get('trigger_price', 'N/A'):.2f}")
            print(f"  is_position_tpsl: {order['is_position_tpsl']}")

            if order['is_position_tpsl']:
                print(f"  [OK] 这是持仓关联的止损单!")
            else:
                print(f"  [!] 这只是普通减仓委托")

    # 测试场景
    print("\n" + "=" * 80)
    print("测试场景")
    print("=" * 80)

    test_scenarios = [
        {
            "name": "场景1: 多仓亏损",
            "entry": 90000,
            "mark": 88000,
            "side": "long",
            "leverage": 10
        },
        {
            "name": "场景2: 多仓小盈",
            "entry": 90000,
            "mark": 92000,
            "side": "long",
            "leverage": 10
        },
        {
            "name": "场景3: 多仓大盈",
            "entry": 90000,
            "mark": 95000,
            "side": "long",
            "leverage": 10
        },
        {
            "name": "场景4: 空仓亏损",
            "entry": 90000,
            "mark": 92000,
            "side": "short",
            "leverage": 10
        },
        {
            "name": "场景5: 空仓盈利26%",
            "entry": 90000,
            "mark": 76600,  # 价格下跌，空仓盈利
            "side": "short",
            "leverage": 10
        }
    ]

    for scenario in test_scenarios:
        print(f"\n{scenario['name']}")
        print(f"  入场: ${scenario['entry']:.2f}, 标记: ${scenario['mark']:.2f}, "
              f"方向: {scenario['side']}, 杠杆: {scenario['leverage']}x")

        # 计算当前盈亏
        if scenario['side'] == "long":
            price_change = ((scenario['mark'] - scenario['entry']) / scenario['entry']) * 100
        else:
            price_change = ((scenario['entry'] - scenario['mark']) / scenario['entry']) * 100

        current_pnl = price_change * scenario['leverage']
        print(f"  当前杠杆盈亏: {current_pnl:+.2f}%")

        # 计算止损价
        sl_price = sdk.calculate_tiered_stop_loss(
            entry_price=scenario['entry'],
            mark_price=scenario['mark'],
            position_side=scenario['side'],
            leverage=scenario['leverage']
        )

        # 验证止损价对应的盈亏
        if scenario['side'] == "long":
            price_change_sl = ((sl_price - scenario['entry']) / scenario['entry']) * 100
        else:
            price_change_sl = ((scenario['entry'] - sl_price) / scenario['entry']) * 100

        sl_pnl = price_change_sl * scenario['leverage']

        print(f"  止损价: ${sl_price:.2f} → 止损盈亏: {sl_pnl:+.2f}%")

        # 验证是否符合分级规则
        if current_pnl < 5.0:
            expected_sl = -5.0
        else:
            expected_sl = int(current_pnl / 5.0) * 5.0
            if expected_sl > 20.0:
                expected_sl = 20.0

        if abs(sl_pnl - expected_sl) < 0.1:  # 允许0.1%的误差
            print(f"  ✅ 符合分级规则（预期: {expected_sl:+.2f}%）")
        else:
            print(f"  ❌ 不符合分级规则（预期: {expected_sl:+.2f}%，实际: {sl_pnl:+.2f}%）")

if __name__ == "__main__":
    try:
        asyncio.run(test())
    except KeyboardInterrupt:
        print("\n\n已取消")
        sys.exit(0)
