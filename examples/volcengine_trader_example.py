#!/usr/bin/env python3
"""火山引擎交易器使用示例。"""

import asyncio
import sys
from pathlib import Path

# 添加项目根目录到Python路径
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from app.core.trader import Trader, TraderConfig
from app.config import settings
from app.utils.logger import logger


async def create_volcengine_trader():
    """创建并初始化使用火山引擎的交易器。"""
    print("\n" + "=" * 80)
    print("🎯 创建使用火山引擎DeepSeek API的交易器")
    print("=" * 80 + "\n")

    # 1. 检查火山引擎配置
    print("📋 检查火山引擎配置...")
    if not settings.VOLCENGINE_API_KEY.get_secret_value():
        print("  ❌ VOLCENGINE_API_KEY未设置")
        print("  请在.env文件中设置: VOLCENGINE_API_KEY=your_api_key_here")
        return None

    print(f"  ✅ API密钥已设置")
    print(f"  API端点: {settings.VOLCENGINE_BASE_URL}")
    print(f"  模型: {settings.VOLCENGINE_DEFAULT_MODEL}")

    # 2. 创建交易器配置
    print("\n⚙️ 创建交易器配置...")
    config = TraderConfig(
        trader_id="volcengine_trader_demo",
        name="火山引擎DeepSeek交易器演示",
        account_equity=1000.0,
        ai_provider="volcengine",  # 指定使用火山引擎
        execution_mode="paper",  # 模拟交易模式
        exchange_name="hyperliquid",  # 使用Hyperliquid交易所
        watch_symbols=["BTCUSDC", "ETHUSDC", "SOLUSDC"],
        candidate_coins=[
            {"symbol": "BTCUSDC", "sources": ["ai500"]},
            {"symbol": "ETHUSDC", "sources": ["ai500"]},
            {"symbol": "SOLUSDC", "sources": ["ai500"]},
        ],
        cycle_interval_seconds=180,  # 3分钟一个周期
        custom_strategy="",  # 可选：自定义策略
    )

    print(f"  ✅ 配置创建成功")
    print(f"     交易器ID: {config.trader_id}")
    print(f"     名称: {config.name}")
    print(f"     AI提供商: {config.ai_provider}")
    print(f"     初始资金: ${config.account_equity:.2f}")
    print(f"     交易模式: {config.execution_mode}")
    print(f"     交易所: {config.exchange_name}")
    print(f"     监控币种: {', '.join(config.watch_symbols)}")

    # 3. 创建交易器
    print("\n🏗️ 创建交易器...")
    trader = Trader(config)
    print("  ✅ 交易器创建成功")

    # 4. 初始化交易器
    print("\n🚀 初始化交易器...")
    try:
        await trader.initialize()
        print("  ✅ 交易器初始化成功")

        # 验证AI服务
        if trader.decision_engine:
            print(f"     决策引擎已创建")
            print(f"     AI服务Provider: {trader.decision_engine.ai_service.provider}")
            print(f"     AI服务Base URL: {trader.decision_engine.ai_service.base_url}")
            print(f"     AI服务Model: {trader.decision_engine.ai_service.model}")

    except Exception as e:
        print(f"  ❌ 交易器初始化失败: {e}")
        import traceback
        traceback.print_exc()
        return None

    # 5. 返回交易器
    print("\n" + "=" * 80)
    print("✅ 交易器创建并初始化成功！")
    print("=" * 80 + "\n")

    return trader


async def test_single_cycle(trader: Trader):
    """测试单个交易周期。"""
    print("\n" + "=" * 80)
    print("🔄 测试单个交易周期")
    print("=" * 80 + "\n")

    try:
        # 启动交易器
        await trader.start()
        print("✅ 交易器已启动\n")

        # 执行一个周期
        result = await trader.run_cycle()

        print("\n📊 周期执行结果:")
        print(f"  成功: {result.get('success', False)}")
        print(f"  周期号: {result.get('cycle_number')}")
        print(f"  决策数: {result.get('decisions_made', 0)}")
        print(f"  执行数: {result.get('executed_count', 0)}")
        print(f"  耗时: {result.get('duration_seconds', 0):.2f}秒")

        if 'error' in result:
            print(f"  错误: {result['error']}")

        # 显示决策详情
        if 'decisions' in result and result['decisions']:
            print("\n🎯 决策详情:")
            for i, decision in enumerate(result['decisions'], 1):
                print(f"  {i}. {decision.get('symbol')} - {decision.get('action')}")
                if decision.get('reasoning'):
                    print(f"     理由: {decision.get('reasoning')[:100]}...")

        # 停止交易器
        await trader.stop()
        print("\n✅ 交易器已停止")

    except Exception as e:
        print(f"\n❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()

    print("\n" + "=" * 80)
    print("✅ 测试完成！")
    print("=" * 80 + "\n")


if __name__ == "__main__":
    async def main():
        # 1. 创建交易器
        trader = await create_volcengine_trader()
        if not trader:
            print("\n❌ 交易器创建失败，退出")
            sys.exit(1)

        # 2. 询问是否测试单个周期
        print("💡 提示: 交易器已创建并初始化")
        print("   你可以:")
        print("   1. 运行单个交易周期进行测试")
        print("   2. 只查看交易器状态")
        print("   3. 退出\n")

        # 简单演示：运行单个周期
        print("🔄 开始运行单个交易周期测试...\n")
        await test_single_cycle(trader)

        # 3. 清理
        print("🧹 清理资源...")
        await trader.cleanup()
        print("✅ 清理完成\n")

        sys.exit(0)

    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\n⚠️ 程序被用户中断")
        sys.exit(130)
    except Exception as e:
        print(f"\n\n❌ 程序运行错误: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
