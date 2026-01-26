#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Final comprehensive fix for SettingsPage.tsx"""

import re

with open('SettingsPage.tsx', 'r', encoding='utf-8') as f:
    content = f.read()

# Fix 1: Replace card bg-binance-bg with glass-card
content = content.replace('className="card bg-binance-bg"', 'className="glass-card"')

# Fix 2: Fix common encoding issues in Chinese text
content = content.replace('加载中', '加载中')
content = content.replace('暂无交易所配置div>', '暂无交易所配置</div>')

# Fix 3: Ensure all divs are properly closed
content = re.sub(r'([为对当设])div>', r'\1</div>', content)

with open('SettingsPage.tsx', 'w', encoding='utf-8') as f:
    f.write(content)

print('Applied final fixes to SettingsPage.tsx')
