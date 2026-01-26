# 持仓状态追踪与被动成交检测系统 - 设计文档

## 1. 概述

### 1.1 背景

AI交易系统引入了分级止损机制后，仓位可能在交易所侧被止损单触发成交，导致持仓状态在系统不知情的情况下发生变化。为了：
- 及时发现止损/止盈触发
- 准确记录交易历史
- 计算真实的夏普比率
- 为AI决策提供历史表现数据

需要设计一个完整的持仓状态追踪与被动成交检测系统。

### 1.2 目标

1. **被动成交检测**：自动检测止损、止盈、强平等被动平仓事件
2. **交易历史记录**：持久化存储每笔交易的完整信息
3. **性能分析**：计算真实的夏普比率、最大回撤等指标
4. **AI决策增强**：将历史表现数据提供给AI，优化策略

### 1.3 设计原则

- **数据一致性**：数据库记录与实际持仓状态保持同步
- **高性能**：定时任务频率合理，不影响交易决策
- **容错性**：网络异常、API限制等情况下的错误处理
- **可扩展性**：易于添加新的监控指标和检测规则

## 2. 系统架构

### 2.1 架构图

```
┌─────────────────────────────────────────────────────────────┐
│                         Trader                               │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐      │
│  │ Position     │  │ Order        │  │ Performance  │      │
│  │ Monitor      │  │ Manager      │  │ Analyzer     │      │
│  └──────────────┘  └──────────────┘  └──────────────┘      │
└─────────────────────────────────────────────────────────────┘
         │                    │                    │
         ▼                    ▼                    ▼
┌─────────────────┐  ┌─────────────────┐  ┌─────────────────┐
│  持仓快照比较    │  │  订单状态查询   │  │  性能指标计算   │
│  检测持仓变化    │  │  跟踪订单生命周期│  │  夏普比率等     │
└─────────────────┘  └─────────────────┘  └─────────────────┘
         │                    │                    │
         ▼                    ▼                    ▼
┌─────────────────────────────────────────────────────────────┐
│                      Database (SQLite/PostgreSQL)            │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐      │
│  │ Trades       │  │ Orders       │  │ Decisions    │      │
│  │ 交易记录     │  │ 订单记录     │  │ 决策记录     │      │
│  └──────────────┘  └──────────────┘  └──────────────┘      │
└─────────────────────────────────────────────────────────────┘
         │
         ▼
┌─────────────────────────────────────────────────────────────┐
│                    Decision Engine                           │
│  接收性能指标数据，优化交易决策                              │
└─────────────────────────────────────────────────────────────┘
```

### 2.2 数据流

```
交易周期（3分钟）
    │
    ├─> 获取持仓状态
    │   └─> 更新持仓快照
    │
    ├─> AI决策
    │   └─> 获取性能指标（夏普比率等）
    │
    └─> 执行交易
        ├─> 创建Order记录
        └─> 创建/更新Trade记录

持仓监控任务（1分钟）
    │
    ├─> 获取当前持仓
    │
    ├─> 比较持仓快照
    │   ├─> 检测新开仓
    │   ├─> 检测平仓
    │   └─> 检测数量变化
    │
    ├─> 检查挂单状态
    │   └─> 更新订单状态
    │
    └─> 处理被动平仓
        └─> 更新Trade记录（exit_price, pnl等）
```

## 3. 数据库设计

### 3.1 Trade表（交易记录）

**用途**：存储每笔完整的交易记录，用于计算性能指标

