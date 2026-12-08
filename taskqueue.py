"""SQLite-backed task queue with retries and expiring worker leases."""
from __future__ import annotations

import argparse
import json
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Any


class TaskQueue:
    def __init__(self, db_path: str = "queue.db") -> None:
        self.db_path = db_path
        if db_path != ":memory:":
            Path(db_path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path, timeout=30)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS tasks (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    status TEXT NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    max_attempts INTEGER NOT NULL DEFAULT 3,
                    run_at REAL NOT NULL,
                    locked_until REAL,
                    last_error TEXT,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                )
            """)
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_tasks_ready ON tasks(status, run_at, created_at)"
            )

    def enqueue(
        self, name: str, payload: dict[str, Any] | None = None,
        max_attempts: int = 3, delay: float = 0
    ) -> str:
        if not name.strip():
            raise ValueError("Task name cannot be empty")
        if max_attempts < 1:
            raise ValueError("max_attempts must be at least 1")
        now = time.time()
        task_id = str(uuid.uuid4())
        with self._connect() as connection:
            connection.execute(
                """INSERT INTO tasks
                (id, name, payload, status, max_attempts, run_at, created_at, updated_at)
                VALUES (?, ?, ?, 'queued', ?, ?, ?, ?)""",
                (task_id, name, json.dumps(payload or {}, ensure_ascii=False),
                 max_attempts, now + max(0, delay), now, now),
            )
        return task_id

    def reserve(self, lease_seconds: int = 60) -> dict[str, Any] | None:
        now = time.time()
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                """UPDATE tasks SET status='failed', locked_until=NULL,
                   last_error=COALESCE(last_error, 'worker lease expired'), updated_at=?
                   WHERE status='running' AND locked_until < ? AND attempts >= max_attempts""",
                (now, now),
            )
            row = connection.execute(
                """SELECT * FROM tasks
                WHERE ((status = 'queued' AND run_at <= ?)
                    OR (status = 'running' AND locked_until < ?))
                  AND attempts < max_attempts
                ORDER BY created_at LIMIT 1""",
                (now, now),
            ).fetchone()
            if row is None:
                return None
            attempts = row["attempts"] + 1
            connection.execute(
                """UPDATE tasks SET status='running', attempts=?, locked_until=?,
                   updated_at=? WHERE id=?""",
                (attempts, now + max(1, lease_seconds), now, row["id"]),
            )
            task = dict(row)
            task["attempts"] = attempts
            task["status"] = "running"
            task["payload"] = json.loads(task["payload"])
            return task

    def ack(self, task_id: str) -> bool:
        with self._connect() as connection:
            cursor = connection.execute(
                """UPDATE tasks SET status='done', locked_until=NULL, updated_at=?
                WHERE id=? AND status='running'""",
                (time.time(), task_id),
            )
            return cursor.rowcount == 1

    def fail(self, task_id: str, error: str, base_delay: float = 2) -> bool:
        now = time.time()
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT attempts, max_attempts FROM tasks WHERE id=? AND status='running'",
                (task_id,),
            ).fetchone()
            if row is None:
                return False
            retry = row["attempts"] < row["max_attempts"]
            delay = max(0, base_delay) * (2 ** max(0, row["attempts"] - 1))
            connection.execute(
                """UPDATE tasks SET status=?, run_at=?, locked_until=NULL,
                   last_error=?, updated_at=? WHERE id=?""",
                ("queued" if retry else "failed", now + delay, error[:1000], now, task_id),
            )
            return retry

    def stats(self) -> dict[str, int]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT status, COUNT(*) AS amount FROM tasks GROUP BY status"
            ).fetchall()
        result = {"queued": 0, "running": 0, "done": 0, "failed": 0}
        result.update({row["status"]: row["amount"] for row in rows})
        return result

    def list_tasks(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT id, name, status, attempts, max_attempts, last_error "
                "FROM tasks ORDER BY created_at DESC LIMIT ?",
                (max(1, min(limit, 200)),),
            ).fetchall()
        return [dict(row) for row in rows]


def main() -> None:
    parser = argparse.ArgumentParser(description="SQLite task queue")
    parser.add_argument("--db", default="queue.db", help="SQLite database path")
    sub = parser.add_subparsers(dest="command", required=True)
    enqueue = sub.add_parser("enqueue")
    enqueue.add_argument("--name", required=True)
    enqueue.add_argument("--payload", default="{}")
    enqueue.add_argument("--max-attempts", type=int, default=3)
    sub.add_parser("stats")
    listing = sub.add_parser("list")
    listing.add_argument("--limit", type=int, default=20)
    args = parser.parse_args()
    queue = TaskQueue(args.db)
    if args.command == "enqueue":
        task_id = queue.enqueue(args.name, json.loads(args.payload), args.max_attempts)
        print(task_id)
    elif args.command == "stats":
        print(json.dumps(queue.stats(), indent=2))
    else:
        print(json.dumps(queue.list_tasks(args.limit), indent=2))


if __name__ == "__main__":
    main()
