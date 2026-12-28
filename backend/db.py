"""DMAD database: one small SQLite file, no extra software needed."""
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

DB_PATH = Path(os.environ.get("DMAD_DB_PATH") or Path(__file__).resolve().parent / "dmad.sqlite3")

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
CREATE TABLE IF NOT EXISTS contact_requests (
    request_id  TEXT PRIMARY KEY,
    created_at  TEXT NOT NULL,
    enquiry_id  INTEGER NOT NULL REFERENCES enquiries(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_contact_requests_created ON contact_requests (created_at);
"""

def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with closing(connect()) as conn:
        conn.executescript(SCHEMA)
        conn.commit()

def get_recent_request(request_id, window_minutes=10):
    cutoff = (datetime.now(timezone.utc) - timedelta(minutes=window_minutes)).isoformat(timespec="seconds")
    with closing(connect()) as conn:
        row = conn.execute(
            "SELECT enquiry_id FROM contact_requests WHERE request_id = ? AND created_at >= ?",
            (request_id, cutoff),
        ).fetchone()
        return row["enquiry_id"] if row else None

def add_enquiry(data, ip_hash="", user_agent="", request_id=None, window_minutes=10):
    now_dt = datetime.now(timezone.utc)
    now = now_dt.isoformat(timespec="seconds")
    cutoff = (now_dt - timedelta(minutes=window_minutes)).isoformat(timespec="seconds")
    with closing(connect()) as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("DELETE FROM contact_requests WHERE created_at < ?", (cutoff,))
        if request_id:
            existing = conn.execute(
                "SELECT enquiry_id FROM contact_requests WHERE request_id = ?",
                (request_id,),
            ).fetchone()
            if existing:
                conn.commit()
                return existing["enquiry_id"], False
        cur = conn.execute(
            "INSERT INTO enquiries (created_at, name, email, phone, business, interest, message, ip_hash, user_agent) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (now, data["name"], data["email"], data["phone"], data["business"],
             data["interest"], data["message"], ip_hash, user_agent[:300]),
        )
        enquiry_id = cur.lastrowid
        if request_id:
            conn.execute(
                "INSERT INTO contact_requests (request_id, created_at, enquiry_id) VALUES (?, ?, ?)",
                (request_id, now, enquiry_id),
            )
        conn.commit()
        return enquiry_id, True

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