```sql
CREATE TABLE trades (
    id VARCHAR(36) PRIMARY KEY,
    trader_id VARCHAR(36) NOT NULL,
    user_id VARCHAR(36) NOT NULL,

    -- 交易基本信息
    symbol VARCHAR(50) NOT NULL,
    side VARCHAR(10) NOT NULL,  -- 'long' or 'short'

    -- 开仓信息
    entry_price FLOAT NOT NULL,
    entry_time DATETIME NOT NULL,
    quantity FLOAT NOT NULL,
    leverage INT NOT NULL,

    -- 平仓信息
    exit_price FLOAT,  -- NULL表示持仓中
    exit_time DATETIME,
    exit_reason VARCHAR(50),  -- 'manual', 'stop_loss', 'take_profit', 'liquidation'

    -- 盈亏信息
    pnl FLOAT,
    pnl_pct FLOAT,
    commission FLOAT DEFAULT 0,

    -- 止损/止盈设置
    stop_loss_price FLOAT,
    take_profit_price FLOAT,

    -- 时间戳
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,

    FOREIGN KEY (trader_id) REFERENCES traders(id),
    FOREIGN KEY (user_id) REFERENCES users(id)
);

-- 索引
CREATE INDEX idx_trade_trader ON trades(trader_id);
CREATE INDEX idx_trade_symbol ON trades(symbol);
CREATE INDEX idx_trade_status ON trades(exit_time);  -- NULL表示持仓中
```

**关键字段说明**：
- `exit_price IS NULL`：表示当前持仓中
- `exit_reason`：记录平仓原因，便于分析
- `pnl_pct`：盈亏百分比，用于计算夏普比率

### 3.2 Order表（订单记录）

**用途**：跟踪所有订单状态，检测被动成交事件

```sql
CREATE TABLE orders (
    id VARCHAR(36) PRIMARY KEY,
    trader_id VARCHAR(36) NOT NULL,
    user_id VARCHAR(36) NOT NULL,
    trade_id VARCHAR(36),  -- 关联的交易

    -- 订单基本信息
    exchange_order_id VARCHAR(100),
    symbol VARCHAR(50) NOT NULL,
    side VARCHAR(10) NOT NULL,  -- 'BUY' or 'SELL'
    order_type VARCHAR(20) NOT NULL,  -- 'MARKET', 'LIMIT', 'STOP_MARKET', 'STOP_LIMIT'

    -- 订单价格和数量
    price FLOAT,  -- LIMIT订单价格
    stop_price FLOAT,  -- STOP订单触发价
    quantity FLOAT NOT NULL,
    filled_quantity FLOAT DEFAULT 0,
    avg_fill_price FLOAT,

    -- 订单状态
    status VARCHAR(20) NOT NULL DEFAULT 'open',  -- 'open', 'filled', 'partially_filled', 'canceled', 'failed', 'rejected'
    order_category VARCHAR(30) NOT NULL,  -- 'entry', 'exit', 'stop_loss', 'take_profit'

    -- 时间戳
    created_at DATETIME NOT NULL,
    filled_at DATETIME,
    canceled_at DATETIME,

    -- 错误信息
    error_message TEXT,

    FOREIGN KEY (trader_id) REFERENCES traders(id),
    FOREIGN KEY (user_id) REFERENCES users(id),
    FOREIGN KEY (trade_id) REFERENCES trades(id)
);

-- 索引
CREATE INDEX idx_order_trader ON orders(trader_id);
CREATE INDEX idx_order_status ON orders(status);
CREATE INDEX idx_order_exchange_id ON orders(exchange_order_id);
```

**关键字段说明**：
- `order_category`：区分订单类型（开仓/平仓/止损/止盈）
- `status`：订单状态，用于检测成交事件
- `exchange_order_id`：交易所订单ID，用于查询订单状态

## 4. 核心组件设计

### 4.1 PositionMonitor（持仓监控器）

**职责**：
- 维护持仓快照
- 比较持仓变化
- 检测被动成交

**接口**：

```python
class PositionMonitor:
    def __init__(self, trader_id: str):
        """初始化持仓监控器。"""

    async def check_position_changes(
        self,
        current_positions: List[PositionInfo]
    ) -> Dict[str, List]:
        """检查持仓变化。

        Returns:
            {
                "new_positions": [PositionInfo],      # 新开仓
                "closed_positions": [PositionSnapshot], # 已平仓
                "modified_positions": [{              # 数量变化
                    "previous": PositionSnapshot,
                    "current": PositionInfo,
                    "quantity_change": float
                }]
            }
        """
```

