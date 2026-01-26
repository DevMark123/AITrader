"""测试单个止损单"""
import asyncio
import sys
from app.exchanges.hyperliquid_sdk import HyperliquidSDK

async def test():
    sdk = HyperliquidSDK({
        'private_key': 'REDACTED',
        'testnet': True
    })
    await sdk._ensure_connection()

    # 只测试ETH止损
    print("测试ETH多仓止损...")
    print("-" * 80)

    success = await sdk.set_stop_loss(
        symbol="ETHUSDT",
        price=2925.0,
        quantity=0.1073
    )

    print(f"\n止损设置结果: {success}")

if __name__ == "__main__":
    try:
        asyncio.run(test())
    except KeyboardInterrupt:
        print("\n\n已取消")
        sys.exit(0)
