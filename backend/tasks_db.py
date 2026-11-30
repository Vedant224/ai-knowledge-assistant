from contextlib import closing
import logging
import sqlite3
from typing import Any

import config

logger = logging.getLogger(__name__)

_CREATE_TASKS_SQL = """
CREATE TABLE IF NOT EXISTS tasks (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    title    TEXT NOT NULL,
    due_date TEXT
);
"""


def init_db() -> None:
    """Create the SQLite tasks table if it does not already exist."""
    config.SQLITE_PATH.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(str(config.SQLITE_PATH))) as conn:
        with conn:
            conn.execute(_CREATE_TASKS_SQL)
    logger.debug("Initialized SQLite tasks database at %s", config.SQLITE_PATH)


def insert_task(title: str, due_date: str | None = None) -> dict[str, Any]:
    """Insert a task into SQLite and return its id, title, and due_date."""
    clean_title = title.strip()
    if not clean_title:
        raise ValueError("Task title must not be empty.")

    clean_due_date = due_date.strip() if due_date and due_date.strip() else None
    init_db()

    with closing(sqlite3.connect(str(config.SQLITE_PATH))) as conn:
        with conn:
            cursor = conn.execute(
                "INSERT INTO tasks (title, due_date) VALUES (?, ?)",
                (clean_title, clean_due_date),
            )
            task_id = cursor.lastrowid

    if task_id is None:
        raise RuntimeError("SQLite failed to return a task id after insert.")

    logger.info("Inserted task id=%s title=%r due_date=%r", task_id, clean_title, clean_due_date)
    return {
        "id": int(task_id),
        "title": clean_title,
        "due_date": clean_due_date,
    }