**实现逻辑**：
1. 将当前持仓转换为字典：`{symbol_side: position}`
2. 与上一次快照比较：
   - 新增的key → 新开仓
   - 消失的key → 平仓（可能是被动）
   - 存在的key → 比较数量变化
3. 更新快照

**检测被动成交**：
- 平仓事件 + 没有主动平仓指令 → 被动成交
- 进一步判断：
  - 当前价格接近止损价 → 止损触发
  - 当前价格接近强平价 → 强平
  - 当前价格接近止盈价 → 止盈触发

### 4.2 OrderManager（订单管理器）

**职责**：
- 创建订单记录
- 跟踪订单状态
- 检测订单成交

**接口**：

```python
class OrderManager:
    def __init__(self, trader_id: str, exchange: BaseExchange):
        """初始化订单管理器。"""

    async def create_order(
        self,
        db: AsyncSession,
        symbol: str,
        side: str,
        order_type: str,
        quantity: float,
        price: float = None,
        stop_price: float = None,
        order_category: str = "entry",
        trade_id: str = None
    ) -> Order:
        """创建订单并记录到数据库。"""

    async def check_order_status(
        self,
        db: AsyncSession,
        order: Order
    ):
        """检查订单状态并更新数据库。"""

    async def check_all_open_orders(
        self,
        db: AsyncSession
    ):
        """检查所有未完成订单。"""
```

**实现逻辑**：
1. **创建订单**：
   - 调用交易所API下单
   - 获取exchange_order_id
   - 创建数据库记录

2. **检查订单状态**：
   - 调用交易所API查询订单
   - 比较状态变化
   - 更新数据库记录
   - 如果订单成交，触发相应处理

3. **订单状态转换**：
   ```
   open → partially_filled → filled
     ↓
   canceled
     ↓
   failed / rejected
   ```

### 4.3 PerformanceAnalyzer集成

**职责**：
- 从数据库加载交易历史
- 计算性能指标
- 提供给AI决策引擎

**接口**：

```python
class PerformanceAnalyzer:
    def load_trades_from_db(
        self,
        db: AsyncSession,
        trader_id: str
    ):
        """从数据库加载交易历史。"""

    def calculate_metrics(
        self,
        account_equity: float,
        risk_free_rate: float = 0.02
    ) -> PerformanceMetrics:
        """计算性能指标。"""
```

**性能指标**：

| 指标 | 说明 | 计算公式 |
|------|------|----------|
| 总交易次数 | 完成的交易数量 | `count(trades where exit_price IS NOT NULL)` |
| 胜率 | 盈利交易占比 | `winning_trades / total_trades` |
| 夏普比率 | 风险调整后收益 | `(avg_return - risk_free_rate) / std_return * sqrt(252)` |
| 最大回撤 | 最大亏损幅度 | `max((peak - equity) / peak)` |
| 盈亏比 | 总盈利/总亏损 | `total_wins / total_losses` |
| 期望值 | 平均每笔交易盈亏 | `total_pnl / total_trades` |

## 5. Trader类集成

### 5.1 初始化

```python
class Trader:
    def __init__(self, config: TraderConfig):
        # ... 现有代码 ...

        # 新增组件
        self.position_monitor = PositionMonitor(trader_id=self.id)
        self.order_manager = None  # 在initialize中创建
        self.performance_analyzer = PerformanceAnalyzer()

    async def initialize(self):
        # ... 现有代码 ...

        # 创建订单管理器
        self.order_manager = OrderManager(
            trader_id=self.id,
            exchange=self.executor.exchange
        )

        # 从数据库加载历史交易
        await self._load_historical_trades()
```

### 5.2 交易执行

**开仓流程**：

