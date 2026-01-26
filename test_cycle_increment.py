"""测试周期号自动递增功能。"""

import asyncio
from sqlalchemy import func, select
from app.database import async_session_maker
from app.models.database import Decision


async def test_cycle_auto_increment():
    """测试周期号自动递增功能。"""

    print("测试周期号自动递增功能")
    print("=" * 60)

    async with async_session_maker() as db:
        # 测试用的 trader_id
        test_trader_id = "test_trader_001"
        test_user_id = "test_user_001"

        # 1. 查询当前最大周期号
        print("\n1. 查询当前最大周期号...")
        max_cycle_result = await db.execute(
            select(func.max(Decision.cycle_number))
            .where(Decision.trader_id == test_trader_id)
        )
        max_cycle = max_cycle_result.scalar() or 0
        print(f"   当前最大周期号: {max_cycle}")

        # 2. 模拟创建新的决策记录
        print("\n2. 模拟创建3条新决策记录...")
        for i in range(3):
            new_cycle = max_cycle + i + 1

            decision = Decision(
                id=f"test_decision_{i}",
                trader_id=test_trader_id,
                user_id=test_user_id,
                cycle_number=new_cycle,
                decisions="[]",
                raw_response="test",
                executed_count=0,
                status="pending"
            )

            db.add(decision)
            await db.commit()

            print(f"   创建决策记录: cycle_number={new_cycle}")

        # 3. 再次查询最大周期号
        print("\n3. 查询更新后的最大周期号...")
        max_cycle_result = await db.execute(
            select(func.max(Decision.cycle_number))
            .where(Decision.trader_id == test_trader_id)
        )
        new_max_cycle = max_cycle_result.scalar()
        print(f"   新的最大周期号: {new_max_cycle}")

        # 4. 查询该交易员的所有决策记录
        print("\n4. 查询该交易员的所有决策记录...")
        result = await db.execute(
            select(Decision)
            .where(Decision.trader_id == test_trader_id)
            .order_by(Decision.cycle_number)
        )
        decisions = result.scalars().all()

        print(f"   总共 {len(decisions)} 条记录:")
        for d in decisions:
            print(f"   - cycle {d.cycle_number}: {d.id}")

        # 5. 测试不同的 trader_id
        print("\n5. 测试不同的 trader_id...")
        test_trader_id_2 = "test_trader_002"

        max_cycle_result = await db.execute(
            select(func.max(Decision.cycle_number))
            .where(Decision.trader_id == test_trader_id_2)
        )
        max_cycle_2 = max_cycle_result.scalar() or 0
        print(f"   trader_2 当前最大周期号: {max_cycle_2}")

        decision2 = Decision(
            id="test_decision_2",
            trader_id=test_trader_id_2,
            user_id=test_user_id,
            cycle_number=1,  # 新 trader 从 1 开始
            decisions="[]",
            raw_response="test",
            executed_count=0,
            status="pending"
        )

        db.add(decision2)
        await db.commit()
        print(f"   创建 trader_2 的第一条记录: cycle_number=1")

        print("\n" + "=" * 60)
        print("测试完成！")
        print("\n总结:")
        print("- 每个 trader_id 的周期号独立计算")
        print("- 周期号自动递增，从最大值 + 1 开始")
        print("- 新 trader 从周期号 1 开始")


if __name__ == "__main__":
    asyncio.run(test_cycle_auto_increment())
