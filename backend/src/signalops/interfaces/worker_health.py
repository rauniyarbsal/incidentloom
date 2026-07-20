from __future__ import annotations

import asyncio
import sys

from sqlalchemy import text

from signalops.infrastructure.database.session import close_database, session_factory


async def check() -> int:
    try:
        async with session_factory() as session:
            await session.execute(text("SELECT 1"))
        return 0
    except Exception:
        return 1
    finally:
        await close_database()


if __name__ == "__main__":
    sys.exit(asyncio.run(check()))