```python
async def _execute_decision(self, decision, db: AsyncSession):
    if decision.action in ["open_long", "open_short"]:
        # 1. 下单
        order = await self.order_manager.create_order(
            db=db,
            symbol=decision.symbol,
            side=side,
            order_type="MARKET",
            quantity=quantity,
            order_category="entry"
        )

        # 2. 创建Trade记录
        trade = Trade(
            trader_id=self.id,
            user_id=self.user_id,
            symbol=decision.symbol,
            side=side,
            entry_price=execution_price,
            entry_time=datetime.utcnow(),
            quantity=quantity,
            leverage=decision.leverage,
            stop_loss_price=decision.stop_loss,
            take_profit_price=decision.take_profit
        )
        db.add(trade)
        await db.commit()

        # 3. 添加到PerformanceAnalyzer
        self.performance_analyzer.add_trade(perf_trade)

        # 4. 如果有止损，创建止损订单
        if decision.stop_loss:
            await self.order_manager.create_order(
                db=db,
                symbol=decision.symbol,
                side=exit_side,
                order_type="STOP_MARKET",
                stop_price=decision.stop_loss,
                quantity=quantity,
                order_category="stop_loss",
                trade_id=trade.id
            )
```

**平仓流程**：

```python
async def _execute_decision(self, decision, db: AsyncSession):
    if decision.action in ["close_long", "close_short"]:
        # 1. 下平仓单
        order = await self.order_manager.create_order(
            db=db,
            symbol=decision.symbol,
            side=exit_side,
            order_type="MARKET",
            quantity=position.quantity,
            order_category="exit"
        )

        # 2. 更新Trade记录
        trade.exit_price = execution_price
        trade.exit_time = datetime.utcnow()
        trade.exit_reason = "manual"
        trade.pnl = pnl
        trade.pnl_pct = pnl_pct
        await db.commit()
```

### 5.3 持仓监控任务

```python
async def _monitor_positions_and_orders(self, db: AsyncSession):
    """监控持仓和订单状态（定时任务）。"""

    # 1. 获取当前持仓
    positions = await self.executor.get_positions()

    # 2. 检测持仓变化
    changes = await self.position_monitor.check_position_changes(positions)

    # 3. 处理被动平仓
    for closed in changes["closed_positions"]:
        await self._handle_passive_closure(db, closed)

    # 4. 检查所有挂单状态
    if self.order_manager:
        await self.order_manager.check_all_open_orders(db)

async def _handle_passive_closure(self, db: AsyncSession, position: PositionSnapshot):
    """处理被动平仓事件。"""

    # 1. 查找对应的Trade记录
    trade = await db.execute(
        select(Trade).where(
            Trade.trader_id == self.id,
            Trade.symbol == position.symbol,
            Trade.side == position.side,
            Trade.exit_price.is_(None)
        )
    )
    trade = trade.scalars().first()

    if not trade:
        logger.warning(f"未找到对应的Trade记录: {position.symbol}")
        return

    # 2. 获取实际成交价格（从交易所API或订单历史）
    actual_exit_price = await self._get_actual_exit_price(
        symbol=position.symbol,
        exit_time=datetime.utcnow()
    )

    # 3. 计算盈亏
    pnl = self._calculate_pnl(trade, actual_exit_price)

    # 4. 判断平仓原因
    exit_reason = self._determine_exit_reason(
        trade=trade,
        exit_price=actual_exit_price
    )

    # 5. 更新Trade记录
    trade.exit_price = actual_exit_price
    trade.exit_time = datetime.utcnow()
    trade.exit_reason = exit_reason
    trade.pnl = pnl["pnl"]
    trade.pnl_pct = pnl["pnl_pct"]
    await db.commit()

    # 6. 添加到PerformanceAnalyzer
    perf_trade = PerfTrade(...)
    self.performance_analyzer.add_trade(perf_trade)

    # 7. 记录日志
    logger.warning(
        f"被动平仓已记录: {trade.symbol} {trade.side} "
        f"Reason: {exit_reason}, PnL: ${pnl['pnl']:.2f} ({pnl['pnl_pct']:.2f}%)"
    )

def _determine_exit_reason(self, trade: Trade, exit_price: float) -> str:
    """判断平仓原因。"""

    if trade.stop_loss_price and abs(exit_price - trade.stop_loss_price) / trade.stop_loss_price < 0.01:
        return "stop_loss"
    elif trade.take_profit_price and abs(exit_price - trade.take_profit_price) / trade.take_profit_price < 0.01:
        return "take_profit"
    else:
        # 从交易所获取订单历史，确认是否是强平
        return "liquidation"  # 或 "unknown"
```

