"""
Windows快速测试工具 - 图形化菜单

双击运行即可测试决策验证逻辑
"""

import os
import json
import sys


def clear_screen():
    """清屏"""
    os.system('cls' if os.name == 'nt' else 'clear')


def print_menu():
    """打印菜单"""
    clear_screen()
    print("=" * 80)
    print(" " * 25 + "AI决策引擎测试工具")
    print("=" * 80)
    print()
    print("请选择测试模式:")
    print()
    print("  1. 测试预设决策 (开仓)")
    print("  2. 测试预设决策 (平仓)")
    print("  3. 测试预设决策 (观望)")
    print("  4. 自定义决策JSON")
    print("  5. 完整AI测试 (需要API key)")
    print("  0. 退出")
    print()


def test_preset_open():
    """测试预设开仓决策"""
    decision_json = {
        "symbol": "BTCUSDT",
        "action": "open_long",
        "position_size_usd": 8000.0,
        "leverage": 10,
        "confidence": 75,
        "reasoning": "BTC突破关键阻力位，成交量放大",
        "stop_loss": 90000.0,
        "take_profit": 95000.0,
        "risk_usd": 200.0
    }
    validate_and_print(decision_json, "预设开仓决策 (BTC)")


def test_preset_close():
    """测试预设平仓决策"""
    decision_json = {
        "symbol": "ETHUSDT",
        "action": "close_long",
        "position_size_usd": 5000.0,
        "leverage": 10,
        "confidence": 85,
        "reasoning": "ETH获利3.59%，到达阻力位，平仓锁定利润",
        "stop_loss": None,
        "take_profit": None,
        "risk_usd": None
    }
    validate_and_print(decision_json, "预设平仓决策 (ETH)")


def test_preset_wait():
    """测试预设观望决策"""
    decision_json = {
        "symbol": "SOLUSDT",
        "action": "wait",
        "position_size_usd": 0,
        "leverage": 10,
        "confidence": 50,
        "reasoning": "SOL横盘震荡，缺乏明确信号，保持观望",
        "stop_loss": None,
        "take_profit": None,
        "risk_usd": None
    }
    validate_and_print(decision_json, "预设观望决策 (SOL)")


def test_custom_json():
    """测试自定义JSON"""
    print("\n请输入决策JSON (格式示例):")
    print(json.dumps({
        "symbol": "BTCUSDT",
        "action": "open_long",
        "position_size_usd": 8000.0,
        "leverage": 10,
        "confidence": 75
    }, indent=2))
    print("\n输入JSON (完成后按回车):")
    print("-" * 40)

    lines = []
    while True:
        try:
            line = input()
            if line.strip() == "":
                break
            lines.append(line)
        except EOFError:
            break

    if not lines:
        print("\n❌ 未输入任何内容")
        input("\n按回车返回...")
        return

    decision_json_str = "\n".join(lines)

    try:
        decision_json = json.loads(decision_json_str)
        validate_and_print(decision_json, "自定义决策")
    except json.JSONDecodeError as e:
        print(f"\n❌ JSON解析失败: {e}")
        input("\n按回车返回...")


