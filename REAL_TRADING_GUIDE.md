# 真实交易测试指南

## 🚀 快速开始

### 前提条件

配置Hyperliquid API密钥：

**Windows**:
```cmd
set HYPERLIQUID_API_KEY=your-api-key-here
set HYPERLIQUID_API_SECRET=your-api-secret-here
```

**Linux/Mac**:
```bash
export HYPERLIQUID_API_KEY=your-api-key-here
export HYPERLIQUID_API_SECRET=your-api-secret-here
```

---

## 📋 测试脚本

### 1. test_t1_real.py - t1交易员真实交易（推荐）

```bash
python test_t1_real.py
```

**功能**:
- ✅ 查询当前账户状态
- ✅ 解析AI决策（平仓ETH + 开BTC空仓）
- ✅ 验证决策参数
- ✅ 执行真实交易
- ✅ 查询订单结果

**流程**:
```
1. 查询当前余额和持仓
2. 解析AI响应
3. 验证决策
4. 等待5秒（可取消）
5. 执行交易
6. 查询结果
```

---

### 2. test_real_order.py - 直接下单测试

```bash
python test_real_order.py
```

**功能**:
- ✅ 直接调用交易所API
- ✅ 平仓ETH（如果有）
- ✅ 开BTC空仓
- ✅ 查询订单状态

**自动模式**（跳过确认）:
```bash
python test_real_order.py --auto
```

---

## 📊 交易详情

### 决策1: 平仓ETH

```
币种: ETHUSDT
操作: close_long
仓位: $5,000
理由: ETH获利3.59%，平仓锁定利润
```

### 决策2: 开BTC空仓

```
币种: BTCUSDT
操作: open_short
仓位: $8,000
杠杆: 10x
止损: $93,000
止盈: $88,000
风险: $320 (3.2%)
信心度: 72
理由: BTC处于高位，RSI超买，MACD顶背离
```

---

## 🔍 查询订单

### 方式1: 运行测试脚本

```bash
python test_order_tracking.py
```

### 方式2: 直接查询

```python
from app.exchanges import get_connection_pool
import os

pool = get_connection_pool()
exchange = await pool.get_or_create(
    "t1",
    "hyperliquid",
    {
        "api_key": os.environ["HYPERLIQUID_API_KEY"],
        "api_secret": os.environ["HYPERLIQUID_API_SECRET"]
    }
)

# 查询持仓
positions = await exchange.get_positions()
for pos in positions:
    print(f"{pos.symbol} {pos.side}: {pos.quantity}")

# 查询挂单
orders = await exchange.get_open_orders()
for order in orders:
    print(f"{order['coin']}: {order['sz']}")
```

---

## ⚠️ 风险提示

1. **真实交易**: 使用真实资金，请谨慎
2. **测试资金**: 建议先用小资金测试
3. **API密钥**: 不要泄露或提交到代码仓库
4. **止损止盈**: 已设置，但仍需监控
5. **市场波动**: 加密货币波动大，注意风险

---

## 📝 预期结果

### 执行前
```
账户净值: $10,000
持仓: ETH LONG 0.5 @ $3000
```

### 执行后
```
持仓: BTC SHORT 0.087 @ $91,429
已实现: +$50 (ETH平仓)
```

---

## 🛑 取消交易

运行脚本后，有5秒时间可以按 `Ctrl+C` 取消。

---

## 📞 获取API密钥

访问 [Hyperliquid](https://hyperliquid.xyz/)：
1. 注册/登录账户
2. 进入API设置
3. 创建API密钥
4. 设置环境变量

---

## ✅ 检查清单

- [ ] API密钥已配置
- [ ] 有足够余额（建议>$100）
- [ ] 了解交易风险
- [ ] 有ETH持仓（可选）
- [ ] 准备接受盈亏
