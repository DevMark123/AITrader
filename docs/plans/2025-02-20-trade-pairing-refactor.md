# 历史开仓记录聚合系统重构实现计划

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 重构交易配对引擎,从FIFO离散配对算法改为时间窗口聚合算法,正确处理多次加仓场景。

**Architecture:** 引入`PositionCycle`数据模型和`PositionCycleBuilder`类,按币种聚合所有开仓/平仓记录到一个完整持仓周期,通过查询实时持仓状态判断周期结束。

**Tech Stack:** Python 3.10+, SQLAlchemy, Hyperliquid SDK, pytest, asyncio

---

## 文件结构总览

```
app/
├── services/
│   └── trade_pairing.py          # 修改: 新增PositionCycle和PositionCycleBuilder
├── tasks/
│   └── trade_sync_task.py         # 修改: 增加获取当前持仓API调用
├── exchanges/
│   └── hyperliquid_sdk.py         # 修改: 新增get_open_positions_symbols()方法
├── api/
│   └── trades.py                  # 修改: 新增完整历史同步端点
└── models/
    └── database.py                # 参考: Trade模型(无需修改)

tests/
└── test_trade_pairing.py          # 新增: 单元测试

scripts/
└── migrate_historical_trades.py   # 新增: 历史数据迁移脚本
```

---

## Task 1: 在HyperliquidSDK中新增获取当前持仓的辅助方法

**Files:**
- Modify: `app/exchanges/hyperliquid_sdk.py:593-620` (在get_positions()方法之后)

**Step 1: 阅读现有get_positions()实现**

Read: `app/exchanges/hyperliquid_sdk.py:593-620`
确认`user_state()`的返回结构和使用方式。

**Step 2: 编写get_open_positions_symbols()方法**

在`HyperliquidSDK`类中添加新方法,插入位置在`get_positions()`方法之后:

```python
async def get_open_positions_symbols(self) -> Dict[str, dict]:
    """获取当前持仓的币种列表(用于交易配对)。

    返回格式: {"BTC": {"szi": "0.5", "unrealizedPnl": "100"}, ...}

    Returns:
        Dict[str, dict]: {symbol: position_info}
    """
    try:
        user_state = await self._retry_on_429(self.info.user_state, self.address)

        asset_positions = user_state.get("assetPositions", [])

        open_positions = {}
        for asset_pos in asset_positions:
            position = asset_pos.get("position", {})
            coin = position.get("coin", "")
            szi = position.get("szi", "0")  # 持仓数量(字符串,带符号)

            # 只返回非零持仓
            if coin and szi != "0":
                open_positions[coin] = {
                    "szi": szi,
                    "unrealizedPnl": position.get("unrealizedPnl", "0"),
                    "leverage": position.get("leverage", {}).get("value", "1"),
                }

        return open_positions

    except Exception as e:
        logger.error(f"获取当前持仓失败: {e}")
        raise
```

**Step 3: 运行测试验证方法可用**

```bash
# 创建临时测试脚本
python -c "
import asyncio
from app.exchanges.hyperliquid_sdk import HyperliquidSDK

async def test():
    # 需要有效的私钥
    sdk = HyperliquidSDK({'private_key': 'YOUR_TEST_KEY', 'testnet': True})
    await sdk.connect()
    positions = await sdk.get_open_positions_symbols()
    print(f'Open positions: {positions}')
    await sdk.disconnect()

asyncio.run(test())
"
```

**Step 4: 提交**

```bash
git add app/exchanges/hyperliquid_sdk.py
git commit -m "feat(hyperliquid): add get_open_positions_symbols() method for trade pairing"
```

---

## Task 2: 创建PositionCycle数据类

**Files:**
- Modify: `app/services/trade_pairing.py:1-30` (在文件开头添加)

**Step 1: 阅读现有trade_pairing.py结构**

Read: `app/services/trade_pairing.py:1-30`
了解现有导入和类结构。

**Step 2: 编写PositionCycle数据类**

在文件开头(导入之后)添加:

```python
from dataclasses import dataclass, field
from typing import List, Dict, Optional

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
            'entry_time': self.entry_time,
            'exit_price': self.exit_price if self.exits else None,
            'exit_time': self.exit_time if self.exits else None,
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
```

**Step 3: 运行测试验证类可导入**

```bash
python -c "from app.services.trade_pairing import PositionCycle; print('PositionCycle imported successfully')"
```

