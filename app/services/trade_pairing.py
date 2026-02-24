"""交易配对服务。

将离散的成交记录配对为完整交易记录。
"""

import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Dict, Optional, Union
from uuid import uuid4

logger = logging.getLogger(__name__)


@dataclass
class PositionCycle:
    """持仓周期 - 聚合同一币种的所有开仓到一个完整周期。

    用于替代FIFO离散配对,支持多次加仓场景。
    """

    symbol: str                          # 交易对
    side: str                           # long/short
    entries: List[dict]                 # 所有开仓fills
    exits: List[dict]                   # 所有平仓fills

    # 聚合计算字段(延迟计算)
    entry_price: float = field(init=False, default=0.0)
    total_quantity: float = field(init=False, default=0.0)
    entry_time: Optional[datetime] = field(init=False, default=None)
    exit_price: float = field(init=False, default=0.0)
    exit_time: Optional[datetime] = field(init=False, default=None)
    pnl: float = field(init=False, default=0.0)
    pnl_pct: float = field(init=False, default=0.0)
    commission: float = field(init=False, default=0.0)
    leverage: int = field(init=False, default=1)

    def calculate_aggregated_values(self) -> None:
        """计算聚合指标(加权平均价格、累计数量等)。

        必须在entries和exits填充后调用。
        """
        if not self.entries:
            raise ValueError("entries不能为空")

        # 计算加权平均开仓价: sum(price * qty) / sum(qty)
        total_value = 0.0
        total_qty = 0.0

        for entry in self.entries:
            px = float(entry.get('px', 0))
            sz = abs(float(entry.get('sz', 0)))  # 使用绝对值
            total_value += px * sz
            total_qty += sz

        self.total_quantity = total_qty
        self.entry_price = total_value / total_qty if total_qty > 0 else 0.0

        # 时间范围
        timestamps = [self._convert_timestamp(e.get('time', 0)) for e in self.entries]
        self.entry_time = min(ts for ts in timestamps if ts)

        # 平仓信息
        if self.exits:
            exit_timestamps = [self._convert_timestamp(e.get('time', 0)) for e in self.exits]
            self.exit_time = max(ts for ts in exit_timestamps if ts)
            self.exit_price = float(self.exits[-1].get('px', 0))  # 最后平仓价

            # 盈亏计算(使用API提供的closedPnl)
            self.pnl = sum(float(e.get('closedPnl', 0)) for e in self.exits)

            # 盈亏百分比
            margin = self.entry_price * self.total_quantity / self.leverage
            self.pnl_pct = (self.pnl / margin) * 100 if margin > 0 else 0.0

        # 手续费
        fees = []
        fees.extend([float(e.get('fee', 0)) for e in self.entries])
        fees.extend([float(e.get('fee', 0)) for e in self.exits])
        self.commission = sum(abs(f) for f in fees)

    def to_trade_dict(self) -> dict:
        """转换为Trade模型字典格式(用于数据库写入)。

        Returns:
            dict: 符合Trade表结构的字典
        """
        return {
            'id': str(uuid4()),
            'symbol': self.symbol,
            'side': self.side,
            'entry_price': self.entry_price,
            'entry_time': self.entry_time.isoformat() if self.entry_time else None,
            'exit_price': self.exit_price if self.exits else None,
            'exit_time': self.exit_time.isoformat() if self.exit_time else None,
            'quantity': self.total_quantity,
            'leverage': self.leverage,
            'pnl': self.pnl,
            'pnl_pct': self.pnl_pct,
            'commission': self.commission,
            'exit_reason': self._detect_exit_reason(),
            'entry_order_id': str(self.entries[0].get('oid', '')) if self.entries else '',
            'exit_order_id': str(self.exits[-1].get('oid', '')) if self.exits else '',
        }

    def _detect_exit_reason(self) -> str:
        """识别平仓原因(简单实现)。

        Returns:
            str: stop_loss/take_profit/manual
        """
        if not self.exits or self.entry_price == 0:
            return 'manual'

        price_change_pct = ((self.exit_price - self.entry_price) / self.entry_price) * 100

        if self.side == 'long':
            if price_change_pct < -5:
                return 'stop_loss'
            elif price_change_pct > 5:
                return 'take_profit'
        else:  # short
            if price_change_pct > 5:
                return 'stop_loss'
            elif price_change_pct < -5:
                return 'take_profit'

        return 'manual'

    @staticmethod
    def _convert_timestamp(timestamp: int) -> Optional[datetime]:
        """转换时间戳(秒或毫秒)。

        Args:
            timestamp: 时间戳

        Returns:
            datetime对象或None
        """
        if not timestamp:
            return None

        if timestamp > 10000000000:
            return datetime.fromtimestamp(timestamp / 1000)
        else:
            return datetime.fromtimestamp(timestamp)


