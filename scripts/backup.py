"""SQLite 在线备份与恢复工具（数据库综合实验：数据库备份/恢复）。

用法：
    python scripts/backup.py backup
    python scripts/backup.py backup --output backups/my-backup.db
    python scripts/backup.py list
    python scripts/backup.py restore --file backups/meeting-YYYYMMDD-HHMMSS.db --yes

说明：
    * 备份使用 SQLite 官方在线备份 API，可在服务运行时执行；会执行 integrity_check。
    * 恢复前会自动为当前数据库生成一份 pre-restore 安全备份。
    * 恢复时请先停止正在运行的服务，恢复完成后再启动。
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.config import database_path  # noqa: E402

BACKUP_DIR = ROOT / "backups"
REQUIRED_TABLES = {
    "departments",
    "users",
    "rooms",
    "meetings",
    "meeting_participants",
    "attendances",
    "meeting_minutes",
    "action_items",
    "notifications",
    "user_sessions",
}


def _source_uri(path: Path) -> str:
    return path.resolve().as_uri() + "?mode=ro"


def _check_database(path: Path) -> None:
    uri = _source_uri(path)
    conn = sqlite3.connect(uri, uri=True)
    try:
        result = conn.execute("PRAGMA integrity_check").fetchone()[0]
        if result != "ok":
            raise RuntimeError(f"完整性检查失败：{result}")
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        missing = REQUIRED_TABLES - tables
        if missing:
            raise RuntimeError("备份文件不是本系统的数据库，缺少表：" + ", ".join(sorted(missing)))
    finally:
        conn.close()


def backup(db: Path, output: Path | None) -> Path:
    if not db.exists():
        raise FileNotFoundError(f"数据库文件不存在：{db}")
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    output = output or (BACKUP_DIR / f"meeting-{datetime.now().strftime('%Y%m%d-%H%M%S')}.db")
    output = output.expanduser().resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    if output == db.resolve():
        raise ValueError("备份文件不能覆盖正在使用的数据库")
    src = sqlite3.connect(_source_uri(db), uri=True)
    dst = sqlite3.connect(str(output))
    try:
        src.backup(dst)
        dst.commit()
    finally:
        dst.close()
        src.close()
    _check_database(output)
    return output


def list_backups() -> list[Path]:
    if not BACKUP_DIR.exists():
        return []
    return sorted(BACKUP_DIR.glob("*.db"), key=lambda p: p.stat().st_mtime, reverse=True)


def restore(db: Path, backup_file: Path, *, yes: bool) -> Path:
    backup_file = backup_file.expanduser().resolve()
    if not backup_file.exists():
        raise FileNotFoundError(f"备份文件不存在：{backup_file}")
    _check_database(backup_file)
    safety = None
    if db.exists():
        safety = backup(db, BACKUP_DIR / f"pre-restore-{datetime.now().strftime('%Y%m%d-%H%M%S')}.db")
    if not yes:
        if not sys.stdin.isatty():
            raise RuntimeError("非交互模式请添加 --yes 以确认恢复")
        answer = input(
            f"将用备份 {backup_file.name} 覆盖当前数据库 {db}。\n"
            f"（当前数据库已自动备份：{safety.name if safety else '无'}）\n确认恢复？输入 yes 继续："
        )
        if answer.strip().lower() != "yes":
            raise RuntimeError("已取消恢复")
    db.parent.mkdir(parents=True, exist_ok=True)
    src = sqlite3.connect(_source_uri(backup_file), uri=True)
    dst = sqlite3.connect(str(db))
    try:
        src.backup(dst)
        dst.commit()
    finally:
        dst.close()
        src.close()
    # 清理可能残留的 WAL/SHM 辅助文件（恢复后 SQLite 会按需重建）
    for suffix in ("-wal", "-shm"):
        extra = Path(str(db) + suffix)
        if extra.exists():
            extra.unlink()
    _check_database(db)
    return safety or db


def main() -> None:
    parser = argparse.ArgumentParser(description="会序会议管理系统数据库备份与恢复")
    parser.add_argument("--db", type=Path, default=None, help="数据库路径（默认 database/meeting.db）")
    sub = parser.add_subparsers(dest="command", required=True)
    backup_parser = sub.add_parser("backup", help="在线备份数据库")
    backup_parser.add_argument("--output", type=Path, default=None, help="备份文件输出路径")
    sub.add_parser("list", help="列出 backups 目录中的备份")
    restore_parser = sub.add_parser("restore", help="从备份恢复数据库（请先停止服务）")
    restore_parser.add_argument("--file", type=Path, required=True, help="备份文件路径")
    restore_parser.add_argument("--yes", action="store_true", help="跳过交互确认")
    args = parser.parse_args()
    db = (args.db or database_path()).expanduser().resolve()

    if args.command == "backup":
        path = backup(db, args.output)
        print(f"备份成功：{path}（{path.stat().st_size} 字节，已通过 integrity_check）")
    elif args.command == "list":
        backups = list_backups()
        if not backups:
            print("暂无备份文件。")
        for path in backups:
            stamp = datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S")
            print(f"{stamp}  {path.stat().st_size:>10} 字节  {path}")
    elif args.command == "restore":
        safety = restore(db, args.file, yes=args.yes)
        print(f"恢复成功：{db}")
        if safety and safety != db:
            print(f"恢复前的安全备份：{safety}")


if __name__ == "__main__":
    main()
