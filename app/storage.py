import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "clinic_bot.db"


def get_connection(db_path: str | Path | None = None) -> sqlite3.Connection:
    path = Path(db_path or DEFAULT_DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS appointments (
            id TEXT PRIMARY KEY,
            clinic_id TEXT NOT NULL,
            patient_name TEXT NOT NULL,
            phone TEXT NOT NULL,
            service TEXT NOT NULL,
            date TEXT NOT NULL,
            time TEXT NOT NULL,
            status TEXT NOT NULL,
            consent_whatsapp INTEGER NOT NULL DEFAULT 0,
            last_reminder_window TEXT,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS processed_webhooks (
            event_id TEXT PRIMARY KEY,
            appointment_id TEXT NOT NULL,
            reply_text TEXT NOT NULL,
            outcome_status TEXT NOT NULL,
            processed_at TEXT NOT NULL
        );
        """
    )
    conn.commit()


def seed_appointments(conn: sqlite3.Connection, clinic_id: str, appointments: Iterable[Dict[str, Any]]) -> None:
    now = datetime.now(timezone.utc).isoformat()
    for apt in appointments:
        conn.execute(
            """
            INSERT INTO appointments (
                id, clinic_id, patient_name, phone, service, date, time,
                status, consent_whatsapp, last_reminder_window, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?)
            ON CONFLICT(id) DO NOTHING
            """,
            (
                apt["id"],
                clinic_id,
                apt["patient_name"],
                apt["phone"],
                apt["service"],
                apt["date"],
                apt["time"],
                apt["status"],
                1 if apt.get("consent_whatsapp") else 0,
                now,
            ),
        )
    conn.commit()


def list_appointments(conn: sqlite3.Connection, clinic_id: str) -> List[Dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM appointments WHERE clinic_id = ? ORDER BY id",
        (clinic_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def mark_reminder_sent(conn: sqlite3.Connection, appointment_id: str, window_label: str) -> None:
    now = datetime.now(timezone.utc).isoformat()
    conn.execute(
        "UPDATE appointments SET last_reminder_window = ?, updated_at = ? WHERE id = ?",
        (window_label, now, appointment_id),
    )
    conn.commit()


def apply_webhook_reply(
    conn: sqlite3.Connection,
    event_id: str,
    appointment_id: str,
    reply_text: str,
    new_status: str,
) -> Dict[str, Any]:
    existing = conn.execute(
        "SELECT * FROM processed_webhooks WHERE event_id = ?",
        (event_id,),
    ).fetchone()
    if existing:
        return {"duplicate": True, "record": dict(existing)}

    now = datetime.now(timezone.utc).isoformat()
    conn.execute(
        "UPDATE appointments SET status = ?, updated_at = ? WHERE id = ?",
        (new_status, now, appointment_id),
    )
    conn.execute(
        """
        INSERT INTO processed_webhooks (event_id, appointment_id, reply_text, outcome_status, processed_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (event_id, appointment_id, reply_text, new_status, now),
    )
    conn.commit()
    return {
        "duplicate": False,
        "record": {
            "event_id": event_id,
            "appointment_id": appointment_id,
            "reply_text": reply_text,
            "outcome_status": new_status,
        },
    }
