"""检查交易器使用的交易所配置"""

import asyncio
import sys
from pathlib import Path

# Add project root to Python path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from app.database import db_manager
from app.models.database import Trader, Exchange
from sqlalchemy import select


async def check_trader_exchange():
    """检查交易器使用的交易所配置"""
    await db_manager.initialize()

    async with db_manager.get_session() as db:
        # 查询所有使用 Hyperliquid 的交易器
        result = await db.execute(
            select(Trader)
            .where(Trader.exchange_id.in_(["hype_dex", "hype-mainnet"]))
        )
        traders = result.scalars().all()

        print("=" * 80)
        print("交易器与交易所配置关联检查")
        print("=" * 80)

        if not traders:
            print("\n❌ 没有找到使用 hype_dex 或 hype-mainnet 的交易器")

            # 查询所有 Hyperliquid 交易器
            result = await db.execute(
                select(Trader).join(Exchange).where(Exchange.type == "hyperliquid")
            )
            all_traders = result.scalars().all()

            if all_traders:
                print("\n📋 所有 Hyperliquid 交易器:")
                for trader in all_traders:
                    print(f"\n  交易器 ID: {trader.id}")
                    print(f"  交易所 ID: {trader.exchange_id}")
                    status = "RUNNING" if trader.is_running else "STOPPED"
                    print(f"  状态: {status}")
        else:
            for trader in traders:
                print(f"\n{'=' * 80}")
                print(f"Trader ID: {trader.id}")
                print(f"Exchange ID: {trader.exchange_id}")
                status = "RUNNING" if trader.is_running else "STOPPED"
                print(f"Status: {status}")

                # 获取交易所配置
                exchange = await db.get(
                    select(Exchange).where(Exchange.id == trader.exchange_id)
                )

                if exchange:
                    print(f"\n📋 交易所配置详情:")
                    print(f"  名称: {exchange.name}")
                    print(f"  类型: {exchange.type}")
                    print(f"  启用: {exchange.enabled}")
                    print(f"  测试网: {exchange.testnet}")
                    print(f"  钱包地址: {exchange.hyperliquid_wallet_addr}")

                    if exchange.testnet:
                        print(f"  API URL: https://api.hyperliquid-testnet.xyz")
                    else:
                        print(f"  API URL: https://api.hyperliquid.xyz")

                    # 判断配置是否正确
                    print(f"\n⚠️  注意:")
                    print(f"  - 您有两个交易所配置: hype_dex (测试网) 和 hype-mainnet (主网)")
                    print(f"  - 两者使用相同的钱包地址和私钥")
                    print(f"  - 确保交易器使用正确的交易所配置")

        print("\n" + "=" * 80)
        print("建议:")
        print("  1. 确认您的私钥是测试网还是主网私钥")
        print("  2. 如果是主网私钥:")
        print("     - 确保 trader.exchange_id = 'hype-mainnet'")
        print("     - 或者禁用 'hype_dex' 配置")
        print("  3. 如果是测试网私钥:")
        print("     - 确保 trader.exchange_id = 'hype_dex'")
        print("     - 或者禁用 'hype-mainnet' 配置")
        print("=" * 80)

    await db_manager.close()


if __name__ == "__main__":
    asyncio.run(check_trader_exchange())
