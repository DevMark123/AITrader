# 决策引擎测试指南

## 📋 测试工具

本目录包含3个测试工具，用于调试和测试AI决策引擎。

---

## 1️⃣ test_decision.py - 完整决策测试

调用真实的AI API和交易所数据，测试完整决策流程。

### 使用方法

#### 方式1: 真实数据测试
```bash
# 1. 设置API key
export DEEPSEEK_API_KEY="your-api-key"

# 2. 设置交易所API (如果需要)
export HYPERLIQUID_API_KEY="your-api-key"
export HYPERLIQUID_API_SECRET="your-secret"

# 3. 运行测试
python test_decision.py
```

#### 方式2: 模拟数据快速测试
```bash
python test_decision.py --mock
```

### 输出

测试完成后会生成 `test_decision_result.json` 文件，包含：
- AI返回的所有决策
- AI思维过程 (COT trace)
- Token使用情况
- 使用的模型

---

## 2️⃣ test_validate_decision.py - 验证逻辑测试

**不调用AI API**，只测试验证逻辑。适用于快速调试验证规则。

### 使用方法

```bash
python test_validate_decision.py
```

然后粘贴决策JSON，例如：

```json
{
  "symbol": "ETH",
  "action": "close_long",
  "position_size_usd": 5000.0,
  "leverage": 10,
  "confidence": 85,
  "reasoning": "测试平仓",
  "stop_loss_price": null,
  "take_profit_price": null,
  "risk_usd": null
}
```

输入完成后，另起一行输入 `END` 并回车。

### 示例输出

```
================================================================
决策验证测试
================================================================

请粘贴决策JSON（输入完成后按回车，然后输入 'END' 并回车）:
----------------------------------------------------------------
{
  "symbol": "ETH",
  "action": "close_long",
  "position_size_usd": 5000.0,
  "leverage": 10,
  "confidence": 85,
  "reasoning": "测试平仓",
  "stop_loss_price": null,
  "take_profit_price": null,
  "risk_usd": null
}
END

请输入账户净值 (默认10000):
10000

✅ JSON解析成功，共 1 个决策

决策 #1: ETH - close_long

================================================================
开始验证...
================================================================

验证结果:
  原始决策数: 1
  有效决策数: 1
  错误数: 0

✅ 有效决策:
  1. ETH - close_long
     仓位: $5000.00
     杠杆: 10x
     信心度: 85
```

---

## 3️⃣ test_decision.sh - 快速启动脚本

提供交互式菜单的测试脚本。

### 使用方法

```bash
chmod +x test_decision.sh
./test_decision.sh
```

然后选择测试模式：
- 1) 快速测试 (模拟数据)
- 2) 完整测试 (真实数据)

---

## 🧪 常见测试场景

### 场景1: 测试开仓决策

```json
{
  "symbol": "BTC",
  "action": "open_long",
  "position_size_usd": 8000.0,
  "leverage": 20,
  "confidence": 75,
  "reasoning": "BTC突破关键阻力位",
  "stop_loss_price": 90000.0,
  "take_profit_price": 95000.0,
  "risk_usd": 200.0
}
```

### 场景2: 测试平仓决策

```json
{
  "symbol": "ETH",
  "action": "close_long",
  "position_size_usd": 5000.0,
  "leverage": 10,
  "confidence": 65,
  "reasoning": "ETH到达阻力位，获利了结",
  "stop_loss_price": null,
  "take_profit_price": null,
  "risk_usd": null
}
```

### 场景3: 测试观望决策

```json
{
  "symbol": "SOL",
  "action": "wait",
  "position_size_usd": 0,
  "leverage": 10,
  "confidence": 50,
  "reasoning": "SOL横盘震荡，缺乏明确信号",
  "stop_loss_price": null,
  "take_profit_price": null,
  "risk_usd": null
}
```

---

## 📊 验证规则（测试模式）

当前验证规则（[app/core/decision_engine.py](app/core/decision_engine.py)）：

