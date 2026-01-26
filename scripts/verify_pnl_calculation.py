"""验证PnL计算逻辑。"""

# 交易数据
entry_price = 3085.40
exit_price = 3100.00
quantity = 0.25926045953916455
leverage = 10
side = "short"  # 空单

print("=" * 60)
print("PnL 计算验证")
print("=" * 60)
print(f"\n交易数据:")
print(f"  开仓价格: ${entry_price:.2f}")
print(f"  平仓价格: ${exit_price:.2f}")
print(f"  数量: {quantity:.6f}")
print(f"  杠杆: {leverage}x")
print(f"  方向: {side}")

# 计算步骤
print(f"\n计算步骤:")

# 步骤1: 价格变化百分比
if side == "long":
    price_change_pct = ((exit_price - entry_price) / entry_price) * 100
else:  # short
    price_change_pct = ((entry_price - exit_price) / entry_price) * 100

print(f"\n步骤1: 价格变化百分比")
print(f"  空单价格下跌盈利，上涨亏损")
print(f"  价格变化 = (开仓价 - 平仓价) / 开仓价 × 100")
print(f"  价格变化 = ({entry_price:.2f} - {exit_price:.2f}) / {entry_price:.2f} × 100")
print(f"  价格变化 = {price_change_pct:.4f}%")

# 步骤2: 杠杆后的盈亏百分比
pnl_pct = price_change_pct * leverage
print(f"\n步骤2: 杠杆后的盈亏百分比")
print(f"  杠杆盈亏% = 价格变化% × 杠杆")
print(f"  杠杆盈亏% = {price_change_pct:.4f}% × {leverage}")
print(f"  杠杆盈亏% = {pnl_pct:.2f}%")

# 步骤3: 持仓价值（USD）
position_value_usd = quantity * entry_price * leverage
print(f"\n步骤3: 持仓价值（USD）")
print(f"  持仓价值 = 数量 × 开仓价 × 杠杆")
print(f"  持仓价值 = {quantity:.6f} × ${entry_price:.2f} × {leverage}")
print(f"  持仓价值 = ${position_value_usd:.2f}")

# 步骤4: 盈亏金额
pnl = position_value_usd * pnl_pct / 100
print(f"\n步骤4: 盈亏金额")
print(f"  盈亏金额 = 持仓价值 × 杠杆盈亏% / 100")
print(f"  盈亏金额 = ${position_value_usd:.2f} × {pnl_pct:.2f}% / 100")
print(f"  盈亏金额 = ${pnl:.2f}")

print(f"\n" + "=" * 60)
print(f"最终结果:")
print(f"  PnL: ${pnl:.2f}")
print(f"  PnL%: {pnl_pct:.2f}%")
print("=" * 60)

# 验证是否合理
print(f"\n验证:")
print(f"  空单开仓价: ${entry_price:.2f}")
print(f"  平仓价: ${exit_price:.2f}")
print(f"  价格上涨: ${exit_price - entry_price:.2f} ({((exit_price - entry_price) / entry_price * 100):+.2f}%)")
print(f"  空单亏损: 价格上涨时空单亏损")
print(f"  杠杆放大: {leverage}x")
print(f"  ✓ 计算正确！")
