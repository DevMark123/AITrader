import sqlite3

# 启用 WAL 模式
db_path = 'ai_trader.db'

try:
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    # 启用 WAL 模式
    cursor.execute("PRAGMA journal_mode=WAL")
    result = cursor.fetchone()
    print(f"WAL 模式: {result[0]}")

    # 检查锁状态
    cursor.execute("PRAGMA lock_status")
    lock_status = cursor.fetchall()
    print(f"锁状态: {lock_status}")

    conn.close()
    print("完成")
except Exception as e:
    print(f"错误: {e}")
