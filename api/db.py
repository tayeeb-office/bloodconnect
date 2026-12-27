"""Open the SQLite database. The tables are in docs/schema.sql."""
import os
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def database_path() -> Path:
    return Path(os.environ.get("BLOODCONNECT_DB", ROOT / "bloodconnect.db"))


def connect(path=None) -> sqlite3.Connection:
    # FastAPI may open and close one request's connection in different threads.
    db = sqlite3.connect(path or database_path(), timeout=30, check_same_thread=False)
    db.execute("PRAGMA foreign_keys = ON")
    return db


def create_tables(db: sqlite3.Connection) -> None:
    db.executescript((ROOT / "docs" / "schema.sql").read_text(encoding="utf-8"))


def rows(db: sqlite3.Connection, sql: str, values=()) -> list[dict]:
    """Query result as a list of dictionaries."""
    cursor = db.execute(sql, values)
    names = [column[0] for column in cursor.description]
    return [dict(zip(names, row)) for row in cursor]
