# AI交易策略风险模式分析

## 当前策略（保守模式）

### 风险控制参数

| 参数 | 当前值 | 说明 |
|------|--------|------|
| **最小仓位** | 净值的50% | 非常保守 |
| **最大仓位** | 净值的15倍 | 适度保守 |
| **最大风险** | 净值的3% | 非常保守 |
| **风险回报比** | ≥ 1:3 | 严格标准 |
| **最多持仓** | 3个币种 | 保守 |
| **开仓信心度** | ≥ 75 | 高标准 |
| **杠杆限制** | BTC/ETH: 20x<br>山寨币: 10x | 适度 |

### 策略特点

**目标**: 最大化夏普比率（稳定增长）

**交易哲学**:
- ✅ 质量胜于数量
- ✅ 耐心持仓
- ✅ 严格风险控制
- ❌ 频繁交易
- ❌ 小盈小亏

**开仓标准**:
- 综合信心度 ≥ 75
- 必须是多维度强信号
- 避免单一指标信号
- 避免横盘震荡

**行为反馈**:
- 夏普 < -0.5 → 停止交易6周期
- 夏普 -0.5 ~ 0 → 只做>80信心度的交易
- 夏普 > 0.7 → 可适度扩大仓位

### 问题分析

**过于保守的原因**:

1. **最小仓位50%** → 即使小机会也必须大仓位
2. **最大风险3%** → 严重限制盈利潜力
3. **信心度≥75** → 错过很多中等机会
4. **夏普反馈机制** → 亏损后强制观望，限制快速测试

---

## 高风险模式建议

### 方案A: 激进测试模式

```python
# 风险参数
min_position = account_equity * 0.1  # 10%（降低到10%）
max_position = account_equity * 20   # 20倍（提高杠杆）
max_risk = account_equity * 0.10      # 10%风险（提高3倍）
required_confidence = 60             # 信心度降到60

# 交易参数
max_positions = 5                    # 增加到5个
risk_reward_ratio = 1:2             # 降低到1:2

# 行为调整
- 开仓标准：信心度 ≥ 60（降低门槛）
- 取消夏普反馈惩罚机制
- 允许更频繁交易
- 持仓时间：15-30分钟（缩短）
```

**优势**:
- ✅ 快速测试策略有效性
- ✅ 更多交易机会
- ✅ 快速积累数据

**风险**:
- ⚠️ 回撤可能达到20-30%
- ⚠️ 频繁交易增加手续费
- ⚠️ 可能爆仓

### 方案B: 平衡模式

```python
# 风险参数
min_position = account_equity * 0.3  # 30%
max_position = account_equity * 15   # 15倍（保持）
max_risk = account_equity * 0.05      # 5%风险
required_confidence = 70             # 70信心度

# 交易参数
max_positions = 4                    # 4个币种
risk_reward_ratio = 1:2.5           # 1:2.5

# 行为调整
- 开仓标准：信心度 ≥ 70
- 弱化夏普反馈
- 持仓时间：20-40分钟
```

**优势**:
- ✅ 平衡风险和收益
- ✅ 相对稳定
- ✅ 有一定盈利潜力

### 方案C: 网格交易模式

```python
# 策略特点
- 专门针对震荡市场
- 低开仓信心度：≥ 50
- 小仓位、高频次
- 快进快出

# 风险参数
min_position = account_equity * 0.05  # 5%
max_position = account_equity * 5     # 5倍
max_risk = account_equity * 0.01      # 1%
required_confidence = 50

# 交易参数
max_positions = 8
profit_target = 0.5%                 # 0.5%就止盈
stop_loss = 0.3%                      # 0.3%止损
```

---

## 推荐实现方案

### 创建风险模式配置

```python
# 在 TraderConfig 中添加
class RiskMode(str, Enum):
    CONSERVATIVE = "conservative"  # 保守（当前）
    MODERATE = "moderate"         # 平衡
    AGGRESSIVE = "aggressive"     # 激进
    TEST = "test"                 # 测试模式

# 风险模式参数
RISK_MODE_PARAMS = {
    RiskMode.CONSERVATIVE: {
        "min_position_pct": 0.5,
        "max_position_pct": 15.0,
        "max_risk_pct": 0.03,
        "required_confidence": 75,
        "max_positions": 3,
        "risk_reward_ratio": 3.0,
    },
    RiskMode.MODERATE: {
        "min_position_pct": 0.3,
        "max_position_pct": 15.0,
        "max_risk_pct": 0.05,
        "required_confidence": 70,
        "max_positions": 4,
        "risk_reward_ratio": 2.5,
    },
    RiskMode.AGGRESSIVE: {
        "min_position_pct": 0.1,
        "max_position_pct": 20.0,
        "max_risk_pct": 0.10,
        "required_confidence": 60,
        "max_positions": 5,
        "risk_reward_ratio": 2.0,
    },
    RiskMode.TEST: {
        "min_position_pct": 0.05,
        "max_position_pct": 5.0,
        "max_risk_pct": 0.01,
        "required_confidence": 50,
        "max_positions": 8,
        "risk_reward_ratio": 1.5,
    },
}
```

### 修改建议

#### 1. 快速测试方案（不修改代码）

在自定义策略提示词中临时调整：

```
# ⚠️ 测试模式配置
- 最小仓位: 10%净值（降低门槛）
- 最大风险: 5%净值（提高风险承受）
- 信心度要求: 60（降低门槛）
- 最多持仓: 5个
- 风险回报比: 1:2
- 持仓时间: 15-30分钟
- 允许更频繁交易
```

#### 2. 代码修改方案（添加模式选择）

在前端添加风险模式选择器：
- 保守模式（默认）
- 平衡模式
- 激进模式
- 测试模式

根据选择动态调整系统提示词和验证参数。

---

## 当前改进建议（立即实施）

### 临时调整（最快）

修改 [decision_engine.py:712-741](app/core/decision_engine.py#L712-L741) 的验证参数：

```python
# 临时修改为测试模式
min_position = account_equity * 0.1  # 从50%降到10%
max_position = account_equity * 15   # 保持
max_risk = account_equity * 0.05      # 从3%提高到5%
# 信心度检查在提示词中，改为60
```

修改提示词 [decision_engine.py:173](app/core/decision_engine.py#L173):

```python
- 综合信心度 ≥ 60 才开仓  # 从75降到60
```

### 效果预期

**修改前**（保守）:
- 开仓次数：每天2-4笔
- 胜率要求：高
- 盈利速度：慢
- 回撤控制：好

**修改后**（测试）:
- 开仓次数：每天5-10笔
- 胜率要求：中
- 盈利速度：快3-5倍
- 回撤风险：可能达到10-20%

---

## 结论

**当前策略过于保守**，原因：
1. 最小仓位50%太高，限制了小仓位测试
2. 风险限制3%太严，限制了盈利空间
3. 信心度75太高，错失很多机会
4. 夏普反馈惩罚机制限制快速测试

**建议**：
- 短期：修改提示词降低门槛（信心度60，风险5%）
- 长期：实现多风险模式选择器
- 测试：使用小资金（100-500U）测试激进策略
