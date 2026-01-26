"""数据库初始化和测试脚本。

NoFX AI Trading System 数据库初始化脚本。
演示如何初始化数据库、运行迁移和测试CRUD操作。
"""

import asyncio
import logging
import sys
from pathlib import Path

# 添加项目根目录到Python路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from app.database import db_manager, init_database
from app.models.database import SystemConfig
from app.models.schemas import AIModelUpdate, ExchangeUpdate, TraderCreate, UserCreate
from app.services import crud

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


async def test_database_initialization():
    """测试数据库初始化。"""
    logger.info("=== 测试数据库初始化 ===")

    # 初始化数据库
    await init_database()
    logger.info("Database initialized successfully")


async def test_user_crud():
    """测试用户CRUD操作。"""
    logger.info("\n=== 测试用户CRUD ===")

    async with db_manager.get_session() as db:
        # 创建用户
        user_data = UserCreate(email="test@example.com", password="test123456")
        user = await crud.create_user(db, user_data)
        logger.info(f"User created: {user.id}, {user.email}")

        # 根据ID获取用户
        user_by_id = await crud.get_user_by_id(db, user.id)
        logger.info(f"User found by ID: {user_by_id.email if user_by_id else 'Not found'}")

        # 根据邮箱获取用户
        user_by_email = await crud.get_user_by_email(db, user.email)
        logger.info(f"User found by email: {user_by_email.id if user_by_email else 'Not found'}")

        # 验证密码
        is_valid = await crud.verify_user_password(user, "test123456")
        logger.info(f"Password verification: {is_valid}")

        return user


async def test_ai_model_crud(user_id: str):
    """测试AI模型CRUD操作。"""
    logger.info("\n=== 测试AI模型CRUD ===")

    async with db_manager.get_session() as db:
        # 创建/更新AI模型
        model_data = AIModelUpdate(enabled=True, api_key="sk-test-key-12345")
        model = await crud.update_ai_model(db, user_id, "deepseek", model_data)
        logger.info(f"AIModel created/updated: {model.id}, enabled={model.enabled}")

        # 获取用户的所有AI模型
        models = await crud.get_user_ai_models(db, user_id)
        logger.info(f"User AI models: {len(models)}")
        for m in models:
            logger.info(f"  - {m.id}: {m.name} ({m.provider})")


async def test_exchange_crud(user_id: str):
    """测试交易所CRUD操作。"""
    logger.info("\n=== 测试交易所CRUD ===")

    async with db_manager.get_session() as db:
        # 创建/更新交易所
        exchange_data = ExchangeUpdate(
            enabled=True,
            api_key="binance-api-key",
            secret_key="binance-secret-key",
            testnet=True,
        )
        exchange = await crud.update_exchange(db, user_id, "binance", exchange_data)
        logger.info(
            f"Exchange created/updated: {exchange.id}, enabled={exchange.enabled}, testnet={exchange.testnet}"
        )

        # 获取用户的所有交易所
        exchanges = await crud.get_user_exchanges(db, user_id)
        logger.info(f"User exchanges: {len(exchanges)}")
        for e in exchanges:
            logger.info(f"  - {e.id}: {e.name} ({e.type})")


async def test_trader_crud(user_id: str):
    """测试交易员CRUD操作。"""
    logger.info("\n=== 测试交易员CRUD ===")

    async with db_manager.get_session() as db:
        # 创建交易员
        trader_data = TraderCreate(
            name="My First AI Trader",
            ai_model_id="deepseek",
            exchange_id="binance",
            initial_balance=1000.0,
            scan_interval_minutes=3,
            custom_prompt="只在趋势明确时交易",
            override_base_prompt=False,
        )
        trader = await crud.create_trader(db, user_id, trader_data)
        logger.info(f"Trader created: {trader.id}, {trader.name}")
        logger.info(f"  AI Model: {trader.ai_model.name if trader.ai_model else 'N/A'}")
        logger.info(f"  Exchange: {trader.exchange.name if trader.exchange else 'N/A'}")

        # 获取用户的所有交易员
        traders = await crud.get_user_traders(db, user_id)
        logger.info(f"User traders: {len(traders)}")
        for t in traders:
            logger.info(
                f"  - {t.id}: {t.name} (running={t.is_running}, balance=${t.initial_balance})"
            )

        # 更新交易员状态
        updated_trader = await crud.update_trader_status(db, trader.id, user_id, True)
        logger.info(f"Trader status updated: is_running={updated_trader.is_running}")


async def test_system_config():
    """测试系统配置CRUD操作。"""
    logger.info("\n=== 测试系统配置CRUD ===")

    async with db_manager.get_session() as db:
        # 获取系统配置
        admin_mode = await crud.get_system_config(db, "admin_mode")
        logger.info(f"Admin mode: {admin_mode}")

        # 设置系统配置
        config = await crud.set_system_config(db, "test_key", "test_value")
        logger.info(f"System config set: {config.key} = {config.value}")

        # 获取所有系统配置
        all_configs = await crud.get_all_system_configs(db)
        logger.info(f"Total system configs: {len(all_configs)}")
        for key, value in list(all_configs.items())[:5]:  # 只显示前5个
            logger.info(f"  {key}: {value}")


async def main():
    """主函数。"""
    try:
        # 1. 初始化数据库
        await test_database_initialization()

        # 2. 测试用户CRUD
        user = await test_user_crud()

        # 3. 测试AI模型CRUD
        await test_ai_model_crud(user.id)

        # 4. 测试交易所CRUD
        await test_exchange_crud(user.id)

        # 5. 测试交易员CRUD
        await test_trader_crud(user.id)

        # 6. 测试系统配置
        await test_system_config()

        logger.info("\n=== 所有测试完成 ===")

    except Exception as e:
        logger.error(f"测试失败: {e}", exc_info=True)
    finally:
        # 关闭数据库连接
        await db_manager.close()
        logger.info("Database connection closed")


if __name__ == "__main__":
    asyncio.run(main())
