"""Small things the agent has to remember between restarts: who its owner is, and which answers to
delete from the chats later. Never what anyone wrote, and nothing from the vault."""
import json
import sqlite3
import time
from pathlib import Path

TABLES = """
CREATE TABLE IF NOT EXISTS note (name TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS wipe (id TEXT PRIMARY KEY, jid TEXT NOT NULL, at REAL NOT NULL);
"""


class Store:
    def __init__(self, path: Path):
        self.path = path
        with self._db() as db:
            db.executescript(TABLES)
        path.chmod(0o600)

    def _db(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA secure_delete = ON")  # overwrite what is deleted
        return db

    def note(self, name: str) -> str:
        with self._db() as db:
            row = db.execute("SELECT value FROM note WHERE name = ?", (name,)).fetchone()
            return row["value"] if row else ""

    def set_note(self, name: str, value: str) -> None:
        with self._db() as db:
            db.execute("INSERT OR REPLACE INTO note VALUES (?, ?)", (name, value))

    def people(self, who: str) -> list[str]:
        """WhatsApp ids of the "owner" or the "agent"."""
        return json.loads(self.note(who) or "[]")

    def set_people(self, who: str, ids: list[str]) -> None:
        self.set_note(who, json.dumps(ids))

    # Vault answers to delete from the chat later: only the message's id and who it went to.
    def wipe_later(self, id: str, jid: str) -> None:
        with self._db() as db:
            db.execute("INSERT OR REPLACE INTO wipe VALUES (?, ?, ?)", (id, jid, time.time()))

    def to_wipe(self, age: float) -> list[dict]:
        now = time.time()
        with self._db() as db:
            db.execute("DELETE FROM wipe WHERE at < ?", (now - 2 * 86400,))  # WhatsApp no longer allows it
            return [dict(r) for r in db.execute("SELECT * FROM wipe WHERE at < ?", (now - age,))]

    def wiped(self, id: str) -> None:
        with self._db() as db:
            db.execute("DELETE FROM wipe WHERE id = ?", (id,))

    def forget_agent(self) -> None:
        with self._db() as db:
            db.execute("DELETE FROM wipe")
            db.execute("DELETE FROM note WHERE name IN ('agent', 'met', 'groups')")
