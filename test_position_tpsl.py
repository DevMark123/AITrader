"""测试持仓关联的止损止盈功能"""
import asyncio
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
        print("\n无持仓，无法测试止损止盈")
        return

    for pos in positions:
        print(f"\n{pos.symbol} 持仓:")
        print(f"  方向: {pos.side}")
        print(f"  数量: {pos.position_amt}")
        print(f"  入场价: ${pos.entry_price}")
        print(f"  标记价: ${pos.mark_price}")

        # 计算止损价
        if pos.side == "long":
            stop_loss_price = pos.entry_price * 0.95  # 多仓：价格下跌5%
            stop_loss_desc = "95% (下跌5%止损)"
        else:
            stop_loss_price = pos.entry_price * 1.05  # 空仓：价格上涨5%
            stop_loss_desc = "105% (上涨5%止损)"

        print(f"\n设置止损单（{stop_loss_desc}）:")
        print(f"  止损价: ${stop_loss_price:.2f}")

        # 设置止损
        success = await sdk.set_stop_loss(
            symbol=pos.symbol + "USDT",
            price=stop_loss_price,
            quantity=abs(pos.position_amt)
        )

        if success:
            print(f"  [OK] 止损设置成功")
        else:
            print(f"  [X] 止损设置失败")

    # 查询挂单
    print("\n" + "=" * 80)
    print("查询挂单...")
    print("=" * 80)
    orders = await sdk.get_open_orders()

    print(f"\n挂单数量: {len(orders)}")
    for order in orders:
        print(f"\n币种: {order['coin']}")
        print(f"  订单类型: {order['order_type_display']}")
        print(f"  触发价: ${order.get('trigger_price', 'N/A')}")
        print(f"  是否触发: {order['is_trigger']}")
        print(f"  is_position_tpsl: {order['is_position_tpsl']}")

        if order['is_position_tpsl']:
            print(f"  [OK] 这是持仓关联的止盈止损单!")
        else:
            print(f"  [!] 这只是普通减仓委托")

if __name__ == "__main__":
    try:
        asyncio.run(test())
    except KeyboardInterrupt:
        print("\n\n已取消")