| 参数 | 最小值 | 最大值 | 说明 |
|------|--------|--------|------|
| 最小仓位 | 10% 净值 | - | 测试模式：1000 U |
| 最大仓位 | - | 15x 净值 | 默认：150,000 U |
| 最大风险 | - | 5% 净值 | 测试模式：500 U |
| 信心度 | 0 | 100 | 建议 ≥ 60 |
| 杠杆 | 1 | 20 (BTC/ETH)<br>10 (山寨币) | - |
| 风险回报比 | 1:2 | - | 测试模式降低 |

---

## 🐛 调试技巧

### 1. 查看详细日志

```bash
# 设置日志级别
export LOG_LEVEL=DEBUG

# 运行测试
python test_decision.py
```

### 2. 检查AI返回的原始响应

查看生成的 `test_decision_result.json`，检查：
- `cot_trace`: AI的思维过程
- `decisions`: 返回的决策列表
- `token_usage`: Token使用情况

### 3. 手动验证单个决策

```bash
python test_validate_decision.py
# 粘贴单个决策JSON
# 输入账户净值
# 查看验证结果
```

### 4. 检查日志中的验证错误

运行 `test_decision.py` 时，日志会显示：
```
开始验证决策，原始决策数: 3
验证完成，有效决策数: 1, 错误数: 2
  - 仓位过小，当前: $500，最小: $1000
  - 风险金额超限，当前: $800，最大: $500
```

---

## ❓ 常见问题

### Q1: 决策一直显示"决策数: 0, 执行数: 0"

**可能原因**：
1. AI返回的决策被验证过滤掉了
2. AI返回的是"wait"或"hold"操作
3. AI根本没有返回决策

**调试步骤**：
```bash
# 1. 查看日志中的验证错误
python test_decision.py

# 2. 如果验证有错误，检查决策参数是否符合规则
python test_validate_decision.py
# 粘贴决策JSON查看具体错误

# 3. 如果AI没有返回决策，检查系统提示词是否正确
# 查看 test_decision_result.json 中的 cot_trace
```

### Q2: 验证显示"仓位过小"

**测试模式最小仓位：1000 U (10% 净值)**

修复方法：
- 增加 `position_size_usd` 到 ≥ 1000
- 或修改 [app/core/decision_engine.py:712](app/core/decision_engine.py#L712) 的最小仓位比例

### Q3: 验证显示"风险金额超限"

**测试模式最大风险：500 U (5% 净值)**

修复方法：
- 降低 `risk_usd` 到 ≤ 500
- 或修改 [app/core/decision_engine.py:739](app/core/decision_engine.py#L739) 的最大风险比例

### Q4: AI一直返回"wait"

**可能原因**：
1. 市场条件确实不佳
2. 系统提示词过于保守
3. AI信心度要求过高

**调试步骤**：
- 查看 `cot_trace` 了解AI推理过程
- 检查是否满足了开仓条件（测试模式信心度 ≥ 60）
- 考虑降低信心度门槛

---

## 📞 获取帮助

如果问题仍未解决，请提供以下信息：

1. 测试日志输出
2. `test_decision_result.json` 内容
3. `test_decision.py` 运行时的完整错误信息
4. 使用的Python版本和环境

---

## 🔄 恢复保守模式

如果需要从测试模式恢复到保守模式，修改以下参数：

### 1. app/core/decision_engine.py
```python
# Line 712
min_position = account_equity * 0.5  # 改回50%

# Line 739
max_risk = account_equity * 0.03     # 改回3%

# Line 135
1. **风险回报比**: 必须 ≥ 1:3（冒1%风险，赚3%+收益）

# Line 136
2. **最多持仓**: 3个币种（质量>数量）

# Line 173
- 综合信心度 ≥ 75 才开仓  # 改回75
```

### 2. app/core/trader.py
```python
# Line 26
max_positions: int = 3  # 改回3
```

详见：[docs/test_mode_changes.md](docs/test_mode_changes.md)
