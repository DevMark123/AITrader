"""Hyperliquid 历史仓位数据同步脚本。

功能:
1. 从 Hyperliquid 获取历史成交数据
2. 智能配对开仓和平仓记录
3. 计算完整交易的盈亏
4. 导出为 JSON 文件用于调试

使用方法:
    # 仅获取并导出 JSON
    python scripts/sync_hyperliquid_trades.py --fetch --output data/trades.json

    # 从 JSON 导入数据库（后续实现）
    python scripts/sync_hyperliquid_trades.py --import --input data/trades.json

    # 完整同步流程
    python scripts/sync_hyperliquid_trades.py --sync

注意: 需要在 .env 文件中配置有效的 HYPERLIQUID_PRIVATE_KEY
"""

import asyncio
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Optional
from uuid import uuid4

# 添加项目根目录到 Python 路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.config import settings
from app.exchanges.hyperliquid_sdk import HyperliquidSDK


# ============================================================================
# 交易配对引擎
# ============================================================================

class TradePairingEngine:
    """交易配对引擎 - 将离散的成交记录配对为完整交易"""

    def __init__(self):
        """初始化配对引擎。"""
        self.pending_entries: Dict[str, List[dict]] = {}  # {symbol: [entries]}
        self.complete_trades: List[dict] = []

    async def pair_fills_into_trades(
        self,
        fills: List[dict]
    ) -> List[dict]:
        """配对开仓和平仓成交记录。

        Args:
            fills: 原始成交记录列表

        Returns:
            完整交易列表
        """
        # 按时间排序
        sorted_fills = sorted(fills, key=lambda x: x.get('time', 0))

        for fill in sorted_fills:
            # 判断是开仓还是平仓
            if self._is_close_fill(fill):
                # 平仓成交 - 查找匹配的开仓
                await self._match_exit(fill)
            else:
                # 开仓成交 - 存入待匹配池
                await self._store_entry(fill)

        return self.complete_trades

    def _is_close_fill(self, fill: dict) -> bool:
        """判断是否是平仓成交。

        Args:
            fill: 成交记录

        Returns:
            True if close fill, False if entry fill
        """
        # 方法1: 检查 closedPnl 字段
        if 'closedPnl' in fill:
            closed_pnl = float(fill['closedPnl'])
            if closed_pnl != 0:
                return True

        # 方法2: 检查 dir 字段
        dir_value = fill.get('dir', '')
        if 'Close' in dir_value:
            return True

        return False

    async def _match_exit(self, exit_fill: dict) -> None:
        """匹配平仓成交到开仓记录。

        Args:
            exit_fill: 平仓成交记录
        """
        symbol = exit_fill.get('coin', '')

        if not symbol:
            return

        # 从待匹配池获取开仓记录（FIFO）
        if symbol not in self.pending_entries or not self.pending_entries[symbol]:
            # 没有匹配的开仓，可能是历史数据
            print(f"   [WARNING] 未找到匹配的开仓记录: {symbol}")
            return

        entry_fill = self.pending_entries[symbol].pop(0)

        # 构建完整交易记录
        complete_trade = await self._build_complete_trade(entry_fill, exit_fill)
        self.complete_trades.append(complete_trade)

    async def _store_entry(self, entry_fill: dict) -> None:
        """存储开仓成交到待匹配池。

        Args:
            entry_fill: 开仓成交记录
        """
        symbol = entry_fill.get('coin', '')

        if not symbol:
            return

        if symbol not in self.pending_entries:
            self.pending_entries[symbol] = []

        self.pending_entries[symbol].append(entry_fill)

    async def _build_complete_trade(
        self,
        entry_fill: dict,
        exit_fill: dict
    ) -> dict:
        """构建完整交易记录。

        Args:
            entry_fill: 开仓成交
            exit_fill: 平仓成交

        Returns:
            完整交易记录
        """
        symbol = entry_fill.get('coin', '')

        # 确定交易方向（从 dir 字段判断）
        dir_value = entry_fill.get('dir', '')
        if 'Long' in dir_value:
            side = 'long'
        elif 'Short' in dir_value:
            side = 'short'
        else:
            # 降级：使用 sz 符号判断
            entry_sz = float(entry_fill.get('sz', 0))
            side = 'long' if entry_sz > 0 else 'short'

        # 转换数量（字符串 -> 浮点数）
        entry_sz = float(entry_fill.get('sz', 0))
        quantity = abs(entry_sz)

        # 时间转换
        entry_time = self._convert_timestamp(entry_fill.get('time', 0))
        exit_time = self._convert_timestamp(exit_fill.get('time', 0))

        # 转换价格（字符串 -> 浮点数）
        entry_price = float(entry_fill.get('px', 0))
        exit_price = float(exit_fill.get('px', 0))

        # 计算盈亏（使用 API 提供的 closedPnl）
        pnl_amount = float(exit_fill.get('closedPnl', 0))

        # 计算盈亏百分比
        margin = entry_price * quantity / 1  # 杠杆默认为 1
        pnl_pct = (pnl_amount / margin) * 100 if margin > 0 else 0

        # 识别平仓原因
        exit_reason = await self.detect_exit_reason(
            symbol=symbol,
            exit_time=exit_time,
            exit_price=exit_price,
            entry_price=entry_price
        )

        # 构建交易记录
        trade = {
            'id': str(uuid4()),
            'symbol': symbol,
            'side': side,
            'entry_price': entry_price,
            'entry_time': entry_time.isoformat() if entry_time else None,
            'exit_price': exit_price,
            'exit_time': exit_time.isoformat() if exit_time else None,
            'quantity': quantity,
            'leverage': 1,  # 默认杠杆 1（API 不提供此字段）
            'pnl': pnl_amount,
            'pnl_pct': pnl_pct,
            'commission': abs(float(entry_fill.get('fee', 0))) + abs(float(exit_fill.get('fee', 0))),
            'exit_reason': exit_reason,
            'entry_order_id': str(entry_fill.get('oid', '')),
            'exit_order_id': str(exit_fill.get('oid', '')),
        }

        return trade

    async def calculate_pnl(
        self,
        entry_price: float,
        exit_price: float,
        quantity: float,
        side: str,
        leverage: int
    ) -> tuple[float, float]:
        """计算盈亏金额和百分比。

        Args:
            entry_price: 开仓价格
            exit_price: 平仓价格
            quantity: 数量
            side: 交易方向 (long/short)
            leverage: 杠杆倍数

        Returns:
            (盈亏金额, 盈亏百分比)
        """
        if side == 'long':
            # 多仓盈亏
            pnl_amount = (exit_price - entry_price) * quantity * leverage
        else:
            # 空仓盈亏
            pnl_amount = (entry_price - exit_price) * quantity * leverage

        # 计算保证金
        margin = entry_price * quantity / leverage

        # 盈亏百分比
        pnl_pct = (pnl_amount / margin) * 100 if margin > 0 else 0

        return pnl_amount, pnl_pct

    async def detect_exit_reason(
        self,
        symbol: str,
        exit_time: datetime,
        exit_price: float,
        entry_price: float
    ) -> str:
        """识别平仓原因。

        Args:
            symbol: 交易对
            exit_time: 平仓时间
            exit_price: 平仓价格
            entry_price: 开仓价格

        Returns:
            平仓原因: stop_loss/take_profit/manual
        """
        # TODO: 实现更精确的平仓原因识别
        # 目前先返回 manual，后续可以通过查询订单历史来判断

        # 简单判断：如果亏损超过5%可能是止损
        price_change_pct = ((exit_price - entry_price) / entry_price) * 100
        if price_change_pct < -5:
            return 'stop_loss'
        elif price_change_pct > 5:
            return 'take_profit'
        else:
            return 'manual'

    def _convert_timestamp(self, timestamp: int) -> Optional[datetime]:
        """转换时间戳。

        Args:
            timestamp: 时间戳（可能是秒或毫秒）

        Returns:
            datetime 对象
        """
        if not timestamp:
            return None

        # 判断是秒还是毫秒
        if timestamp > 10000000000:
            # 毫秒
            return datetime.fromtimestamp(timestamp / 1000)
        else:
            # 秒
            return datetime.fromtimestamp(timestamp)


