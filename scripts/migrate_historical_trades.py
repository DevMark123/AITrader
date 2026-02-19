"""历史交易数据迁移脚本。

使用新算法重算所有历史交易数据。

用法:
    python scripts/migrate_historical_trades.py <user_id> <trader_id>

示例:
    python scripts/migrate_historical_trades.py user-123 btc-trader-1
"""

import asyncio
import sys
from datetime import datetime

from app.database import async_session_maker
from app.services.crud import get_hyperliquid_config_for_user
from app.tasks.trade_sync_task import sync_hyperliquid_trades_task_with_full_history


async def migrate_historical_trades(user_id: str, trader_id: str):
    """迁移历史交易数据。

    流程:
    1. 验证Hyperliquid配置
    2. 清空现有历史记录
    3. 使用新算法重新同步全部历史

    Args:
        user_id: 用户ID
        trader_id: 交易器ID
    """
    print(f"{'='*60}")
    print(f"历史交易数据迁移")
    print(f"{'='*60}")
    print(f"用户ID: {user_id}")
    print(f"交易器ID: {trader_id}")
    print(f"开始时间: {datetime.now()}")
    print()

    async with async_session_maker() as db:
        # Step 1: 验证配置
        print("[1/3] 验证Hyperliquid配置...")
        config = await get_hyperliquid_config_for_user(db, user_id)

        if not config:
            print("❌ 错误: 未配置Hyperliquid交易所")
            sys.exit(1)

        print(f"✓ 配置有效 (testnet={config['testnet']})")

        # Step 2: 清空旧数据
        print("\n[2/3] 清空现有历史记录...")
        from sqlalchemy import delete
        from app.models.database import Trade

        result = await db.execute(
            delete(Trade).where(
                Trade.user_id == user_id,
                Trade.trader_id == trader_id
            )
        )
        deleted_count = result.rowcount
        await db.commit()

        print(f"✓ 已删除 {deleted_count} 条旧记录")

    # Step 3: 同步完整历史
    print("\n[3/3] 使用新算法同步完整历史...")
    print("这可能需要几分钟,请耐心等待...")

    sync_result = await sync_hyperliquid_trades_task_with_full_history(
        user_id=user_id,
        trader_id=trader_id,
        private_key=config["private_key"],
        testnet=config["testnet"]
    )

    print()
    print(f"{'='*60}")
    print(f"迁移完成!")
    print(f"{'='*60}")
    print(f"新增记录: {sync_result['new']} 条")
    print(f"更新记录: {sync_result['updated']} 条")
    print(f"跳过记录: {sync_result['skipped']} 条")
    print(f"总计: {sync_result['total']} 条")
    print(f"完成时间: {datetime.now()}")


def main():
    """主入口。"""
    if len(sys.argv) != 3:
        print("用法: python scripts/migrate_historical_trades.py <user_id> <trader_id>")
        print("示例: python scripts/migrate_historical_trades.py user-123 btc-trader-1")
        sys.exit(1)

    user_id = sys.argv[1]
    trader_id = sys.argv[2]

    try:
        asyncio.run(migrate_historical_trades(user_id, trader_id))
    except KeyboardInterrupt:
        print("\n\n⚠️  迁移被用户中断")
        sys.exit(1)
    except Exception as e:
        print(f"\n\n❌ 迁移失败: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