class PositionCycleBuilder:
    """持仓周期构建器 - 使用时间窗口聚合算法。"""

    def __init__(self):
        """初始化构建器。"""
        self.logger = logging.getLogger(__name__)

    async def build_cycles(
        self,
        fills: List[dict],
        current_positions: Dict[str, dict],
        start_date: Optional[datetime] = None
    ) -> List[PositionCycle]:
        """构建持仓周期。

        Args:
            fills: 所有历史成交记录
            current_positions: 当前持仓状态 {symbol: position_info}
            start_date: 开始日期,只处理此日期之后的交易

        Returns:
            完整的持仓周期列表(仅包含已平仓的周期)
        """
        # 日期过滤: 只处理start_date之后的成交记录
        if start_date:
            filtered_fills = []
            for fill in fills:
                timestamp = self._convert_timestamp(fill.get('time', 0))
                if timestamp and timestamp >= start_date:
                    filtered_fills.append(fill)
            self.logger.info(f"日期过滤: {len(fills)} -> {len(filtered_fills)} (从 {start_date} 开始)")
            fills = filtered_fills

        # Step 1: 按币种分组
        symbol_fills = self._group_by_symbol(fills)

        cycles = []

        # Step 2: 对每个币种构建周期
        for symbol, symbol_fills_list in symbol_fills.items():
            symbol_cycles = await self._build_symbol_cycles(
                symbol,
                symbol_fills_list,
                current_positions
            )
            cycles.extend(symbol_cycles)

        self.logger.info(f"构建完成: {len(cycles)} 个完整持仓周期")
        return cycles

    def _group_by_symbol(self, fills: List[dict]) -> Dict[str, List[dict]]:
        """按币种分组成交记录。

        Args:
            fills: 成交记录列表

        Returns:
            {symbol: fills_list}
        """
        grouped = {}
        for fill in fills:
            symbol = fill.get('coin', '')
            if not symbol:
                continue

            if symbol not in grouped:
                grouped[symbol] = []
            grouped[symbol].append(fill)

        return grouped

    async def _build_symbol_cycles(
        self,
        symbol: str,
        fills: List[dict],
        current_positions: Dict[str, dict]
    ) -> List[PositionCycle]:
        """为单个币种构建持仓周期。

        Args:
            symbol: 交易对
            fills: 该币种的所有成交记录
            current_positions: 当前持仓状态

        Returns:
            该币种的完整持仓周期列表
        """
        # Step 1: 按时间排序
        sorted_fills = sorted(fills, key=lambda x: x.get('time', 0))

        cycles = []
        current_cycle = None

        # Step 2: 遍历fills构建周期
        for fill in sorted_fills:
            is_close = self._is_close_fill(fill)

            if current_cycle is None:
                # 开始新周期(从第一个开仓开始)
                if not is_close:
                    side = self._detect_side(fill)
                    current_cycle = PositionCycle(
                        symbol=symbol,
                        side=side,
                        entries=[fill],
                        exits=[]
                    )
                else:
                    # 开头孤立的平仓 - 跳过
                    self.logger.warning(f"跳过开头孤立的平仓记录: {symbol}")
            else:
                # 向当前周期添加交易
                if is_close:
                    current_cycle.exits.append(fill)
                else:
                    current_cycle.entries.append(fill)

                # Step 3: 判断周期是否结束
                if symbol not in current_positions:
                    # 币种已不在持仓中 - 周期结束
                    try:
                        current_cycle.calculate_aggregated_values()
                        cycles.append(current_cycle)
                        self.logger.debug(
                            f"周期完成: {symbol} {current_cycle.side}, "
                            f"数量 {current_cycle.total_quantity}, "
                            f"盈亏 {current_cycle.pnl}"
                        )
                    except Exception as e:
                        self.logger.error(f"计算聚合指标失败: {e}")

                    current_cycle = None
                # else: 币种仍在持仓中,继续累积

        # Step 4: 处理未完成的周期
        if current_cycle is not None:
            self.logger.debug(
                f"币种 {symbol} 仍在持仓中,跳过未平仓周期 "
                f"(entries: {len(current_cycle.entries)}, exits: {len(current_cycle.exits)})"
            )

        return cycles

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

    def _detect_side(self, fill: dict) -> str:
        """检测交易方向。

        Args:
            fill: 成交记录

        Returns:
            'long' or 'short'
        """
        dir_value = fill.get('dir', '')

        if 'Long' in dir_value:
            return 'long'
        elif 'Short' in dir_value:
            return 'short'

        # 降级: 使用 sz 符号判断
        sz = float(fill.get('sz', 0))
        return 'long' if sz > 0 else 'short'

    @staticmethod
    def _convert_timestamp(timestamp: int) -> Optional[datetime]:
        """转换时间戳(秒或毫秒)。

        Args:
            timestamp: 时间戳

        Returns:
            datetime对象或None
        """
        if not timestamp:
            return None

        if timestamp > 10000000000:
            return datetime.fromtimestamp(timestamp / 1000)
        else:
            return datetime.fromtimestamp(timestamp)


