# 持仓状态追踪系统 - 实施进度报告

## 已完成的工作 ✅

### 1. 数据库模型（100%完成）

**文件**: [app/models/database.py](app/models/database.py)

- ✅ **Trade表**（交易记录）
  - 基本信息：symbol, side, entry_price, exit_price
  - 开仓信息：entry_time, quantity, leverage
  - 平仓信息：exit_time, exit_reason (manual/stop_loss/take_profit/liquidation)
  - 盈亏信息：pnl, pnl_pct, commission
  - 止损/止盈：stop_loss_price, take_profit_price
  - 索引优化：trader_id, user_id, symbol, exit_time

- ✅ **Order表**（订单跟踪）
  - 订单基本信息：exchange_order_id, symbol, side, order_type
  - 价格和数量：price, stop_price, quantity, filled_quantity, avg_fill_price
  - 订单状态：status (open/filled/partially_filled/canceled/failed/rejected)
  - 订单分类：order_category (entry/exit/stop_loss/take_profit)
  - 时间戳：created_at, filled_at, canceled_at
  - 外键关系：trader_id, user_id, trade_id

### 2. 数据库迁移（100%完成）

**文件**: [migrations/versions/f81011bc3081_add_trades_and_orders_tables.py](migrations/versions/f81011bc3081_add_trades_and_orders_tables.py)

- ✅ 生成Alembic迁移脚本
- ✅ 成功应用到 `ai_trader.db` 数据库
- ✅ 验证表结构正确创建
- ✅ 包含完整的upgrade和downgrade逻辑

### 3. PositionMonitor类（100%完成）

**文件**: [app/core/position_monitor.py](app/core/position_monitor.py)

**功能**:
- ✅ 持仓快照管理（PositionSnapshot）
- ✅ 持仓变化检测：
  - 新开仓检测
  - 平仓检测（可能被动）
  - 数量变化检测
- ✅ 浮点数阈值处理（避免精度误差）
- ✅ 完整的日志记录

**关键方法**:
```python
async def check_position_changes(current_positions) -> Dict[str, List]
    # 返回：new_positions, closed_positions, modified_positions
```

### 4. OrderManager类（100%完成）

**文件**: [app/core/order_manager.py](app/core/order_manager.py)

**功能**:
- ✅ 订单创建和记录到数据库
- ✅ 订单状态查询和更新
- ✅ 批量检查未完成订单
- ✅ 订单取消功能
- ✅ 关联到Trade记录

**关键方法**:
```python
async def create_order(...) -> OrderModel
async def check_order_status(db, order) -> Optional[Dict]
async def check_all_open_orders(db) -> List[Dict]
async def cancel_order(db, order) -> bool
```

**待实现**（标记为TODO）:
- `_place_order_via_exchange()` - 真实的交易所下单逻辑
- `_get_order_status_from_exchange()` - 真实的订单状态查询
- `_cancel_order_via_exchange()` - 真实的订单取消逻辑

这些方法需要根据具体的交易所API实现。

## 待完成的工作 ⏳

### 5. Trader类集成（0%完成）

**文件**: [app/core/trader.py](app/core/trader.py)

**需要添加的功能**:

```python
class Trader:
    def __init__(self, config: TraderConfig):
        # 现有代码...

        # 新增组件
        from app.core.position_monitor import PositionMonitor
        from app.core.order_manager import OrderManager
        from app.core.performance import PerformanceAnalyzer

        self.position_monitor = PositionMonitor(trader_id=config.trader_id)
        self.order_manager = None  # 在initialize中创建
        self.performance_analyzer = PerformanceAnalyzer()

    async def initialize(self):
        # 现有代码...

        # 创建订单管理器
        self.order_manager = OrderManager(
            trader_id=self.config.trader_id,
            user_id=self.user_id,  # 需要添加
            exchange=self.executor.exchange
        )

        # 从数据库加载历史交易到PerformanceAnalyzer
        await self._load_historical_trades()

    async def _monitor_positions_and_orders(self, db: AsyncSession):
        """监控持仓和订单状态（定时任务调用）。"""
        # 1. 获取当前持仓
        positions = await self.executor.get_positions()

        # 2. 检测持仓变化
        changes = await self.position_monitor.check_position_changes(positions)

        # 3. 处理被动平仓
        for closed in changes["closed_positions"]:
            await self._handle_passive_closure(db, closed)

        # 4. 检查挂单状态
        if self.order_manager:
            await self.order_manager.check_all_open_orders(db)

    async def _handle_passive_closure(self, db: AsyncSession, position: PositionSnapshot):
        """处理被动平仓事件。"""
        # 1. 查找对应的Trade记录
        # 2. 更新exit_price, exit_time, exit_reason, pnl, pnl_pct
        # 3. 添加到PerformanceAnalyzer
        # 4. 记录日志

    async def _load_historical_trades(self):
        """从数据库加载历史交易到PerformanceAnalyzer。"""

    async def get_performance_metrics(self) -> Dict:
        """获取性能指标（夏普比率等）。"""
```

