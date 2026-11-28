"""Copy a stopped local SQLite instance into an empty, migrated PostgreSQL database."""

import argparse
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import func, select, text

from app import models  # noqa: F401
from app.config import get_settings
from app.database import Base, make_engine


def copy_records(source, target):
    """Copy all application tables atomically, refusing an occupied destination."""
    tables = Base.metadata.sorted_tables
    counts = {}
    with source.connect() as src, target.begin() as dst:
        if target.dialect.name == "postgresql":
            names = ", ".join(dst.dialect.identifier_preparer.quote(t.name) for t in tables)
            dst.execute(text(f"LOCK TABLE {names} IN ACCESS EXCLUSIVE MODE"))
        if any(dst.scalar(select(func.count()).select_from(t)) for t in tables):
            raise ValueError("Destination contains application data; refusing to overwrite or merge it.")
        for table in tables:
            rows = [dict(row) for row in src.execute(select(table)).mappings()]
            if table.name == "graph_outbox":
                for row in rows:
                    row.update(status="PENDING", attempts=0, error=None)
            for offset in range(0, len(rows), 500):
                dst.execute(table.insert(), rows[offset : offset + 500])
            counts[table.name] = len(rows)
            if dst.scalar(select(func.count()).select_from(table)) != len(rows):
                raise ValueError(f"Count verification failed for {table.name}; transaction rolled back.")
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path("context.db"))
    args = parser.parse_args()
    source_path = args.source.resolve(strict=True)
    settings = get_settings()
    if not settings.database_url.startswith("postgresql"):
        raise ValueError("Set DATABASE_URL to the destination PostgreSQL instance first.")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    backup = source_path.with_name(f"{source_path.stem}-before-postgres-{stamp}.db")
    with sqlite3.connect(f"{source_path.as_uri()}?mode=ro", uri=True) as original:
        with sqlite3.connect(backup) as snapshot:
            original.backup(snapshot)
            if snapshot.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise ValueError("SQLite snapshot integrity check failed.")
    backup.chmod(0o600)
    print(f"SQLite backup: {backup}")
    command.upgrade(Config(str(Path(__file__).parents[1] / "alembic.ini")), "head")
    source = make_engine(f"sqlite:///{backup}")
    target = make_engine(settings.database_url)
    try:
        for name, count in copy_records(source, target).items():
            print(f"{name}: {count} copied and verified")
    finally:
        source.dispose()
        target.dispose()
    print("Migration committed. Start the backend to synchronize the queued graph records into Neo4j.")


if __name__ == "__main__":
    main()
