import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.calendar_sync import FALLBACK_PATH, sync_appointment_to_calendar
from app.clinic_config import load_clinic_config
from app.storage import get_connection, init_db, list_appointments, seed_appointments

FIXTURES_PATH = ROOT / "fixtures" / "demo_appointments.json"
TEST_DB = ROOT / "data" / "day5_verify.db"


def main() -> None:
    for p in (TEST_DB, FALLBACK_PATH):
        if p.exists():
            p.unlink()

    config = load_clinic_config()
    appointments = json.loads(FIXTURES_PATH.read_text(encoding="utf-8"))

    conn = get_connection(TEST_DB)
    init_db(conn)
    seed_appointments(conn, config["clinic_id"], appointments)
    rows = list_appointments(conn, config["clinic_id"])

    print("=== 1. Default Offline Fallback (No Google Creds) ===")
    os.environ["GOOGLE_CALENDAR_ENABLED"] = "false"
    for row in rows[:2]:
        res = sync_appointment_to_calendar(row, config)
        print(f"  {row['id']} ({row['patient_name']}) -> mode={res['mode']} synced={res['synced']}")

    print("\n=== 2. Simulated Calendar Outage (Enabled=True, Missing Creds) ===")
    os.environ["GOOGLE_CALENDAR_ENABLED"] = "true"
    os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = "/tmp/nonexistent-creds.json"
    res = sync_appointment_to_calendar(rows[2], config)
    print(f"  {rows[2]['id']} ({rows[2]['patient_name']}) -> mode={res['mode']} synced={res['synced']}")

    print("\n=== 3. Fallback File Check ===")
    saved = json.loads(FALLBACK_PATH.read_text(encoding="utf-8"))
    print(f"  Saved {len(saved)} fallback calendar event(s) to {FALLBACK_PATH.name}")
    for ev in saved:
        reason = f" | reason={ev['fallback_reason']}" if "fallback_reason" in ev else ""
        print(f"  - {ev['appointment_id']}: {ev['summary']} ({ev['date']} {ev['time']}){reason}")

    conn.close()


if __name__ == "__main__":
    main()