**修改点**:
1. `__init__()` - 添加position_monitor, order_manager, performance_analyzer
2. `initialize()` - 创建order_manager，加载历史交易
3. `_execute_decisions()` - 创建Trade和Order记录
4. 新增 `_monitor_positions_and_orders()` - 定时监控任务
5. 新增 `_handle_passive_closure()` - 处理被动平仓
6. 新增 `get_performance_metrics()` - 返回性能指标

### 6. DecisionEngine增强（0%完成）

**文件**: [app/core/decision_engine.py](app/core/decision_engine.py)

**需要修改**:

```python
def build_system_prompt(
    self,
    account_equity: float,
    performance_metrics: Dict = None,  # 新增参数
    btc_eth_leverage: int = None,
    altcoin_leverage: int = None,
    custom_prompt: str = None
) -> str:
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

**目标**: 在控制风险的前提下，优化夏普比率（目标值 > 2.0）

**策略建议**:
- 当前夏普比率{"已达标" if performance_metrics['sharpe_ratio'] >= 2.0 else "未达标"}
- {"保持当前策略" if performance_metrics['sharpe_ratio'] >= 1.5 else "需要优化策略，降低风险"}
"""

    prompt = f"""{base_instruction}

{performance_section}

## 当前账户状态
...
"""
    return prompt
```

**修改点**:
1. `build_system_prompt()` - 添加performance_metrics参数
2. 在`make_decision()`中传递性能数据

### 7. TaskScheduler增强（0%完成）

**文件**: [app/tasks/scheduler.py](app/tasks/scheduler.py)

**需要添加**:

```python
class TaskScheduler:
    def add_position_monitor_task(
        self,
        trader_id: str,
        trader_instance: Trader,
        interval_seconds: int = 60,
        job_id: Optional[str] = None
    ) -> str:
        """添加持仓监控任务。"""
        if job_id is None:
            job_id = f"position_monitor_{trader_id}"

        async def position_monitor_task():
            """持仓监控任务。"""
            from app.database import get_db
            async for db in get_db():
                try:
                    await trader_instance._monitor_positions_and_orders(db)
                except Exception as e:
                    logger.error(f"持仓监控任务失败: {trader_id}, {e}")

        self.scheduler.add_job(
            position_monitor_task,
            trigger=IntervalTrigger(seconds=interval_seconds),
            id=job_id,
            name=f"Position Monitor: {trader_id}",
            replace_existing=True
        )

        logger.info(f"添加持仓监控任务: {job_id}, 间隔: {interval_seconds}秒")
        return job_id
```

### 8. TraderManager集成（0%完成）

**文件**: [app/core/trader_manager.py](app/core/trader_manager.py)

**需要修改**:

```python
async def start_trader(self, trader_id: str):
    """启动交易器。"""
    # ... 现有启动逻辑 ...

    # 添加持仓监控任务
    from app.tasks.scheduler import get_task_scheduler

    scheduler = get_task_scheduler()
    scheduler.add_position_monitor_task(
        trader_id=trader_id,
        trader_instance=trader,
        interval_seconds=60  # 1分钟
    )

    # 添加止损监控任务（已有）
    # ...

async def stop_trader(self, trader_id: str):
    """停止交易器。"""
    # 移除持仓监控任务
    scheduler.remove_job(f"position_monitor_{trader_id}")

    # 移除止损监控任务
    # ...
```

### 9. 配置参数（0%完成）

**文件**: [app/config.py](app/config.py)

**需要添加**:

```python
class Settings(BaseSettings):
    # ... 现有配置 ...

    # 持仓监控配置
    POSITION_MONITOR_INTERVAL_SECONDS: int = 60  # 持仓监控间隔（秒）
    POSITION_CHANGE_THRESHOLD: float = 0.001  # 持仓变化阈值

    # 订单管理配置
    ORDER_CHECK_INTERVAL_SECONDS: int = 30  # 订单状态检查间隔（秒）
    ORDER_STATUS_AGE_SECONDS: int = 3600  # 订单记录保留时间

    # 性能分析配置
    PERFORMANCE_RISK_FREE_RATE: float = 0.02  # 无风险利率（年化）
    PERFORMANCE_MIN_TRADES: int = 5  # 计算夏普比率所需的最少交易次数
```

