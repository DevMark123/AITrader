"""分析 Hyperliquid 成交记录，查找同一开平仓的关联标识。"""

import json
from pathlib import Path
from collections import defaultdict

# 读取数据
with open('data/hyperliquid_fills_sample.json', 'r', encoding='utf-8') as f:
    fills = json.load(f)

# 按 coin 分组
by_coin = defaultdict(list)
for fill in fills:
    coin = fill.get('coin', '')
    by_coin[coin].append(fill)

# 分析 HYPE 的记录
print("=" * 80)
print("HYPE 币种成交记录分析")
print("=" * 80)

hype_fills = sorted(by_coin['HYPE'], key=lambda x: x['time'])

for i, fill in enumerate(hype_fills[:10], 1):
    print(f"\n记录 #{i}:")
    print(f"  时间: {fill['time']}")
    print(f"  方向: {fill['dir']}")
    print(f"  数量: {fill['sz']}")
    print(f"  价格: {fill['px']}")
    print(f"  起始仓位: {fill['startPosition']}")
    print(f"  closedPnl: {fill['closedPnl']}")
    print(f"  订单ID: {fill['oid']}")
    print(f"  交易ID: {fill['tid']}")
    print(f"  哈希: {fill['hash'][:20]}...")

# 尝试找出配对关系
print("\n" + "=" * 80)
print("尝试配对分析")
print("=" * 80)

# 查找可能的开平仓对
for i in range(len(hype_fills) - 1):
    current = hype_fills[i]
    next_fill = hype_fills[i + 1]

    print(f"\n记录 #{i+1} -> #{i+2}:")
    print(f"  {current['dir']} ({current['time']}) -> {next_fill['dir']} ({next_fill['time']})")

    # 检查可能的关联
    same_sz = current['sz'] == next_fill['sz']
    same_px_range = abs(float(current['px']) - float(next_fill['px'])) < 1.0

    print(f"  相同数量: {same_sz}")
    print(f"  价格相近: {same_px_range}")

    # 检查 tid 和 hash 的关系
    if current.get('tid') and next_fill.get('tid'):
        tid_close = abs(current['tid'] - next_fill['tid']) < 1000000
        print(f"  TID 接近: {tid_close}")

    if current.get('hash') and next_fill.get('hash'):
        hash_similar = current['hash'][:10] == next_fill['hash'][:10]
        print(f"  Hash 前缀相同: {hash_similar}")

# 统计分析
print("\n" + "=" * 80)
print("统计分析")
print("=" * 80)

# 统计同一 tid 的记录
tid_groups = defaultdict(list)
for fill in fills:
    tid = fill.get('tid', '')
    if tid:
        tid_groups[tid].append(fill)

print(f"\n唯一 TID 数量: {len(tid_groups)}")
print(f"总记录数: {len(fills)}")

# 找出有多个记录的 TID
multi_tid_groups = {k: v for k, v in tid_groups.items() if len(v) > 1}
print(f"包含多条记录的 TID: {len(multi_tid_groups)}")

if multi_tid_groups:
    print("\n示例 - 包含多条记录的 TID:")
    for tid, records in list(multi_tid_groups.items())[:3]:
        print(f"\n  TID: {tid}")
        for r in records:
            print(f"    - {r['coin']} {r['dir']} @ {r['px']}")

# 检查是否有 oid 关联
print("\n" + "=" * 80)
print("订单ID (OID) 分析")
print("=" * 80)

# 分析相邻记录的 oid 差异
for i in range(min(5, len(hype_fills) - 1)):
    current = hype_fills[i]
    next_fill = hype_fills[i + 1]

    oid_diff = next_fill['oid'] - current['oid']
    time_diff = (next_fill['time'] - current['time']) / 1000  # 转换为秒

    print(f"\n记录 #{i+1} -> #{i+2}:")
    print(f"  OID: {current['oid']} -> {next_fill['oid']} (差值: {oid_diff})")
    print(f"  时间差: {time_diff:.1f} 秒")
    print(f"  操作: {current['dir']} -> {next_fill['dir']}")