class TradePairingEngine:
    """交易配对引擎 - 将离散的成交记录配对为完整交易"""

    def __init__(self):
        """初始化配对引擎。"""
        self.logger = logger
        self.pending_entries: Dict[str, List[dict]] = {}  # {symbol: [entries]}
        self.complete_trades: List[dict] = []

    async def pair_fills_into_trades_v1(
        self,
        fills: List[dict]
    ) -> List[dict]:
        """配对开仓和平仓成交记录(v1 - FIFO算法,已弃用)。

        保留用于回退和测试。

        Args:
            fills: 原始成交记录列表

        Returns:
            完整交易列表
        """
        # 重置状态
        self.pending_entries = {}
        self.complete_trades = []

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
            # 没有匹配的开仓，可能是历史数据或部分平仓
            logger.debug(f"未找到匹配的开仓记录: {symbol}")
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
    ) -> tuple:
        """计算盈亏金额和百分比（已弃用，使用 API 提供的 closedPnl）。

        保留此方法用于兼容性。
        """
        # 这个方法现在不再使用，因为 API 直接提供了 closedPnl
        if side == 'long':
            pnl_amount = (exit_price - entry_price) * quantity * leverage
        else:
            pnl_amount = (entry_price - exit_price) * quantity * leverage

        margin = entry_price * quantity / leverage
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
        # 简单判断：如果亏损超过5%可能是止损
        price_change_pct = ((exit_price - entry_price) / entry_price) * 100
        if price_change_pct < -5:
            return 'stop_loss'
        elif price_change_pct > 5:
            return 'take_profit'
        else:
            return 'manual'

    def _convert_timestamp(self, timestamp: int):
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

    async def pair_fills_into_trades(
        self,
        fills: List[dict],
        current_positions: Optional[Dict[str, dict]] = None,
        start_date: Optional[datetime] = None
    ) -> List[dict]:
        """配对开仓和平仓成交记录(v2 - 时间窗口聚合算法)。

        Args:
            fills: 原始成交记录列表
            current_positions: 当前持仓状态 {symbol: position_info}
            start_date: 开始日期,只处理此日期之后的交易

        Returns:
            完整交易列表
        """
        if current_positions is None:
            self.logger.warning("未提供current_positions,使用空字典(可能导致未平仓周期被错误处理)")
            current_positions = {}

        # 使用PositionCycleBuilder构建周期
        builder = PositionCycleBuilder()
        cycles = await builder.build_cycles(fills, current_positions, start_date)

        # 转换为Trade字典格式
        trades = [cycle.to_trade_dict() for cycle in cycles]

        self.logger.info(f"配对完成(v2): {len(trades)} 条完整交易")
        return trades
