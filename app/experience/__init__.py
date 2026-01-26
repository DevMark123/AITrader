"""经验学习系统。

从 Hyperliquid 获取历史交易数据，使用 AI 分析生成交易经验。

主要功能：
- 自动获取 Hyperliquid 交易历史
- AI 分析交易数据，生成经验总结
- 本地缓存经验，支持自动更新

使用示例：
```python
from app.experience import create_experience_manager

# 创建管理器
manager = create_experience_manager()

# 设置 Hyperliquid Info 实例
manager.set_hyperliquid_info(info)

# 获取经验
experience = await manager.get_experience(address="0x...")
print(experience)

# 强制刷新
new_experience = await manager.refresh_now(address="0x...")
```
"""

from .manager import ExperienceManager, create_experience_manager
from .storage import ExperienceStorage
from .fetcher import HyperliquidTradeFetcher
from .analyzer import ExperienceAnalyzer

__all__ = [
    "ExperienceManager",
    "create_experience_manager",
    "ExperienceStorage",
    "HyperliquidTradeFetcher",
    "ExperienceAnalyzer",
]
