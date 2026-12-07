"""Отдельная база для секретов 2FA (TOTP) и резервных кодов."""
import json
import sqlite3
from pathlib import Path
from typing import List, Optional, Set, Union

DB_PATH = Path(__file__).resolve().parent / "twofa.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS twofa (
    username TEXT PRIMARY KEY,
    secret TEXT NOT NULL DEFAULT '',
    enabled INTEGER NOT NULL DEFAULT 0,
    recovery_hashes TEXT NOT NULL DEFAULT '[]',
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
)
"""


def _connect() -> sqlite3.Connection:
    connection = sqlite3.connect(str(DB_PATH), timeout=10)
    connection.row_factory = sqlite3.Row
    return connection


def init() -> None:
    with _connect() as db:
        db.execute(SCHEMA)


def get(username: str) -> dict:
    init()
    with _connect() as db:
        row = db.execute("SELECT * FROM twofa WHERE username=?", (username,)).fetchone()
    if not row:
        return {"username": username, "secret": "", "enabled": False, "recovery_hashes": []}
    return {
        "username": row["username"],
        "secret": row["secret"],
        "enabled": bool(row["enabled"]),
        "recovery_hashes": json.loads(row["recovery_hashes"] or "[]"),
    }


def save(username: str, secret: str, enabled: bool, recovery_hashes: List[str]) -> None:
    init()
    with _connect() as db:
        db.execute(
            "INSERT INTO twofa (username, secret, enabled, recovery_hashes, updated_at) "
            "VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP) "
            "ON CONFLICT(username) DO UPDATE SET secret=excluded.secret, "
            "enabled=excluded.enabled, recovery_hashes=excluded.recovery_hashes, "
            "updated_at=CURRENT_TIMESTAMP",
            (username, secret, 1 if enabled else 0, json.dumps(recovery_hashes)),
        )


def clear(username: str) -> None:
    init()
    with _connect() as db:
        db.execute("DELETE FROM twofa WHERE username=?", (username,))


def migrate(config: dict) -> int:
    """Перенести секреты из config.yaml в базу (однократно)."""
    moved = 0
    users = ((config.get("security") or {}).get("users") or [])
    changed = False
    for item in users:
        secret = item.pop("totp_secret", None)
        enabled = item.pop("totp_enabled", None)
        hashes = item.pop("recovery_hashes", None)
        if secret:
            save(item.get("username", ""), secret, bool(enabled), list(hashes or []))
            moved += 1
            changed = True
    if changed:
        import yaml

        path = Path(__file__).resolve().parent / "config.yaml"
        with open(path, "w", encoding="utf-8") as handle:
            yaml.safe_dump(config, handle, allow_unicode=True, sort_keys=False)
    return moved
