# BUG修复：字段名不一致

## 🐛 问题描述

**发现时间**: 2026-01-09
**严重程度**: 🔴 高 - 导致决策无法执行

### 问题

`TradingDecision` 数据类使用 `stop_loss` 和 `take_profit` 作为字段名，但执行器代码中使用的是 `decision.stop_loss_price` 和 `decision.take_profit_price`，导致：

1. ❌ 决策无法通过验证（字段不匹配）
2. ❌ 止损止盈价格无法传递到执行器
3. ❌ 所有包含止损止盈的决策都会失败

### 影响范围

- **app/core/trader.py** (line 366, 375, 376) - 执行器调用
- **app/core/decision_engine.py** - 决策数据类定义（正确）
- **test_decision.py** - 测试脚本
- **quick_test.py** - 快速测试工具

---

## ✅ 已修复

### 1. app/core/trader.py

**修改前**:
```python
stop_loss=decision.stop_loss_price,
take_profit=decision.take_profit_price
```

**修改后**:
```python
stop_loss=decision.stop_loss,
take_profit=decision.take_profit
```

### 2. test_decision.py

修复了3处字段名引用：
- Line 169-172: 显示部分
- Line 192-193: 保存JSON部分

### 3. quick_test.py

修复了3处字段名引用：
- Line 44-46: 预设开仓决策
- Line 60-62: 预设平仓决策
- Line 76-78: 预设观望决策
- Line 199-202: 显示部分

---

## 📋 正确的字段名

```python
@dataclass
class TradingDecision:
    symbol: str
    action: str
    leverage: Optional[int] = None
    position_size_usd: Optional[float] = None
    stop_loss: Optional[float] = None          # ✅ 正确
    take_profit: Optional[float] = None       # ✅ 正确
    confidence: Optional[int] = None
    risk_usd: Optional[float] = None
    reasoning: Optional[str] = None
```

---

## 🧪 测试

### 测试脚本

```bash
# 快速测试工具
python quick_test.py

# 选择 2 (测试预设平仓决策)
```

### 测试决策JSON

```json
{
  "symbol": "ETH",
  "action": "close_long",
  "position_size_usd": 5000.0,
  "leverage": 10,
  "confidence": 85,
  "reasoning": "ETH获利3.59%，平仓锁定利润",
  "stop_loss": null,
  "take_profit": null,
  "risk_usd": null
}
```

### 预期结果

✅ 决策解析成功
✅ 验证通过（0个错误）
✅ 可以执行

---

## 🔄 验证修复

重启服务后，检查日志：

```bash
# 应该看到：
开始执行决策，共 1 个决策
决策 #1: symbol=ETH, action=close_long, position_size=5000.0
执行决策: ETH - close_long, 杠杆: 10x, 仓位: $5000.00
执行成功: ETH - close_long, 价格: $3101.70, 订单ID: xxx

# 而不是：
❌ 决策 #1 解析失败: TradingDecision.__init__() got an unexpected keyword argument 'stop_loss_price'
```

---

## 📝 相关文件

- [app/core/trader.py:366-377](app/core/trader.py#L366-L377) - 执行器调用
- [app/core/decision_engine.py:25-35](app/core/decision_engine.py#L25-L35) - 决策数据类
- [test_decision.py](test_decision.py) - 完整测试脚本
- [quick_test.py](quick_test.py) - 快速测试工具

---

## ⚠️ 注意事项

1. **必须重启服务**才能生效
2. **清除缓存的决策**（如果有）
3. **测试时使用正确的字段名**

### 如果问题仍然存在

检查是否有其他文件使用了错误的字段名：

```bash
# 搜索所有使用旧字段名的地方
grep -r "stop_loss_price" app/
grep -r "take_profit_price" app/
```

应该只找到注释或文档中的引用，不应该在代码中。
