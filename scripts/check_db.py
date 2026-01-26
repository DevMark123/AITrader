"""Simple database check.

Quick verification that database works.
"""

import asyncio
import sys
from pathlib import Path

# Add project root to Python path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))


async def main():
    """Check database."""
    from app.database import db_manager

    print("Checking database...")

    # Just initialize, don't create
    await db_manager.initialize()

    # Check if database exists by trying to query it
    from sqlalchemy import text
    from app.models.database import SystemConfig

    async with db_manager.get_session() as db:
        result = await db.execute(text("SELECT COUNT(*) FROM sqlite_master WHERE type='table'"))
        table_count = result.scalar()
        print(f"Database has {table_count} tables")

        if table_count > 0:
            print("Database is ready!")
        else:
            print("Database is empty. Run reset_db.py to create tables")

    await db_manager.close()


if __name__ == "__main__":
    asyncio.run(main())