### 5.4 性能指标获取

```python
async def get_performance_metrics(self) -> Dict:
    """获取性能指标。"""

    metrics = self.performance_analyzer.calculate_metrics(
        account_equity=self.config.initial_balance
    )

    return {
        "total_trades": metrics.total_trades,
        "win_rate": metrics.win_rate,
        "sharpe_ratio": metrics.sharpe_ratio,
        "max_drawdown_pct": metrics.max_drawdown_pct,
        "profit_factor": metrics.profit_factor,
        "expectancy": metrics.expectancy,
        "avg_win": metrics.avg_win,
        "avg_loss": metrics.avg_loss,
        "calmar_ratio": metrics.calmar_ratio,
    }
```

## 6. AI决策引擎集成

### 6.1 性能数据传入

```python
# 在trader.py的_collect_context中
async def _collect_context(self, db: AsyncSession) -> Dict:
    """收集决策上下文。"""

    # ... 现有代码 ...

    # 获取性能指标
    performance_metrics = await self.get_performance_metrics()

    return {
        "account": account_status,
        "positions": positions,
        "performance": performance_metrics,  # 新增
        # ...
    }

# 在decision_engine.py的build_system_prompt中
def build_system_prompt(
    self,
    account_equity: float,
    performance_metrics: Dict = None,
    ...
):
    """构建系统提示词。"""

    # 历史表现部分
    performance_section = ""
    if performance_metrics and performance_metrics.get("total_trades", 0) > 0:
        performance_section = f"""
## 历史交易表现

截至目前的历史交易统计：

- **总交易次数**: {performance_metrics['total_trades']}
- **胜率**: {performance_metrics['win_rate']:.1%}
- **夏普比率**: {performance_metrics['sharpe_ratio']:.3f}
- **最大回撤**: {performance_metrics['max_drawdown_pct']:.2f}%
- **盈亏比**: {performance_metrics['profit_factor']:.2f}
- **期望值**: ${performance_metrics['expectancy']:.2f}
- **平均盈利**: ${performance_metrics['avg_win']:.2f}
- **平均亏损**: ${performance_metrics['avg_loss']:.2f}

**目标**: 在控制风险的前提下，优化夏普比率（目标值 > 2.0）

**策略建议**:
- 当前夏普比率{("已达标" if performance_metrics['sharpe_ratio'] >= 2.0 else "未达标")}
- {"保持当前策略" if performance_metrics['sharpe_ratio'] >= 1.5 else "需要优化策略，降低风险"}
"""

    prompt = f"""{base_instruction}

{performance_section}

## 当前账户状态
...
"""
    return prompt
```

## 7. 定时任务设计

### 7.1 任务调度

**文件**：`app/tasks/scheduler.py`

```python
class TaskScheduler:
    def add_position_monitor_task(
        self,
        trader_id: str,
        trader_instance: Trader,
        interval_seconds: int = 60
    ) -> str:
        """添加持仓监控任务。"""

        async def position_monitor_task():
            """持仓监控任务。"""
            async for db in get_db():
                try:
                    await trader_instance._monitor_positions_and_orders(db)
                except Exception as e:
                    logger.error(f"持仓监控任务失败: {trader_id}, {e}")

        self.scheduler.add_job(
            position_monitor_task,
            trigger=IntervalTrigger(seconds=interval_seconds),
            id=f"position_monitor_{trader_id}",
            name=f"Position Monitor: {trader_id}",
            replace_existing=True
        )

        return f"position_monitor_{trader_id}"
```

