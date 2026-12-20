"""命令行入口：python -m backend"""

from __future__ import annotations

import argparse

from .api import run_server
from .config import DEFAULT_HOST, DEFAULT_PORT
from .db import init_database


def main() -> None:
    parser = argparse.ArgumentParser(description="会序 · 企业内部会议管理系统服务")
    parser.add_argument("--host", default=DEFAULT_HOST, help="监听地址（默认 127.0.0.1）")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="监听端口（默认 8010）")
    parser.add_argument(
        "--reset-db",
        action="store_true",
        help="重建数据库并重新写入演示数据（会清空现有数据）",
    )
    args = parser.parse_args()
    if args.reset_db:
        path = init_database(seed=True, reset=True)
        print(f"数据库已重置：{path}")
    run_server(host=args.host, port=args.port)


if __name__ == "__main__":
    main()
