"""测试BTC止损单"""
import asyncio
from app.exchanges.hyperliquid_sdk import HyperliquidSDK

async def test():
    sdk = HyperliquidSDK({
        'private_key': 'REDACTED',
        'testnet': True
    })
    await sdk._ensure_connection()

    # 查询当前持仓
    positions = await sdk.get_positions()
    btc_pos = None
    for pos in positions:
        if pos.symbol == 'BTC':
            btc_pos = pos
            break

    if not btc_pos:
        print('没有BTC持仓')
        return

    print(f'BTC持仓: {btc_pos.position_amt} ({btc_pos.side})')
    print(f'入场价: {btc_pos.entry_price}')
    print(f'标记价: {btc_pos.mark_price}')

    # 计算止损价
    stop_loss_price = btc_pos.entry_price * 1.05  # 空仓105%
    print(f'\n止损价: {stop_loss_price}')

    # 设置止损
    print('\n设置止损...')
    success = await sdk.set_stop_loss(
        symbol='BTCUSDT',
        price=stop_loss_price,
        quantity=abs(btc_pos.position_amt)
    )

    print(f'止损设置结果: {success}')

    # 查询挂单
    print('\n查询挂单...')
    orders = await sdk.get_open_orders()
    print(f'挂单数量: {len(orders)}')
    for order in orders:
        if order['coin'] == 'BTC':
            print(f'\nBTC止损单:')
            print(f'  触发价: {order["trigger_price"]}')
            print(f'  订单类型: {order["order_type_display"]}')
            print(f'  is_position_tpsl: {order["is_position_tpsl"]}')

asyncio.run(test())