### 7.2 任务生命周期

**启动**：
```python
# 在trader_manager.py的start_trader中
async def start_trader(self, trader_id: str):
    """启动交易器。"""

    # ... 启动交易器 ...

    # 添加持仓监控任务
    scheduler = get_task_scheduler()
    scheduler.add_position_monitor_task(
        trader_id=trader_id,
        trader_instance=trader,
        interval_seconds=60  # 1分钟
    )

    # 添加止损监控任务（已有）
    scheduler.add_stop_loss_monitor_task(
        trader_id=trader_id,
        exchange=trader.executor.exchange,
        interval_seconds=300  # 5分钟
    )
```

**停止**：
```python
async def stop_trader(self, trader_id: str):
    """停止交易器。"""

    # 移除持仓监控任务
    scheduler.remove_job(f"position_monitor_{trader_id}")

    # 移除止损监控任务
    scheduler.remove_job(f"stoploss_monitor_{trader_id}")
```

### 7.3 任务频率建议

| 任务 | 频率 | 说明 |
|------|------|------|
| 交易周期 | 180秒（3分钟） | AI决策频率 |
| 持仓监控 | 60秒（1分钟） | 检测被动成交 |
| 止损更新 | 300秒（5分钟） | 更新分级止损 |
| 订单状态检查 | 30秒（可选） | 实时跟踪订单 |

## 8. 配置参数

### 8.1 新增配置项

**文件**：`app/config.py`

```python
class Settings(BaseSettings):
    # ... 现有配置 ...

    # 持仓监控配置
    POSITION_MONITOR_INTERVAL_SECONDS: int = 60  # 持仓监控间隔（秒）
    POSITION_CHANGE_THRESHOLD: float = 0.001  # 持仓变化阈值（避免浮点误差）

    # 订单管理配置
    ORDER_CHECK_INTERVAL_SECONDS: int = 30  # 订单状态检查间隔（秒）
    ORDER_STATUS_AGE_SECONDS: int = 3600  # 订单记录保留时间（已完成订单）

    # 性能分析配置
    PERFORMANCE_RISK_FREE_RATE: float = 0.02  # 无风险利率（年化）
    PERFORMANCE_MIN_TRADES: int = 5  # 计算夏普比率所需的最少交易次数
```

### 8.2 环境变量

**文件**：`.env`

```bash
# 持仓监控配置
POSITION_MONITOR_INTERVAL_SECONDS=60
ORDER_CHECK_INTERVAL_SECONDS=30

# 性能分析配置
PERFORMANCE_RISK_FREE_RATE=0.02
PERFORMANCE_MIN_TRADES=5
```

## 9. 测试策略

### 9.1 单元测试

**PositionMonitor测试**：

```python
# tests/test_position_monitor.py
async def test_detect_new_position():
    """测试检测新开仓。"""
    monitor = PositionMonitor(trader_id="test")

    # 第一次获取持仓（空）
    changes1 = await monitor.check_position_changes([])
    assert len(changes1["new_positions"]) == 0

    # 第二次获取持仓（有新仓位）
    positions = [PositionInfo(
        symbol="BTCUSDT",
        side="long",
        position_amt=0.5,
        entry_price=50000,
        ...
    )]
    changes2 = await monitor.check_position_changes(positions)
    assert len(changes2["new_positions"]) == 1
    assert changes2["new_positions"][0].symbol == "BTCUSDT"

async def test_detect_closed_position():
    """测试检测平仓。"""
    monitor = PositionMonitor(trader_id="test")

    # 第一次有仓位
    positions1 = [PositionInfo(...)]
    await monitor.check_position_changes(positions1)

    # 第二次仓位消失
    positions2 = []
    changes = await monitor.check_position_changes(positions2)

    assert len(changes["closed_positions"]) == 1
```

**OrderManager测试**：

