import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.clinic_config import load_clinic_config
from app.storage import (
    apply_webhook_reply,
    get_connection,
    init_db,
    list_appointments,
    mark_reminder_sent,
    seed_appointments,
)
from scripts.dry_run_demo import format_outbound, handle_reply

FIXTURES_PATH = ROOT / "fixtures" / "demo_appointments.json"
TEST_DB = ROOT / "data" / "day4_verify.db"


def main() -> None:
    if TEST_DB.exists():
        TEST_DB.unlink()

    config = load_clinic_config()
    appointments = json.loads(FIXTURES_PATH.read_text(encoding="utf-8"))

    conn = get_connection(TEST_DB)
    init_db(conn)
    seed_appointments(conn, config["clinic_id"], appointments)

    print("=== 1. Reminder Trigger Windows ===")
    for apt in list_appointments(conn, config["clinic_id"]):
        if config["lgpd"]["require_whatsapp_consent"] and not apt["consent_whatsapp"]:
            print(f"[SKIP LGPD] {apt['id']}")
            continue
        window = apt["status"]
        preview = format_outbound(config, apt).splitlines()[0]
        mark_reminder_sent(conn, apt["id"], window)
        print(f"[SENT {window}] {apt['id']} ({apt['patient_name']}): {preview}")

    print("\n=== 2. Replies + Dedupe Check ===")
    events = [
        ("evt-001", "apt-101", "1"),
        ("evt-001", "apt-101", "1"),  # duplicate webhook must be suppressed
        ("evt-002", "apt-102", "2"),
        ("evt-003", "apt-103", "tenho dor de dente"),  # escalates to human
    ]

    by_id = {a["id"]: dict(a) for a in list_appointments(conn, config["clinic_id"])}
    for event_id, apt_id, reply in events:
        apt = by_id[apt_id]
        before_status = apt["status"]
        bot_reply = handle_reply(config, apt, reply)
        result = apply_webhook_reply(conn, event_id, apt_id, reply, apt["status"])
        if result["duplicate"]:
            print(f"[DEDUPED] {event_id} on {apt_id} (kept status={before_status})")
        else:
            print(f"[APPLIED] {event_id} on {apt_id} reply={reply!r} -> {apt['status']} | bot={bot_reply!r}")

    print("\n=== 3. Final SQLite State ===")
    for row in list_appointments(conn, config["clinic_id"]):
        print(
            f"  {row['id']} | {row['patient_name']:6s} | status={row['status']:20s} | "
            f"last_window={row['last_reminder_window']}"
        )

    conn.close()


if __name__ == "__main__":
    main()
