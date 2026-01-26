import asyncio
from app.exchanges.hyperliquid_sdk import HyperliquidSDK

async def check():
    sdk = HyperliquidSDK({
        'private_key': 'REDACTED',
        'testnet': True
    })
    await sdk._ensure_connection()

    # 查询持仓
    positions = await sdk.get_positions()
    print('持仓:')
    for pos in positions:
        print(f'  {pos.symbol}: {pos.position_amt} ({pos.side})')
        print(f'    入场: {pos.entry_price}, 标记: {pos.mark_price}')

    # 查询挂单
    orders = await sdk.get_open_orders()
    print(f'\n挂单数量: {len(orders)}')
    for order in orders:
        print(f'  币种: {order["coin"]}')
        print(f'  触发价: {order["trigger_price"]}')
        print(f'  订单类型: {order["order_type_display"]}')
        print(f'  是否触发: {order["is_trigger"]}')
        print(f'  is_position_tpsl: {order["is_position_tpsl"]}')
        print()

asyncio.run(check())