**Step 4: 提交**

```bash
git add app/services/trade_pairing.py
git commit -m "feat(trade_pairing): add PositionCycle dataclass for aggregated position tracking"
```

---

## Task 3: 创建PositionCycleBuilder类

**Files:**
- Modify: `app/services/trade_pairing.py:257之后` (在TradePairingEngine类之前)

**Step 1: 编写PositionCycleBuilder类**

在`TradePairingEngine`类定义之前插入:

```python
class PositionCycleBuilder:
    """持仓周期构建器 - 使用时间窗口聚合算法。"""

    def __init__(self):
        """初始化构建器。"""
        self.logger = logging.getLogger(__name__)

    async def build_cycles(
        self,
        fills: List[dict],
        current_positions: Dict[str, dict]
    ) -> List[PositionCycle]:
        """构建持仓周期。

        Args:
            fills: 所有历史成交记录
            current_positions: 当前持仓状态 {symbol: position_info}

        Returns:
            完整的持仓周期列表(仅包含已平仓的周期)
        """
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
```

**Step 2: 运行测试验证类可导入**

```bash
python -c "from app.services.trade_pairing import PositionCycleBuilder; print('PositionCycleBuilder imported successfully')"
```

**Step 3: 提交**

```bash
git add app/services/trade_pairing.py
git commit -m "feat(trade_pairing): add PositionCycleBuilder with time-window aggregation algorithm"
```

---

## Task 4: 重构TradePairingEngine使用新算法

**Files:**
- Modify: `app/services/trade_pairing.py:257-296` (pair_fills_into_trades方法)

**Step 1: 重命名旧方法为v1**

将现有的`pair_fills_into_trades()`方法重命名为`pair_fills_into_trades_v1()`:

```python
async def pair_fills_into_trades_v1(self, fills: List[dict]) -> List[dict]:
    """配对开仓和平仓成交记录(v1 - FIFO算法,已弃用)。

    保留用于回退和测试。

    Args:
        fills: 原始成交记录列表

    Returns:
        完整交易列表
    """
    # ... 保持原有实现不变 ...
```

**Step 2: 编写新的pair_fills_into_trades方法**

在`pair_fills_into_trades_v1()`之后添加新方法:

```python
async def pair_fills_into_trades(
    self,
    fills: List[dict],
    current_positions: Optional[Dict[str, dict]] = None
) -> List[dict]:
    """配对开仓和平仓成交记录(v2 - 时间窗口聚合算法)。

    Args:
        fills: 原始成交记录列表
        current_positions: 当前持仓状态 {symbol: position_info}

    Returns:
        完整交易列表
    """
    if current_positions is None:
        self.logger.warning("未提供current_positions,使用空字典(可能导致未平仓周期被错误处理)")
        current_positions = {}

    # 使用PositionCycleBuilder构建周期
    builder = PositionCycleBuilder()
    cycles = await builder.build_cycles(fills, current_positions)

    # 转换为Trade字典格式
    trades = [cycle.to_trade_dict() for cycle in cycles]

    self.logger.info(f"配对完成(v2): {len(trades)} 条完整交易")
    return trades
```

**Step 3: 运行测试验证向后兼容**

```bash
python -c "
from app.services.trade_pairing import TradePairingEngine
engine = TradePairingEngine()
print('TradePairingEngine imported and instantiated')
print('Available methods:', [m for m in dir(engine) if not m.startswith('_')])
"
```

**Step 4: 提交**

```bash
git add app/services/trade_pairing.py
git commit -m "refactor(trade_pairing): replace FIFO with time-window aggregation algorithm"
```

---

## Task 5: 修改sync_hyperliquid_trades_task增加获取当前持仓

**Files:**
- Modify: `app/tasks/trade_sync_task.py:56-150` (sync_hyperliquid_trades_task函数)

**Step 1: 阅读现有实现**

Read: `app/tasks/trade_sync_task.py:56-150`
理解现有流程和错误处理模式。

**Step 2: 修改sync_hyperliquid_trades_task函数**

在配对交易之前添加获取当前持仓的代码:

```python
async def sync_hyperliquid_trades_task(
    user_id: str,
    trader_id: str,
    private_key: str,
    testnet: bool = False
) -> Dict:
    """定时同步 Hyperliquid 交易数据。

    流程:
    1. 获取 user_fills() 数据
    2. 获取当前持仓状态 (新增)
    3. 配对开仓和平仓
    4. 过滤未平仓数据(只保留 exit_price != None)
    5. 批量写入数据库(自动去重)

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
        from hyperliquid.info import Info
        from eth_account import Account

        info = Info(None, skip_ws=True)
        account = Account.from_key(private_key)
        address = account.address

        fills = await fetch_fills_from_hyperliquid(address, private_key, testnet)

        if not fills:
            logger.warning("未获取到成交数据,跳过同步")
            return {"new": 0, "updated": 0, "skipped": 0, "total": 0}

        # 2. 获取当前持仓状态 (新增)
        try:
            from app.exchanges.hyperliquid_sdk import HyperliquidSDK

            sdk = HyperliquidSDK({
                "private_key": private_key,
                "testnet": testnet
            })
            await sdk.connect()

            current_positions = await sdk.get_open_positions_symbols()
            logger.info(f"当前持仓: {list(current_positions.keys())}")

            await sdk.disconnect()

        except Exception as e:
            logger.error(f"获取当前持仓失败: {e}")
            # 降级策略: 使用空字典(保守,可能导致未平仓周期不被处理)
            current_positions = {}

        # 3. 配对交易 (修改: 传递current_positions)
        engine = TradePairingEngine()
        all_trades = await engine.pair_fills_into_trades(fills, current_positions)

        logger.info(f"配对完成: {len(all_trades)} 条完整交易")

        # 4. 过滤未平仓数据(关键!只保留已平仓的交易)
        completed_trades = [
            trade for trade in all_trades
            if trade.get('exit_price') is not None
        ]

        skipped_count = len(all_trades) - len(completed_trades)
        logger.info(f"过滤未平仓: {len(all_trades)} → {len(completed_trades)} (跳过 {skipped_count} 条)")

        if not completed_trades:
            logger.info("没有已平仓的交易,跳过数据库写入")
            return {"new": 0, "updated": 0, "skipped": skipped_count, "total": len(all_trades)}

        # 5. 批量写入数据库
        async with async_session_maker() as db:
            try:
                result = await bulk_upsert_trades(
                    db,
                    completed_trades,
                    user_id,
                    trader_id
                )
                await db.commit()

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
```

**Step 3: 运行测试验证语法正确**

```bash
python -m py_compile app/tasks/trade_sync_task.py
```

**Step 4: 提交**

```bash
git add app/tasks/trade_sync_task.py
git commit -m "feat(trade_sync): fetch current positions for cycle detection"
```

---

## Task 6: 新增完整历史同步API端点

**Files:**
- Modify: `app/api/trades.py:228之后` (在现有sync/status端点之后)

**Step 1: 编写完整历史同步任务函数**

在`trade_sync_task.py`中添加:

```python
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
```

**Step 2: 添加API端点**

在`trades.py`中添加:

```python
@router.post("/sync/full-history")
async def sync_full_history(
    trader_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """同步完整历史数据(用于迁移)。

    清空该trader的所有历史记录并重新获取全部历史数据。

    警告: 此操作会删除现有历史记录!
    """
    from sqlalchemy import delete
    from app.tasks.trade_sync_task import sync_hyperliquid_trades_task_with_full_history

    # 1. 获取 Hyperliquid 配置
    config = await get_hyperliquid_config_for_user(db, current_user.id)
    if not config:
        raise HTTPException(
            status_code=400,
            detail="未配置 Hyperliquid 交易所,请在设置页面添加"
        )

    # 2. 清空现有历史记录
    try:
        from app.models.database import Trade

        await db.execute(
            delete(Trade).where(
                Trade.user_id == current_user.id,
                Trade.trader_id == trader_id
            )
        )
        await db.commit()
        logger.info(f"已清空用户 {current_user.id} trader {trader_id} 的历史记录")
    except Exception as e:
        await db.rollback()
        logger.error(f"清空历史记录失败: {e}")
        raise HTTPException(status_code=500, detail=f"清空历史记录失败: {str(e)}")

    # 3. 同步完整历史
    try:
        result = await sync_hyperliquid_trades_task_with_full_history(
            user_id=current_user.id,
            trader_id=trader_id,
            private_key=config["private_key"],
            testnet=config["testnet"]
        )

        return APIResponse(
            success=True,
            message=f"完整历史同步完成: 新增 {result['new']} 条",
            data=result
        )
    except Exception as e:
        logger.error(f"完整历史同步失败: {e}")
        raise HTTPException(status_code=500, detail=f"同步失败: {str(e)}")
```

