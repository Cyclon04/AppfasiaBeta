import asyncio
import logging
import re
from typing import List
from sqlalchemy import text
from src.core.config import settings
from src.db.base import Base
from src.db.session import AsyncSessionLocal, engine
import src.models  # noqa: F401

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("seed_db")


def split_sql_statements(sql_content: str) -> List[str]:
    """
    Splits a multi-statement SQL script into individual statements,
    respecting single-quoted string literals and stripping line comments.
    """
    cleaned_lines: List[str] = []
    for line in sql_content.splitlines():
        stripped = line.strip()
        if stripped.startswith("--"):
            continue
        cleaned_lines.append(line)

    joined = "\n".join(cleaned_lines)
    statements: List[str] = []
    current: List[str] = []
    in_single_quote = False
    i = 0
    n = len(joined)

    while i < n:
        ch = joined[i]
        if ch == "'":
            if in_single_quote and i + 1 < n and joined[i + 1] == "'":
                current.append("''")
                i += 2
                continue
            in_single_quote = not in_single_quote
            current.append(ch)
        elif ch == ";" and not in_single_quote:
            stmt = "".join(current).strip()
            if stmt:
                statements.append(stmt)
            current = []
        else:
            current.append(ch)
        i += 1

    trailing = "".join(current).strip()
    if trailing:
        statements.append(trailing)

    return statements


async def seed_database() -> None:
    seed_sql_path = settings.BASE_DIR / "scripts" / "seed_data.sql"
    if not seed_sql_path.exists():
        logger.error("Seed script not found at %s", seed_sql_path)
        return

    logger.info("Reading seed script from %s", seed_sql_path)
    sql_content = seed_sql_path.read_text(encoding="utf-8")
    statements = split_sql_statements(sql_content)
    is_sqlite = str(engine.url).startswith("sqlite")

    if is_sqlite:
        from sqlalchemy import inspect as sa_inspect

        def _sync_sqlite_columns(sync_conn):
            inspector = sa_inspect(sync_conn)
            if "patients_state" in inspector.get_table_names():
                existing_cols = {
                    c["name"] for c in inspector.get_columns("patients_state")
                }
                if "pending_context_tags" not in existing_cols:
                    sync_conn.execute(
                        text(
                            "ALTER TABLE patients_state ADD COLUMN pending_context_tags JSON DEFAULT '[]' NOT NULL"
                        )
                    )
                if "pending_milestones" not in existing_cols:
                    sync_conn.execute(
                        text(
                            "ALTER TABLE patients_state ADD COLUMN pending_milestones JSON DEFAULT '[]' NOT NULL"
                        )
                    )

        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
            await conn.run_sync(_sync_sqlite_columns)

    async with AsyncSessionLocal() as session:
        try:
            executed = 0
            for stmt in statements:
                if is_sqlite:
                    upper_prefix = stmt.lstrip().upper()
                    if not upper_prefix.startswith("INSERT"):
                        continue
                    stmt = re.sub(r"::jsonb\b", "", stmt, flags=re.IGNORECASE)
                await session.execute(text(stmt))
                executed += 1
            await session.commit()
            logger.info(
                "Database successfully seeded (%d statements executed).", executed
            )
        except Exception as e:
            await session.rollback()
            logger.error("Failed to seed database: %s", str(e))
            raise
        finally:
            await engine.dispose()


if __name__ == "__main__":
    asyncio.run(seed_database())
