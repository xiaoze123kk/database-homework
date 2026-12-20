"""运行配置。所有可调参数均支持环境变量覆盖。"""

from __future__ import annotations

import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = ROOT_DIR / "database" / "meeting.db"
FRONTEND_DIST = ROOT_DIR / "frontend" / "dist"
SCHEMA_PATH = ROOT_DIR / "database" / "schema.sql"

DEFAULT_HOST = os.getenv("MEETING_HOST", "127.0.0.1")
DEFAULT_PORT = int(os.getenv("MEETING_PORT", "8010"))
TOKEN_TTL_HOURS = int(os.getenv("MEETING_TOKEN_TTL_HOURS", "24"))
MAX_BODY_BYTES = int(os.getenv("MEETING_MAX_BODY_BYTES", str(1024 * 1024)))


def database_path() -> Path:
    raw = os.getenv("MEETING_DB_PATH")
    if not raw:
        return DEFAULT_DB_PATH
    p = Path(raw).expanduser()
    return p if p.is_absolute() else (ROOT_DIR / p)


def allowed_origins() -> set[str]:
    raw = os.getenv(
        "MEETING_CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    )
    return {item.strip() for item in raw.split(",") if item.strip()}