def validate_and_print(decision_data, title):
    """验证并打印结果"""
    print("\n" + "=" * 80)
    print(f"测试: {title}")
    print("=" * 80)

    # 显示输入数据
    print("\n📥 输入决策:")
    if isinstance(decision_data, dict):
        print(json.dumps(decision_data, ensure_ascii=False, indent=2))
    else:
        for i, d in enumerate(decision_data, 1):
            print(f"\n决策 #{i}:")
            print(json.dumps(d, ensure_ascii=False, indent=2))

    # 转换为列表
    if isinstance(decision_data, dict):
        decisions_list = [decision_data]
    else:
        decisions_list = decision_data

    # 转换为TradingDecision对象
    from app.core.decision_engine import TradingDecision, DecisionEngine

    decisions = []
    parse_errors = []

    for i, data in enumerate(decisions_list, 1):
        try:
            decision = TradingDecision(**data)
            decisions.append(decision)
            print(f"\n✅ 决策 #{i} 解析成功: {decision.symbol} - {decision.action}")
        except Exception as e:
            error_msg = f"决策 #{i} 解析失败: {e}"
            parse_errors.append(error_msg)
            print(f"\n❌ {error_msg}")

    # 验证决策
    if decisions:
        print("\n" + "-" * 80)
        print("开始验证...")
        print("-" * 80)

        engine = DecisionEngine(ai_provider="deepseek", ai_api_key="dummy")

        valid_decisions, errors = engine._validate_decisions(
            decisions=decisions,
            account_equity=10000.0,
            btc_eth_leverage=10,
            altcoin_leverage=10,
            current_positions=[]
        )

        # 显示验证结果
        print(f"\n📊 验证结果:")
        print(f"  原始决策数: {len(decisions)}")
        print(f"  有效决策数: {len(valid_decisions)}")
        print(f"  验证错误数: {len(errors)}")

        if parse_errors:
            print(f"\n❌ 解析错误:")
            for error in parse_errors:
                print(f"  - {error}")

        if errors:
            print(f"\n❌ 验证错误:")
            for i, error in enumerate(errors, 1):
                print(f"  {i}. {error}")

        if valid_decisions:
            print(f"\n✅ 有效决策 (将通过并执行):")
            for i, decision in enumerate(valid_decisions, 1):
                print(f"\n  决策 #{i}:")
                print(f"    币种: {decision.symbol}")
                print(f"    操作: {decision.action}")
                print(f"    仓位: ${decision.position_size_usd:.2f}")
                print(f"    杠杆: {decision.leverage}x")
                print(f"    信心度: {decision.confidence}")
                if decision.stop_loss:
                    print(f"    止损: ${decision.stop_loss:.2f}")
                if decision.take_profit:
                    print(f"    止盈: ${decision.take_profit:.2f}")
                if decision.risk_usd:
                    print(f"    风险: ${decision.risk_usd:.2f}")
        else:
            print(f"\n⚠️  警告: 没有有效决策，所有决策都被过滤掉了！")
            print(f"\n💡 常见问题:")
            print(f"  - 仓位过小 (测试模式最小: $1000)")
            print(f"  - 风险过大 (测试模式最大: $500)")
            print(f"  - 信心度过低 (测试模式建议: ≥60)")
    else:
        print("\n❌ 没有成功解析的决策")

    print("\n" + "=" * 80)
    input("\n按回车返回...")


def test_full_ai():
    """完整AI测试"""
    print("\n" + "=" * 80)
    print("完整AI决策测试")
    print("=" * 80)
    print("\n⚠️  需要设置DEEPSEEK_API_KEY环境变量")
    print("\n检查环境变量...")

    api_key = os.environ.get("DEEPSEEK_API_KEY")
    if not api_key:
        print("❌ 未找到DEEPSEEK_API_KEY环境变量")
        print("\n设置方法:")
        print("  1. 临时设置: set DEEPSEEK_API_KEY=your-key-here")
        print("  2. 永久设置: 系统属性 -> 环境变量 -> 新建")
        input("\n按回车返回...")
        return

    print(f"✅ 找到API key: {api_key[:10]}...{api_key[-4:]}")

    print("\n开始测试...")
    print("(这可能需要10-30秒)")

    try:
        import asyncio
        from test_decision import test_decision_with_mock_data

        asyncio.run(test_decision_with_mock_data())

    except Exception as e:
        print(f"\n❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()

    input("\n按回车返回...")


def main():
    """主函数"""
    while True:
        print_menu()
        choice = input("请输入选择 (0-5): ").strip()

        if choice == "1":
            test_preset_open()
        elif choice == "2":
            test_preset_close()
        elif choice == "3":
            test_preset_wait()
        elif choice == "4":
            test_custom_json()
        elif choice == "5":
            test_full_ai()
        elif choice == "0":
            print("\n再见!")
            break
        else:
            print("\n❌ 无效选择，请重试")
            input("\n按回车继续...")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n程序已中断")
    except Exception as e:
        print(f"\n❌ 发生错误: {e}")
        import traceback
        traceback.print_exc()
        input("\n按回车退出...")
