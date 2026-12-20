"""初始化 / 重置 SQLite 数据库。

用法：
    python scripts/init_db.py            # 数据库或表不存在时建库
    python scripts/init_db.py --reset    # 重建数据库并重新写入演示数据（会清空现有数据）
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.config import database_path  # noqa: E402
from backend.db import connect, init_database  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="初始化会序会议管理系统数据库")
    parser.add_argument("--reset", action="store_true", help="删除现有数据库并重新写入演示数据")
    args = parser.parse_args()

    path = database_path()
    if args.reset:
        init_database(path, seed=True, reset=True)
        print(f"数据库已重置并写入演示数据：{path}")
    elif not path.exists():
        init_database(path, seed=True)
        print(f"数据库已创建并写入演示数据：{path}")
    else:
        # 已存在时确保模式完整（schema 使用 IF NOT EXISTS，不会破坏已有数据）
        init_database(path, seed=True)
        print(f"数据库已存在，模式检查完成：{path}")

    conn = connect(path)
    try:
        counts = {}
        for table in (
            "users",
            "departments",
            "rooms",
            "meetings",
            "meeting_participants",
            "attendances",
            "meeting_minutes",
            "notifications",
        ):
            try:
                counts[table] = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            except sqlite3.Error:
                counts[table] = 0
    finally:
        conn.close()
    print("数据概况：" + "，".join(f"{name} {count}" for name, count in counts.items()))


if __name__ == "__main__":
    main()