**Step 3: 运行测试验证API文档**

```bash
# 启动服务
python -c "
from app.api.trades import router
print('Routes:')
for route in router.routes:
    print(f'  {route.path} [{route.methods}]')
"
```

**Step 4: 提交**

```bash
git add app/api/trades.py app/tasks/trade_sync_task.py
git commit -m "feat(trades): add full-history sync endpoint for data migration"
```

---

## Task 7: 创建历史数据迁移脚本

**Files:**
- Create: `scripts/migrate_historical_trades.py`

**Step 1: 创建迁移脚本**

```python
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
```

**Step 2: 添加执行权限**

```bash
chmod +x scripts/migrate_historical_trades.py
```

**Step 3: 测试脚本帮助信息**

```bash
python scripts/migrate_historical_trades.py
```

**Step 4: 提交**

```bash
git add scripts/migrate_historical_trades.py
git commit -m "feat(migration): add historical trade data migration script"
```

---

## Task 8: 编写单元测试

**Files:**
- Create: `tests/test_trade_pairing.py`

**Step 1: 编写测试文件**

```python
"""测试交易配对引擎(时间窗口聚合算法)。"""

import pytest
from datetime import datetime
from app.services.trade_pairing import PositionCycle, PositionCycleBuilder


# ============================================================================
# PositionCycle 测试
# ============================================================================

class TestPositionCycle:
    """测试PositionCycle数据类。"""

    def test_calculate_aggregated_values_simple(self):
        """测试简单场景: 单笔开仓+单笔平仓。"""
        now = int(datetime.now().timestamp() * 1000)

        cycle = PositionCycle(
            symbol="BTC",
            side="long",
            entries=[
                {"coin": "BTC", "px": "50000", "sz": "0.5", "time": now, "fee": "-10"}
            ],
            exits=[
                {"coin": "BTC", "px": "51000", "sz": "-0.5", "time": now + 3600000, "closedPnl": "500", "fee": "-10"}
            ]
        )

        cycle.calculate_aggregated_values()

        assert cycle.total_quantity == 0.5
        assert cycle.entry_price == 50000.0
        assert cycle.exit_price == 51000.0
        assert cycle.pnl == 500.0
        assert cycle.commission == 20.0

    def test_calculate_aggregated_values_multiple_entries(self):
        """测试多次加仓: 加权平均价格计算。"""
        now = int(datetime.now().timestamp() * 1000)

        cycle = PositionCycle(
            symbol="BTC",
            side="long",
            entries=[
                {"coin": "BTC", "px": "50000", "sz": "0.5", "time": now, "fee": "-10"},
                {"coin": "BTC", "px": "51000", "sz": "0.3", "time": now + 1000, "fee": "-6"},
            ],
            exits=[
                {"coin": "BTC", "px": "52000", "sz": "-0.8", "time": now + 3600000, "closedPnl": "1600", "fee": "-16"}
            ]
        )

        cycle.calculate_aggregated_values()

        # 加权平均 = (50000*0.5 + 51000*0.3) / 0.8 = 50375
        assert cycle.total_quantity == 0.8
        assert cycle.entry_price == pytest.approx(50375.0, rel=1e-3)
        assert cycle.exit_price == 52000.0
        assert cycle.pnl == 1600.0

    def test_calculate_aggregated_values_empty_entries_raises(self):
        """测试空entries应抛出异常。"""
        cycle = PositionCycle(
            symbol="BTC",
            side="long",
            entries=[],
            exits=[]
        )

        with pytest.raises(ValueError, match="entries不能为空"):
            cycle.calculate_aggregated_values()


# ============================================================================
# PositionCycleBuilder 测试
# ============================================================================

class TestPositionCycleBuilder:
    """测试PositionCycleBuilder类。"""

    @pytest.mark.asyncio
    async def test_multiple_entries_one_exit(self):
        """测试多次加仓后一次平仓(核心场景)。"""
        now = int(datetime.now().timestamp() * 1000)

        fills = [
            {"coin": "BTC", "dir": "Long", "sz": "0.5", "px": "50000", "time": now, "oid": "1"},
            {"coin": "BTC", "dir": "Long", "sz": "0.3", "px": "51000", "time": now + 1000, "oid": "2"},
            {"coin": "BTC", "closedPnl": "1600", "sz": "-0.8", "px": "52000", "time": now + 3600000, "dir": "Close", "oid": "3"}
        ]

        current_positions = {}  # BTC已不在持仓中

        builder = PositionCycleBuilder()
        cycles = await builder.build_cycles(fills, current_positions)

        assert len(cycles) == 1
        assert cycles[0].symbol == "BTC"
        assert cycles[0].side == "long"
        assert cycles[0].total_quantity == 0.8
        assert cycles[0].entry_price == pytest.approx(50375.0, rel=1e-3)

    @pytest.mark.asyncio
    async def test_position_still_open_skipped(self):
        """测试仍在持仓中的周期不返回。"""
        now = int(datetime.now().timestamp() * 1000)

        fills = [
            {"coin": "BTC", "dir": "Long", "sz": "0.5", "px": "50000", "time": now, "oid": "1"},
        ]

        current_positions = {"BTC": {"szi": "0.5"}}  # BTC仍在持仓中

        builder = PositionCycleBuilder()
        cycles = await builder.build_cycles(fills, current_positions)

        assert len(cycles) == 0  # 未完成周期不返回

    @pytest.mark.asyncio
    async def test_multiple_symbols(self):
        """测试多个币种独立处理。"""
        now = int(datetime.now().timestamp() * 1000)

        fills = [
            {"coin": "BTC", "dir": "Long", "sz": "0.5", "px": "50000", "time": now, "oid": "1"},
            {"coin": "ETH", "dir": "Long", "sz": "10", "px": "3000", "time": now, "oid": "2"},
            {"coin": "BTC", "closedPnl": "500", "sz": "-0.5", "px": "51000", "time": now + 3600000, "dir": "Close", "oid": "3"},
            {"coin": "ETH", "closedPnl": "100", "sz": "-10", "px": "3100", "time": now + 3600000, "dir": "Close", "oid": "4"},
        ]

        current_positions = {}  # 都已平仓

        builder = PositionCycleBuilder()
        cycles = await builder.build_cycles(fills, current_positions)

        assert len(cycles) == 2
        symbols = {c.symbol for c in cycles}
        assert symbols == {"BTC", "ETH"}

    @pytest.mark.asyncio
    async def test_orphan_close_skipped(self):
        """测试开头孤立的平仓被跳过。"""
        now = int(datetime.now().timestamp() * 1000)

        fills = [
            {"coin": "BTC", "closedPnl": "500", "sz": "-0.5", "px": "51000", "time": now, "dir": "Close", "oid": "1"},
            {"coin": "BTC", "dir": "Long", "sz": "0.5", "px": "50000", "time": now + 1000, "oid": "2"},
        ]

        current_positions = {"BTC": {"szi": "0.5"}}  # 仍在持仓中

        builder = PositionCycleBuilder()
        cycles = await builder.build_cycles(fills, current_positions)

        assert len(cycles) == 0  # 开头的平仓被跳过,后续周期未完成


# ============================================================================
# 集成测试
# ============================================================================

class TestTradePairingIntegration:
    """测试TradePairingEngine集成。"""

    @pytest.mark.asyncio
    async def test_engine_v2_with_current_positions(self):
        """测试新算法引擎集成。"""
        from app.services.trade_pairing import TradePairingEngine

        now = int(datetime.now().timestamp() * 1000)

        fills = [
            {"coin": "BTC", "dir": "Long", "sz": "0.3", "px": "50000", "time": now, "oid": "1", "fee": "-6"},
            {"coin": "BTC", "dir": "Long", "sz": "0.2", "px": "51000", "time": now + 1000, "oid": "2", "fee": "-4"},
            {"coin": "BTC", "closedPnl": "1600", "sz": "-0.5", "px": "52000", "time": now + 3600000, "dir": "Close", "oid": "3", "fee": "-10"},
        ]

        current_positions = {}  # BTC已平仓

        engine = TradePairingEngine()
        trades = await engine.pair_fills_into_trades(fills, current_positions)

        assert len(trades) == 1
        assert trades[0]['symbol'] == 'BTC'
        assert trades[0]['quantity'] == 0.5
        assert trades[0]['entry_price'] == pytest.approx(50400.0, rel=1e-2)
```

