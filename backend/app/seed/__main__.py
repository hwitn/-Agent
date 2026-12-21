"""种子数据 CLI（阶段 3h）。

用法：
    python -m app.seed                  # 幂等加载种子（依赖迁移已建表）
    python -m app.seed --create-all     # 先按模型建表，再加载（SQLite / 测试库用）

密码：环境变量 SEED_USER_PASSWORD，默认 Seed@123456。
"""

from __future__ import annotations

import argparse
import asyncio
import json

from app.db.base import Base
from app.db.session import AsyncSessionLocal, engine
from app.seed.loader import load_all


async def _run(create_all: bool) -> None:
    if create_all:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    async with AsyncSessionLocal() as session:
        summary = await load_all(session)
        await session.commit()

    print(json.dumps(summary.as_dict(), ensure_ascii=False, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description="加载 TicketAgent 种子数据（幂等）")
    parser.add_argument(
        "--create-all",
        action="store_true",
        help="先按 ORM 模型建表，再加载种子（仅用于 SQLite / 测试库）",
    )
    args = parser.parse_args()
    asyncio.run(_run(create_all=args.create_all))


if __name__ == "__main__":
    main()
