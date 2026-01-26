from hyperliquid.exchange import Exchange
import inspect

# 获取所有方法
methods = [m for m in dir(Exchange) if not m.startswith('_') and callable(getattr(Exchange, m))]
for m in sorted(methods):
    print(m)