**Step 2: 运行测试**

```bash
# 运行测试
pytest tests/test_trade_pairing.py -v

# 预期结果: 全部通过
```

**Step 3: 提交**

```bash
git add tests/test_trade_pairing.py
git commit -m "test(trade_pairing): add comprehensive unit tests for time-window aggregation"
```

---

## Task 9: 端到端集成测试

**Files:**
- Manual testing required

**Step 1: 准备测试环境**

```bash
# 确保使用测试网
export HYPERLIQUID_TESTNET=true

# 启动后端
uvicorn app.main:app --reload --port 8000
```

**Step 2: 测试场景1: 简单开平仓**

```
1. 在Hyperliquid测试网手动执行:
   - 开仓 BTC 0.5
   - 平仓 BTC 0.5

2. 触发同步:
   curl -X POST http://localhost:8000/api/trades/sync/trigger?trader_id=<your_trader_id> \
     -H "Authorization: Bearer <your_token>"

3. 检查结果:
   curl http://localhost:8000/api/trades/history/<your_trader_id>?time_range=7d \
     -H "Authorization: Bearer <your_token>"

4. 验证:
   - 返回1条记录
   - 数量 = 0.5
   - entry_time和exit_time正确
```

**Step 3: 测试场景2: 加仓场景**

```
1. 在Hyperliquid测试网手动执行:
   - 开仓 BTC 0.3
   - 加仓 BTC 0.2
   - 平仓 BTC 0.5

2. 触发同步并验证:
   - 返回1条聚合记录
   - 数量 = 0.5
   - entry_price = 加权平均 (0.3*price1 + 0.2*price2) / 0.5
```

