"""Reset database script.

WARNING: This will delete all data!
Use this to start fresh with a clean database.
"""

import os
import sys
from pathlib import Path

# Add project root to Python path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

print("=" * 60)
print("  NoFX Database Reset")
print("=" * 60)
print()
print("[WARNING] This will DELETE all database data!")
print()

# Check if database file exists
db_file = Path("nofx.db")
if db_file.exists():
    print(f"Found existing database: {db_file.absolute()}")
    print()
    response = input("Do you want to delete it? (yes/no): ").strip().lower()

    if response == "yes":
        print()
        print("[1] Deleting old database file...")
        os.remove(db_file)
        print("    [OK] Database file deleted")
    else:
        print("    [CANCEL] Reset cancelled")
        sys.exit(0)
else:
    print("No existing database found")
    print()

# Initialize new database
print()
print("[2] Creating new database...")

import asyncio
from app.database import db_manager


async def reset():
    await db_manager.initialize()
    await db_manager.create_all()
    await db_manager.init_default_data()
    await db_manager.close()


asyncio.run(reset())

print("    [OK] New database created")

print()
print("=" * 60)
print("  SUCCESS: Database has been reset!")
print("=" * 60)
print()
print("You can now run: test_crud.bat")
print()