```python
# tests/test_order_manager.py
async def test_create_order():
    """测试创建订单。"""
    manager = OrderManager(trader_id="test", exchange=mock_exchange)

    order = await manager.create_order(
        db=db,
        symbol="BTCUSDT",
        side="BUY",
        order_type="MARKET",
        quantity=0.5,
        order_category="entry"
    )

    assert order.symbol == "BTCUSDT"
    assert order.status == "filled"  # 市价单立即成交
    assert order.filled_quantity == 0.5
```

### 9.2 集成测试

**被动成交检测测试**：

```python
# tests/test_passive_closure_integration.py
async def test_stop_loss_trigger_detection():
    """测试止损触发检测。"""

    # 1. 创建交易器并开仓
    trader = await create_test_trader()
    await trader.execute_cycle()

    # 2. 模拟止损触发（手动修改数据库）
    # 在exchange中模拟止损成交

    # 3. 执行持仓监控任务
    await trader._monitor_positions_and_orders(db)

    # 4. 验证Trade记录已更新
    trades = await db.execute(select(Trade).where(Trade.symbol == "BTCUSDT"))
    trade = trades.scalars().first()

    assert trade.exit_price is not None
    assert trade.exit_reason == "stop_loss"
    assert trade.pnl is not None
```

### 9.3 回测验证

**性能指标计算验证**：

```python
# tests/test_performance_calculation.py
async def test_sharpe_ratio_calculation():
    """测试夏普比率计算。"""

    # 1. 创建模拟交易历史
    trades = [
        Trade(..., pnl=100, pnl_pct=2.0),
        Trade(..., pnl=-50, pnl_pct=-1.0),
        Trade(..., pnl=150, pnl_pct=3.0),
        Trade(..., pnl=-30, pnl_pct=-0.6),
        Trade(..., pnl=200, pnl_pct=4.0),
    ]

    # 2. 计算性能指标
    analyzer = PerformanceAnalyzer()
    for trade in trades:
        analyzer.add_trade(trade)

    metrics = analyzer.calculate_metrics(account_equity=10000)

    # 3. 验证计算结果
    assert metrics.total_trades == 5
    assert metrics.win_rate == 0.6  # 3胜2负
    assert metrics.total_pnl == 370  # 100-50+150-30+200

    # 手动计算夏普比率验证
    # ...
```

## 10. 部署与运维

### 10.1 数据库迁移

```bash
# 1. 生成迁移脚本
alembic revision --autogenerate -m "Add trades and orders tables"

# 2. 检查生成的脚本
# alembic/versions/xxx_add_trades_and_orders_tables.py

# 3. 执行迁移
alembic upgrade head

# 4. 验证表结构
sqlite3 data/trading.db ".schema trades"
sqlite3 data/trading.db ".schema orders"
```

### 10.2 监控指标

**系统监控**：

```python
# 在定时任务中添加监控日志
logger.info(
    f"持仓监控任务完成: trader_id={trader_id}, "
    f"new_positions={len(changes['new_positions'])}, "
    f"closed_positions={len(changes['closed_positions'])}, "
    f"open_orders={order_count}"
)
```

**告警规则**：

```python
# 如果检测到异常情况，发送告警
if len(changes["closed_positions"]) > 5:
    logger.error(f"异常：检测到大量平仓事件: {len(changes['closed_positions'])}")
    # 发送钉钉/企业微信通知
```

### 10.3 数据备份

```python
# 定期备份交易历史
async def backup_trade_history(trader_id: str):
    """备份交易历史到CSV。"""

    trades = await db.execute(
        select(Trade).where(Trade.trader_id == trader_id)
    )

    # 导出到CSV
    df = pd.DataFrame([t.__dict__ for t in trades.scalars().all()])
    df.to_csv(f"backups/trades_{trader_id}_{datetime.now():%Y%m%d}.csv")
```

## 11. 性能优化

### 11.1 数据库优化

**索引**：
```sql
-- 查询优化
CREATE INDEX idx_trade_trader_exit ON trades(trader_id, exit_time);
CREATE INDEX idx_order_trader_status ON orders(trader_id, status);
```