**Step 4: 测试场景3: 历史数据迁移**

```bash
# 1. 备份现有数据(可选)
python -c "
from app.database import async_session_maker
from app.services.crud import backup_trades_table
asyncio.run(backup_trades_table())
"

# 2. 执行迁移
python scripts/migrate_historical_trades.py <user_id> <trader_id>

# 3. 验证数据
curl http://localhost:8000/api/trades/history/<your_trader_id>?time_range=all \
  -H "Authorization: Bearer <your_token>"
```

**Step 5: 提交**

```bash
git add docs/plans/2025-02-20-trade-pairing-refactor.md
git commit -m "docs(trade_pairing): complete implementation plan with integration tests"
```

---

## 验证清单

完成所有任务后,验证以下项目:

- [ ] 所有单元测试通过 (`pytest tests/test_trade_pairing.py -v`)
- [ ] 代码格式化检查 (`black app/services/trade_pairing.py`)
- [ ] 类型检查通过 (`mypy app/services/trade_pairing.py`)
- [ ] API文档正确显示 (访问 http://localhost:8000/docs)
- [ ] 手动测试场景1通过 (简单开平仓)
- [ ] 手动测试场景2通过 (加仓聚合)
- [ ] 历史数据迁移成功
- [ ] 前端历史仓位页面正确显示聚合数据

---

## 回滚方案

如果出现问题需要回滚:

```bash
# 1. 代码回滚到实现前
git reset --hard <commit_before_implementation>

# 2. 数据回滚(如果已执行迁移)
psql $DATABASE_URL -c "DELETE FROM trades WHERE created_at > '2025-02-20 00:00:00';"

# 3. 重启服务
uvicorn app.main:app --reload
```

---

## 最终提交

```bash
# 合并所有feature commits
git rebase -i HEAD~9

# 创建合并commit
git commit -m "feat(trade_pairing): implement time-window aggregation algorithm

- Add PositionCycle dataclass for aggregated position tracking
- Add PositionCycleBuilder with time-window algorithm
- Replace FIFO with cycle-based pairing in TradePairingEngine
- Fetch current positions for cycle completion detection
- Add full-history sync endpoint for data migration
- Add migration script for historical data
- Add comprehensive unit tests

Fixes #issue_number

Co-Authored-By: Claude Sonnet 4.6 <noreply@anthropic.com>"
```

---

**计划完成时间估计**: 4-6小时

**依赖项**:
- pytest-asyncio已安装
- Hyperliquid测试网账户
- 有效的API私钥

**参考文档**:
- 设计文档: `C:\Users\18337\.claude\plans\ethereal-snuggling-dragon.md`
- Hyperliquid API文档: https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/info-endpoint
