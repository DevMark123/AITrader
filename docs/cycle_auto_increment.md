# AI 决策日志周期号自动递增功能

## 功能说明

每个交易员（trader_id）的决策周期号（cycle_number）在数据库中独立计算并自动递增。

## 实现原理

### 数据库层面

1. **决策表结构** (`decisions` 表):
   - `trader_id`: 交易员ID (外键)
   - `cycle_number`: 周期号 (整数)
   - 复合索引: `idx_decision_cycle (trader_id, cycle_number)`

2. **自动递增逻辑**:
   - 保存决策时，从数据库查询该 `trader_id` 的最大 `cycle_number`
   - 新决策的 `cycle_number = max_cycle + 1`
   - 如果该交易员没有历史记录，则从 1 开始

### 代码实现

在 `app/services/trader_worker.py` 的 `_save_decision` 方法中：

```python
# 从数据库查询该交易员的最大周期号
max_cycle_result = await db.execute(
    select(func.max(DecisionModel.cycle_number))
    .where(DecisionModel.trader_id == trader_id)
)
max_cycle = max_cycle_result.scalar() or 0

# 自动递增周期号
new_cycle_number = max_cycle + 1

# 创建决策记录
decision = DecisionModel(
    trader_id=trader_id,
    cycle_number=new_cycle_number,
    ...
)
```

## 特性

### 1. 独立计数
- 每个 `trader_id` 有自己独立的周期号序列
- Trader A 的周期号不会影响 Trader B

### 2. 持久化
- 周期号存储在数据库中
- 即使服务重启，周期号也会继续递增

### 3. 自动递增
- 无需手动管理周期号
- 数据库查询保证不会出现重复

### 4. 性能优化
- 使用复合索引 `(trader_id, cycle_number)` 加速查询
- 查询最大周期号的性能高效

## 使用示例

### 创建交易员并开始交易

```
Trader A:
  Cycle 1 -> 保存到数据库 (cycle_number=1)
  Cycle 2 -> 保存到数据库 (cycle_number=2)
  Cycle 3 -> 保存到数据库 (cycle_number=3)

Trader B:
  Cycle 1 -> 保存到数据库 (cycle_number=1)
  Cycle 2 -> 保存到数据库 (cycle_number=2)
```

### 查询决策历史

```python
# 获取某个交易员的所有决策（按周期号排序）
decisions = await db.execute(
    select(Decision)
    .where(Decision.trader_id == trader_id)
    .order_by(Decision.cycle_number)
)
```

### 查询最新周期号

```python
# 获取某个交易员的最新周期号
max_cycle = await db.execute(
    select(func.max(Decision.cycle_number))
    .where(Decision.trader_id == trader_id)
)
```

## 测试

运行测试脚本验证功能：

```bash
python test_cycle_increment.py
```

测试内容：
1. 查询当前最大周期号
2. 创建多条新决策记录
3. 验证周期号是否正确递增
4. 测试不同 trader_id 的独立性

## 注意事项

1. **并发安全**: 当前实现在保存决策时查询最大周期号，如果需要高并发场景，可能需要使用数据库事务或锁机制

2. **数据库迁移**: 如果是从旧版本升级，确保 `decisions` 表存在且正确设置了索引

3. **重置周期号**: 如需重置某个交易员的周期号，直接删除该交易员的所有决策记录即可：
   ```python
   await db.execute(
       delete(Decision).where(Decision.trader_id == trader_id)
   )
   ```

## 相关文件

- 数据库模型: `app/models/database.py` - `Decision` 类
- 业务逻辑: `app/services/trader_worker.py` - `_save_decision` 方法
- 测试脚本: `test_cycle_increment.py`
