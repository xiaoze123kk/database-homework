"""SQLite 连接、初始化和事务工具。"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from .config import SCHEMA_PATH, database_path


def connect(path: str | Path | None = None) -> sqlite3.Connection:
    db_file = Path(path) if path is not None else database_path()
    db_file.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_file), timeout=10, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


@contextmanager
def transaction(conn: sqlite3.Connection, *, immediate: bool = False) -> Iterator[sqlite3.Connection]:
    """显式事务；with 块正常结束提交，异常时回滚。"""
    conn.execute("BEGIN IMMEDIATE" if immediate else "BEGIN")
    try:
        yield conn
    except BaseException:
        conn.rollback()
        raise
    else:
        conn.commit()


def init_database(
    path: str | Path | None = None,
    *,
    seed: bool = True,
    reset: bool = False,
) -> Path:
    """创建数据库结构并可选写入演示数据。返回数据库文件路径。"""
    db_file = Path(path) if path is not None else database_path()
    if reset:
        for candidate in (db_file, Path(str(db_file) + "-wal"), Path(str(db_file) + "-shm")):
            if candidate.exists():
                candidate.unlink()
    db_file.parent.mkdir(parents=True, exist_ok=True)
    conn = connect(db_file)
    try:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA synchronous = NORMAL")
        schema = SCHEMA_PATH.read_text(encoding="utf-8")
        conn.executescript(schema)
        if seed:
            from .seed import seed_database

            existing = conn.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"]
            if existing == 0:
                seed_database(conn)
        conn.execute("PRAGMA optimize")
    finally:
        conn.close()
    return db_file


def row_dict(row: sqlite3.Row | None) -> dict | None:
    return dict(row) if row is not None else None


def rows_dict(rows: list[sqlite3.Row]) -> list[dict]:
    return [dict(row) for row in rows]
