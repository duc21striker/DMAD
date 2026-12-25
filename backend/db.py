"""DMAD database: one small SQLite file, no extra software needed."""
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "dmad.sqlite3"

SCHEMA = """
CREATE TABLE IF NOT EXISTS enquiries (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at  TEXT NOT NULL,
    name        TEXT NOT NULL,
    email       TEXT NOT NULL,
    phone       TEXT NOT NULL DEFAULT '',
    business    TEXT NOT NULL DEFAULT '',
    interest    TEXT NOT NULL DEFAULT '',
    message     TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'new',
    ip_hash     TEXT NOT NULL DEFAULT '',
    user_agent  TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_enquiries_created ON enquiries (created_at DESC);
"""

def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with closing(connect()) as conn:
        conn.executescript(SCHEMA)
        conn.commit()

def add_enquiry(data, ip_hash="", user_agent=""):
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with closing(connect()) as conn:
        cur = conn.execute(
            "INSERT INTO enquiries (created_at, name, email, phone, business, interest, message, ip_hash, user_agent) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (now, data["name"], data["email"], data["phone"], data["business"],
             data["interest"], data["message"], ip_hash, user_agent[:300]),
        )
        conn.commit()
        return cur.lastrowid

def list_enquiries(limit=200):
    with closing(connect()) as conn:
        rows = conn.execute(
            "SELECT id, created_at, name, email, phone, business, interest, message, status "
            "FROM enquiries ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]

def update_enquiry_status(enquiry_id, new_status):
    with closing(connect()) as conn:
        conn.execute(
            "UPDATE enquiries SET status = ? WHERE id = ?",
            (new_status, enquiry_id)
        )
        conn.commit()