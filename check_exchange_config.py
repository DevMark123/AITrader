"""检查数据库中的 Hyperliquid 交易所配置"""

import asyncio
import sys
from pathlib import Path

# Add project root to Python path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from app.database import db_manager
from app.models.database import Exchange
from sqlalchemy import select


async def check_config():
    """检查 Hyperliquid 交易所配置"""
    await db_manager.initialize()

    async with db_manager.get_session() as db:
        # 查询所有 Hyperliquid 交易所配置
        result = await db.execute(
            select(Exchange).where(Exchange.type == "hyperliquid")
        )
        exchanges = result.scalars().all()

        print("=" * 60)
        print("Hyperliquid 交易所配置检查")
        print("=" * 60)

        if not exchanges:
            print("❌ 没有找到 Hyperliquid 交易所配置")
        else:
            for exchange in exchanges:
                print(f"\n交易所 ID: {exchange.id}")
                print(f"名称: {exchange.name}")
                print(f"类型: {exchange.type}")
                print(f"启用状态: {exchange.enabled}")
                print(f"使用测试网: {exchange.testnet}")
                print(f"钱包地址: {exchange.hyperliquid_wallet_addr or '未设置'}")
                print(f"私钥前缀: {exchange.secret_key[:10]}..." if exchange.secret_key else "未设置")
                print(f"创建时间: {exchange.created_at}")
                print(f"更新时间: {exchange.updated_at}")

                # 判断问题
                if exchange.testnet:
                    print("\n✅ 配置为测试网")
                    print("   API URL: https://api.hyperliquid-testnet.xyz")
                else:
                    print("\n✅ 配置为主网")
                    print("   API URL: https://api.hyperliquid.xyz")

        print("\n" + "=" * 60)
        print("说明:")
        print("  - 如果您的私钥是测试网私钥，testnet 应该为 True")
        print("  - 如果您的私钥是主网私钥，testnet 应该为 False")
        print("  - 两者必须匹配，否则会出现 'User does not exist' 错误")
        print("=" * 60)

    await db_manager.close()


if __name__ == "__main__":
    asyncio.run(check_config())
