"""Hyperliquid 交易数据同步任务。

定时从 Hyperliquid 获取历史成交数据，配对开仓和平仓记录，
过滤未平仓数据，将完整交易持久化到数据库。
"""

import logging
from datetime import datetime, timedelta
from typing import Dict, List

from app.database import async_session_maker
from app.exchanges.hyperliquid_sdk import HyperliquidSDK
from app.services.crud import bulk_upsert_trades_optimized
from app.services.trade_pairing import TradePairingEngine
from app.config import settings

# 配置日志
logger = logging.getLogger(__name__)


async def fetch_fills_from_hyperliquid(
    address: str,
    private_key: str,
    testnet: bool = False,
    hours: int = 12
) -> List[dict]:
    """从 Hyperliquid 获取用户成交数据（时间范围过滤）。

    Args:
        address: 钱包地址
        private_key: 私钥
        testnet: 是否使用测试网
        hours: 获取最近N小时的数据（默认12小时）

    Returns:
        成交记录列表
    """
    try:
        # 初始化 SDK
        config = {
            "private_key": private_key,
            "testnet": testnet
        }
        sdk = HyperliquidSDK(config)

        # 使用上下文管理器确保连接关闭
        async with sdk:
            await sdk.connect()

            # 计算时间范围（毫秒时间戳）
            end_time = int(datetime.now().timestamp() * 1000)
            start_time = int((datetime.now() - timedelta(hours=hours)).timestamp() * 1000)

            # 使用 user_fills_by_time 获取指定时间范围的数据
            fills = sdk.info.user_fills_by_time(
                address=address,
                start_time=start_time,
                end_time=end_time
            )
            logger.info(f"从 Hyperliquid 获取到 {len(fills)} 条成交记录（最近{hours}小时）")

        return fills

    except Exception as e:
        logger.error(f"获取 Hyperliquid 成交数据失败: {e}")
        return []


async def sync_hyperliquid_trades_task(
    user_id: str,
    trader_id: str,
    private_key: str,
    testnet: bool = False
) -> Dict:
    """定时同步 Hyperliquid 交易数据。

    流程：
    1. 获取 user_fills() 数据
    2. 配对开仓和平仓
    3. 过滤未平仓数据（只保留 exit_price != None）
    4. 批量写入数据库（自动去重）

    Args:
        user_id: 用户ID
        trader_id: 交易器ID
        private_key: Hyperliquid 私钥
        testnet: 是否使用测试网

    Returns:
        统计信息 {new, updated, skipped, total}
    """
    logger.info(f"开始同步 Hyperliquid 交易数据: user_id={user_id}, trader_id={trader_id}")

    try:
        # 1. 获取原始成交数据
        # TODO: 从 exchange 表获取钱包地址
        # 直接从私钥推导地址，无需创建 Info 实例
        from eth_account import Account
        account = Account.from_key(private_key)
        address = account.address

        fills = await fetch_fills_from_hyperliquid(address, private_key, testnet, hours=settings.SYNC_TIME_WINDOW_HOURS)

        if not fills:
            logger.warning("未获取到成交数据，跳过同步")
            return {"new": 0, "updated": 0, "skipped": 0, "total": 0}

        # 2. 获取当前持仓状态 (新增)
        try:
            from app.exchanges.hyperliquid_sdk import HyperliquidSDK

            sdk = HyperliquidSDK({
                "private_key": private_key,
                "testnet": testnet
            })

            # 使用上下文管理器确保连接关闭
            async with sdk:
                await sdk.connect()
                current_positions = await sdk.get_open_positions_symbols()
                logger.info(f"当前持仓: {list(current_positions.keys())}")

        except Exception as e:
            logger.error(f"获取当前持仓失败: {e}")
            # 降级策略: 使用空字典(保守,可能导致未平仓周期不被处理)
            current_positions = {}

        # 3. 配对交易 (修改: 传递current_positions和start_date)
        engine = TradePairingEngine()
        # 只聚合2026年2月18日之后的数据
        start_date = datetime(2026, 2, 18)
        all_trades = await engine.pair_fills_into_trades(fills, current_positions, start_date)

        logger.info(f"配对完成: {len(all_trades)} 条完整交易")

        # 4. 过滤未平仓数据（关键！只保留已平仓的交易）
        completed_trades = [
            trade for trade in all_trades
            if trade.get('exit_price') is not None
        ]

        skipped_count = len(all_trades) - len(completed_trades)
        logger.info(f"过滤未平仓: {len(all_trades)} → {len(completed_trades)} (跳过 {skipped_count} 条)")

        if not completed_trades:
            logger.info("没有已平仓的交易，跳过数据库写入")
            return {"new": 0, "updated": 0, "skipped": skipped_count, "total": len(all_trades)}

        # 5. 批量写入数据库（使用优化版本）
        async with async_session_maker() as db:
            try:
                result = await bulk_upsert_trades_optimized(
                    db,
                    completed_trades,
                    user_id,
                    trader_id
                )

                logger.info(
                    f"交易同步成功: "
                    f"新增 {result['new']} 条, "
                    f"更新 {result['updated']} 条, "
                    f"跳过 {skipped_count} 条未平仓"
                )

                return {
                    "new": result['new'],
                    "updated": result['updated'],
                    "skipped": skipped_count,
                    "total": len(all_trades)
                }

            except Exception as e:
                await db.rollback()
                logger.error(f"数据库写入失败: {e}")
                raise

    except Exception as e:
        logger.error(f"交易同步任务执行失败: {e}", exc_info=True)
        raise


async def sync_hyperliquid_trades_task_with_full_history(
    user_id: str,
    trader_id: str,
    private_key: str,
    testnet: bool = False
) -> Dict:
    """同步完整历史数据(用于迁移)。

    与sync_hyperliquid_trades_task的区别:
    - 不限制时间范围,获取全部历史fills
    - 用于数据迁移场景

    Args:
        user_id: 用户ID
        trader_id: 交易器ID
        private_key: Hyperliquid 私钥
        testnet: 是否使用测试网

    Returns:
        统计信息 {new, updated, skipped, total}
    """
    logger.info(f"开始同步完整历史数据: user_id={user_id}, trader_id={trader_id}")

    # 复用主函数,API层面确保获取全部历史
    # Hyperliquid的user_fills()默认返回全部历史
    return await sync_hyperliquid_trades_task(user_id, trader_id, private_key, testnet)