**文件**: `.env`

```bash
# 持仓监控配置
POSITION_MONITOR_INTERVAL_SECONDS=60
POSITION_CHANGE_THRESHOLD=0.001

# 订单管理配置
ORDER_CHECK_INTERVAL_SECONDS=30

# 性能分析配置
PERFORMANCE_RISK_FREE_RATE=0.02
PERFORMANCE_MIN_TRADES=5
```

### 10. 测试验证（0%完成）

**需要创建的测试**:

1. **PositionMonitor测试** ([tests/test_position_monitor.py](tests/test_position_monitor.py))
   - 测试新开仓检测
   - 测试平仓检测
   - 测试数量变化检测
   - 测试快照更新

2. **OrderManager测试** ([tests/test_order_manager.py](tests/test_order_manager.py))
   - 测试订单创建
   - 测试订单状态更新
   - 测试批量检查

3. **集成测试** ([tests/test_position_tracking_integration.py](tests/test_position_tracking_integration.py))
   - 测试被动成交检测
   - 测试交易历史记录
   - 测试性能指标计算

## 实施优先级

### 高优先级（核心功能）
1. ✅ 数据库模型和迁移
2. ✅ PositionMonitor类
3. ✅ OrderManager类
4. ⏳ **Trader类集成** - 下一步重点
5. ⏳ **配置参数添加**

### 中优先级（增强功能）
6. ⏳ DecisionEngine增强
7. ⏳ TaskScheduler增强
8. ⏳ TraderManager集成

### 低优先级（验证和完善）
9. ⏳ 单元测试
10. ⏳ 集成测试

## 关键文件清单

### 已完成 ✅
- [app/models/database.py](app/models/database.py) - Trade和Order表
- [migrations/versions/f81011bc3081_add_trades_and_orders_tables.py](migrations/versions/f81011bc3081_add_trades_and_orders_tables.py) - 数据库迁移
- [app/core/position_monitor.py](app/core/position_monitor.py) - 持仓监控器
- [app/core/order_manager.py](app/core/order_manager.py) - 订单管理器
- [docs/position_tracking_system_design.md](docs/position_tracking_system_design.md) - 设计文档

### 待完成 ⏳
- [app/core/trader.py](app/core/trader.py) - 集成监控和性能分析
- [app/core/decision_engine.py](app/core/decision_engine.py) - 添加性能数据
- [app/tasks/scheduler.py](app/tasks/scheduler.py) - 添加持仓监控任务
- [app/core/trader_manager.py](app/core/trader_manager.py) - 启动/停止监控任务
- [app/config.py](app/config.py) - 添加配置参数
- [tests/test_position_monitor.py](tests/test_position_monitor.py) - 单元测试
- [tests/test_order_manager.py](tests/test_order_manager.py) - 单元测试
- [tests/test_position_tracking_integration.py](tests/test_position_tracking_integration.py) - 集成测试

## 下一步行动

### 立即行动（Trader类集成）

1. **修改Trader.__init__()**
   - 添加position_monitor, order_manager, performance_analyzer

2. **修改Trader.initialize()**
   - 创建order_manager
   - 加载历史交易

3. **添加Trader._monitor_positions_and_orders()**
   - 持仓监控任务的核心逻辑

4. **添加Trader._handle_passive_closure()**
   - 处理被动平仓事件

5. **修改Trader._execute_decisions()**
   - 创建Trade和Order记录

6. **添加Trader.get_performance_metrics()**
   - 返回性能指标给AI

这是连接现有功能和新组件的关键步骤，完成后整个系统就能运作起来。

## 技术债务

### OrderManager中的TODO项
需要根据具体交易所API实现：
- `_place_order_via_exchange()` - 真实下单
- `_get_order_status_from_exchange()` - 订单状态查询
- `_cancel_order_via_exchange()` - 订单取消

这些可以暂时返回模拟数据，待后续完善。

## 总结

**完成度**: 40%（4/10个主要任务）

**核心进度**:
- ✅ 数据层完成（表结构、迁移）
- ✅ 基础组件完成（PositionMonitor、OrderManager）
- ⏳ 业务逻辑集成进行中（Trader、DecisionEngine）
- ⏳ 任务调度待完成（Scheduler、TraderManager）
- ⏳ 测试验证待进行

**预计剩余工作量**: 6-8小时开发 + 2-4小时测试
