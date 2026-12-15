"""Revocación compartida por los servidores HTTP y HTTPS."""
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "data" / "users_sessions.sqlite3"


def revision(email, revoke=False):
    with sqlite3.connect(DB_PATH, timeout=5) as db:
        db.execute("CREATE TABLE IF NOT EXISTS revisions (email TEXT PRIMARY KEY, version INTEGER NOT NULL)")
        if revoke:
            db.execute("INSERT INTO revisions VALUES (?, 1) ON CONFLICT(email) DO UPDATE SET version=version+1", (email.casefold(),))
        row = db.execute("SELECT version FROM revisions WHERE email=?", (email.casefold(),)).fetchone()
        return row[0] if row else 0
