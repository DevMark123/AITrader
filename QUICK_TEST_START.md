# 模拟AI决策测试 - 快速开始

## 🎯 测试目标

模拟t1交易员的AI决策：
- **当前**: ETH LONG浮盈+3.59%
- **决策1**: 平仓ETH锁定利润
- **决策2**: 开BTC空仓捕捉回调

验证订单能否被查询到。

---

## 🚀 一键测试

### 方法1: 完整测试（推荐）

```bash
python test_t1_decision.py
```

**功能**:
- ✅ 解析模拟AI响应
- ✅ 验证决策参数
- ✅ 执行决策（模拟）
- ✅ 保存到 `test_t1_decision.json`

**预期输出**:
```
✅ 有效决策:
  决策 #1: ETHUSDT - close_long
    理由: ETH获利3.59%，到达阻力位，平仓锁定利润

  决策 #2: BTCUSDT - open_short
    仓位: $8000.00
    止损: $93000.00
    止盈: $88000.00
    理由: BTC处于高位，RSI超买，做空捕捉回调

✅ 执行完成: 2/2 个决策
```

---

### 方法2: 订单追踪测试

```bash
python test_order_tracking.py
```

**功能**:
- 查询账户余额
- 查询当前持仓
- 查询当前挂单

**预期输出**:
```
1. 查询账户余额
   账户净值: $10000.00

2. 查询当前持仓
   持仓数量: 1
   币种: ETH, 方向: long, 数量: 0.5000

3. 查询当前挂单
   挂单数量: 0
```

---

### 方法3: 快速验证

```bash
python quick_test.py
```

选择 `4` (自定义JSON)，粘贴：

```json
[
  {
    "symbol": "ETHUSDT",
    "action": "close_long",
    "position_size_usd": 5000.0,
    "reasoning": "ETH获利3.59%"
  },
  {
    "symbol": "BTCUSDT",
    "action": "open_short",
    "leverage": 10,
    "position_size_usd": 8000.0,
    "stop_loss": 93000.0,
    "take_profit": 88000.0,
    "confidence": 72,
    "risk_usd": 320.0,
    "reasoning": "BTC做空回调"
  }
]
```

---

## 📊 生成的文件

### test_t1_decision.json

包含：
- AI思维链
- 原始响应
- 解析的决策
- 验证结果
- 执行状态

---

## 🔍 订单查询方法

### 查询挂单

```python
from app.exchanges import get_connection_pool

pool = get_connection_pool()
exchange = await pool.get_or_create("t1", "hyperliquid", {})

orders = await exchange.get_open_orders()
for order in orders:
    print(f"订单: {order['coin']} {order['sz']} @ {order['limitPx']}")
```

### 查询持仓

```python
positions = await exchange.get_positions()
for pos in positions:
    print(f"持仓: {pos.symbol} {pos.side} {pos.quantity}")
```

### 查询余额

```python
balance = await exchange.get_balance()
print(f"净值: ${balance.total_equity}")
```

---

## ✅ 验证清单

测试完成后确认：

- [ ] test_t1_decision.json 生成
- [ ] 2个决策都通过验证
- [ ] 执行数 = 2
- [ ] 可以查询到持仓
- [ ] 可以查询到订单（如果有）

---

## 📝 相关文档

- **完整指南**: [tests/README.md](tests/README.md)
- **参数验证**: [docs/parameter_validation_analysis.md](docs/parameter_validation_analysis.md)
- **Symbol格式**: [docs/symbol_format_handling.md](docs/symbol_format_handling.md)