**批量查询**：
```python
# 批量加载交易历史，而不是逐条查询
trades = await db.execute(
    select(Trade).where(
        Trade.trader_id == self.id,
        Trade.exit_price.isnot(None)
    ).order_by(Trade.exit_time.desc())
)
```

### 11.2 任务优化

**异步并发**：
```python
# 并发检查多个订单
import asyncio

tasks = [
    self.check_order_status(db, order)
    for order in open_orders
]
await asyncio.gather(*tasks)
```

**缓存机制**：
```python
# 缓存性能指标，避免重复计算
@lru_cache(maxsize=128)
def get_cached_metrics(self, trader_id: str, timestamp: int):
    """使用时间戳作为缓存键。"""
    return self.performance_analyzer.calculate_metrics(...)
```

## 12. 风险管理

### 12.1 异常处理

**网络异常**：
```python
try:
    positions = await self.executor.get_positions()
except Exception as e:
    logger.error(f"获取持仓失败: {e}")
    # 使用上一次的持仓快照
    return self.previous_positions
```

**API限频**：
```python
# 添加速率限制
from asyncio import Semaphore

rate_limiter = Semaphore(10)  # 最多10个并发请求

async def get_with_rate_limit(self, url):
    async with rate_limiter:
        return await self.exchange.get_positions()
```

### 12.2 数据一致性

**事务管理**：
```python
async def _handle_passive_closure(self, db: AsyncSession, position):
    """处理被动平仓（带事务）。"""

    try:
        # 开始事务
        async with db.begin():
            # 更新Trade记录
            # 添加到PerformanceAnalyzer
            # ...

        # 事务成功提交
    except Exception as e:
        logger.error(f"处理被动平仓失败: {e}")
        # 事务自动回滚
```

**数据校验**：
```python
# 验证Trade记录完整性
if trade.exit_price and not trade.exit_time:
    logger.error(f"Trade记录异常: exit_price存在但exit_time为空, trade_id={trade.id}")
    # 修复数据
```

## 13. 未来扩展

### 13.1 高级功能

1. **机器学习预测**：
   - 基于历史数据预测最优止损点
   - 使用强化学习优化交易策略

2. **多交易器比较**：
   - 比较不同AI模型的性能
   - A/B测试交易策略

3. **实时告警**：
   - 钉钉/企业微信/邮件通知
   - 异常事件实时推送

4. **可视化仪表板**：
   - 实时持仓监控
   - 性能指标图表
   - 收益曲线展示

### 13.2 数据分析

**交易报告**：
```python
async def generate_trading_report(trader_id: str, period: str):
    """生成交易报告。"""

    # 查询指定时间段的交易
    trades = await db.execute(
        select(Trade).where(
            Trade.trader_id == trader_id,
            Trade.exit_time >= start_date,
            Trade.exit_time <= end_date
        )
    )

    # 生成报告
    report = {
        "period": period,
        "total_trades": len(trades),
        "best_trade": max(trades, key=lambda t: t.pnl),
        "worst_trade": min(trades, key=lambda t: t.pnl),
        # ...
    }

    return report
```

## 14. 总结

本设计文档描述了一个完整的持仓状态追踪与被动成交检测系统，包括：

1. **数据库设计**：Trade和Order表，持久化交易历史
2. **核心组件**：PositionMonitor、OrderManager、PerformanceAnalyzer
3. **Trader集成**：完整的开仓/平仓/监控流程
4. **AI决策增强**：提供历史表现数据
5. **定时任务**：持仓监控、订单状态检查
6. **测试策略**：单元测试、集成测试、回测验证

**预期效果**：
- ✅ 自动检测止损/止盈触发
- ✅ 完整的交易历史记录
- ✅ 真实的夏普比率计算
- ✅ AI决策基于历史表现优化

**下一步**：
1. 实施数据库迁移
2. 实现核心组件
3. 集成到Trader类
4. 编写测试用例
5. 部署到生产环境
