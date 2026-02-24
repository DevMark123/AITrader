"""直接触发完整历史同步的脚本。

用法:
    python scripts/trigger_sync.py <user_id> <trader_id>

示例:
    python scripts/trigger_sync.py e8a0f849-c779-41f3-b5af-6dc8ea41d905 02ee745a-45f5-4adf-8125-c023f95af5fd
"""

import asyncio
import sys
import os
from datetime import datetime

from app.database import async_session_maker
from sqlalchemy import select
from app.models.database import Exchange
from app.tasks.trade_sync_task import sync_hyperliquid_trades_task_with_full_history


async def main():
    """主函数"""
    if len(sys.argv) != 3:
        print("用法: python scripts/trigger_sync.py <user_id> <trader_id>")
        print("示例: python scripts/trigger_sync.py user-123 trader-456")
        sys.exit(1)

    user_id = sys.argv[1]
    trader_id = sys.argv[2]

    print(f"{'='*60}")
    print(f"触发完整历史同步")
    print(f"{'='*60}")
    print(f"用户ID: {user_id}")
    print(f"交易器ID: {trader_id}")
    print(f"开始时间: {datetime.now()}")
    print()

    async with async_session_maker() as db:
        # 获取Hyperliquid配置 - 使用第一个可用的配置
        print("[1/2] 获取Hyperliquid配置...")
        result = await db.execute(
            select(Exchange).where(
                Exchange.user_id == user_id,
                Exchange.type == "hyperliquid",
                Exchange.enabled == True
            ).order_by(Exchange.created_at)
        )
        exchanges = result.scalars().all()

        if not exchanges:
            print("错误: 未配置Hyperliquid交易所")
            sys.exit(1)

        # 使用第一个配置
        exchange = exchanges[0]

        if not exchange.hyperliquid_wallet_addr:
            print("错误: Hyperliquid配置缺少钱包地址")
            sys.exit(1)

        private_key = exchange.secret_key
        if not private_key:
            print("错误: Hyperliquid配置缺少私钥")
            sys.exit(1)

        config = {
            "private_key": private_key,
            "testnet": exchange.testnet or False
        }

        print(f"配置有效 (testnet={config['testnet']})")

    # 执行同步
    print("\n[2/2] 执行完整历史同步...")
    print("这可能需要几分钟,请耐心等待...\n")

    try:
        result = await sync_hyperliquid_trades_task_with_full_history(
            user_id=user_id,
            trader_id=trader_id,
            private_key=config["private_key"],
            testnet=config["testnet"]
        )

        print()
        print(f"{'='*60}")
        print(f"同步完成!")
        print(f"{'='*60}")
        print(f"新增记录: {result['new']} 条")
        print(f"更新记录: {result['updated']} 条")
        print(f"跳过记录: {result['skipped']} 条")
        print(f"总计: {result['total']} 条")
        print(f"完成时间: {datetime.now()}")

    except Exception as e:
        print(f"\n错误: 同步失败 - {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
