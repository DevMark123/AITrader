"""Clean and initialize database script."""

import os
import sys
from pathlib import Path

# Add project root to Python path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

# Remove database files
db_files = list(project_root.glob("ai_trader.db*"))
for f in db_files:
    print(f"Removing {f}...")
    f.unlink()

print("Initializing database...")

# Import all models to ensure they're registered with Base.metadata
from app.models.database import (
    User,
    AIModel,
    Exchange,
    Trader,
    SystemConfig
)

import asyncio
from app.database import db_manager


async def init():
    await db_manager.initialize()
    await db_manager.create_tables()
    await db_manager.init_default_data()
    await db_manager.close()


asyncio.run(init())

print("Database initialized successfully!")