# ============================================================================
# 主程序
# ============================================================================

async def fetch_fills(sdk: HyperliquidSDK) -> List[dict]:
    """获取所有成交记录。

    Args:
        sdk: Hyperliquid SDK 实例

    Returns:
        成交记录列表
    """
    print("调用 user_fills() API...")
    fills = sdk.info.user_fills(address=sdk.address)
    print(f"获取到 {len(fills)} 条成交记录")
    return fills


async def export_to_json(trades: List[dict], filepath: str) -> None:
    """导出交易数据到 JSON 文件。

    Args:
        trades: 交易记录列表
        filepath: 输出文件路径
    """
    filepath = Path(filepath)
    filepath.parent.mkdir(parents=True, exist_ok=True)

    with open(filepath, 'w', encoding='utf-8') as f:
        json.dump(trades, f, indent=2, ensure_ascii=False)

    print(f"已导出 {len(trades)} 条交易记录到: {filepath}")


async def main():
    """主函数。"""
    parser = argparse.ArgumentParser(
        description='Hyperliquid 历史仓位数据同步脚本'
    )
    parser.add_argument(
        '--fetch',
        action='store_true',
        help='从 Hyperliquid 获取数据并导出为 JSON'
    )
    parser.add_argument(
        '--output',
        default='data/trades.json',
        help='输出 JSON 文件路径（默认: data/trades.json）'
    )
    parser.add_argument(
        '--import',
        dest='import_file',
        help='从 JSON 文件导入数据库'
    )
    parser.add_argument(
        '--sync',
        action='store_true',
        help='完整同步流程（获取+配对+导出）'
    )

    args = parser.parse_args()

    # 检查配置
    private_key = settings.HYPERLIQUID_PRIVATE_KEY
    if hasattr(private_key, 'get_secret_value'):
        private_key = private_key.get_secret_value()

    if not private_key or private_key == "your-hyperliquid-private-key-without-0x":
        print("错误: 未配置有效的 Hyperliquid 私钥")
        print("请在 .env 文件中设置 HYPERLIQUID_PRIVATE_KEY")
        return

    # 初始化 SDK
    print("=" * 80)
    print("Hyperliquid 历史仓位数据同步")
    print("=" * 80)
    print()

    print("1. 初始化 Hyperliquid SDK...")
    try:
        config = {
            "private_key": private_key,
            "testnet": settings.HYPERLIQUID_TESTNET
        }
        sdk = HyperliquidSDK(config)
        await sdk.connect()
        print("   [OK] 连接成功")
        print()
    except Exception as e:
        print(f"   [ERROR] 连接失败: {e}")
        return

    # 获取成交数据
    print("2. 获取成交数据...")
    try:
        fills = await fetch_fills(sdk)
        if not fills:
            print("   [WARNING] 没有成交记录")
            return
        print(f"   [OK] 获取到 {len(fills)} 条成交记录")
        print()
    except Exception as e:
        print(f"   [ERROR] 获取失败: {e}")
        import traceback
        traceback.print_exc()
        return

    # 配对交易
    print("3. 配对开仓和平仓...")
    try:
        engine = TradePairingEngine()
        complete_trades = await engine.pair_fills_into_trades(fills)
        print(f"   [OK] 配对完成: {len(complete_trades)} 条完整交易")
        print()

        # 统计信息
        total_pnl = sum(t.get('pnl', 0) for t in complete_trades)
        winning_trades = sum(1 for t in complete_trades if t.get('pnl', 0) > 0)
        print(f"   总盈亏: {total_pnl:.2f} USDC")
        print(f"   盈利交易: {winning_trades}/{len(complete_trades)}")
        if len(complete_trades) > 0:
            print(f"   胜率: {winning_trades/len(complete_trades)*100:.1f}%")
        print()
    except Exception as e:
        print(f"   [ERROR] 配对失败: {e}")
        import traceback
        traceback.print_exc()
        return

    # 导出 JSON
    if args.fetch or args.sync:
        print("4. 导出 JSON 文件...")
        try:
            await export_to_json(complete_trades, args.output)
            print()
        except Exception as e:
            print(f"   [ERROR] 导出失败: {e}")
            return

    # 清理
    print("5. 清理...")
    await sdk.disconnect()
    print("   [OK] 连接已关闭")
    print()

    print("=" * 80)
    print("同步完成！")
    print("=" * 80)


if __name__ == "__main__":
    asyncio.run(main())
