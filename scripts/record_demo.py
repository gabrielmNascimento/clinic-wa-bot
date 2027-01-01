import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.calendar_sync import FALLBACK_PATH, sync_appointment_to_calendar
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
DEMO_DB = ROOT / "data" / "customer_demo.db"


def print_banner(title: str):
    print("\n" + "=" * 70)
    print(f"  {title}")
    print("=" * 70 + "\n")


def main():
    # Clean previous demo state
    for p in (DEMO_DB, FALLBACK_PATH):
        if p.exists():
            p.unlink()

    print_banner("🏥 CLINIC WHATSAPP BOT & AI PILOT - CUSTOMER DEMO")
    print("Initializing demo environment...")
    
    config = load_clinic_config()
    appointments = json.loads(FIXTURES_PATH.read_text(encoding="utf-8"))

    print(f"Loaded Clinic: {config['display_name']} ({config['clinic_id']})")
    print(f"Timezone: {config['timezone']} | Locale: {config['locale']}")
    print(f"LGPD Mode: Non-clinical only (Collect medical data: {config['lgpd']['collect_medical_data']})\n")
    time.sleep(1)

    conn = get_connection(DEMO_DB)
    init_db(conn)
    seed_appointments(conn, config["clinic_id"], appointments)

    print_banner("STEP 1: Automated Reminder Trigger Windows (48h / 24h / No-Show)")
    rows = list_appointments(conn, config["clinic_id"])
    for apt in rows:
        if config["lgpd"]["require_whatsapp_consent"] and not apt["consent_whatsapp"]:
            print(f"[SKIP LGPD] Patient {apt['patient_name']} has no WhatsApp consent.")
            continue
        
        window = apt["status"]
        outbound_msg = format_outbound(config, apt)
        mark_reminder_sent(conn, apt["id"], window)
        
        print(f"📤 OUTBOUND to {apt['patient_name']} ({apt['phone']}) [Trigger: {window}]:")
        print(f"\"{outbound_msg}\"")
        print("-" * 60)
        time.sleep(1)

    print_banner("STEP 2: Patient WhatsApp Replies & State Machine Handling")
    events = [
        ("evt-demo-101", "apt-101", "1"),  # Ana confirms
        ("evt-demo-101", "apt-101", "1"),  # Duplicate webhook test (should be deduped)
        ("evt-demo-102", "apt-102", "2"),  # Marcos requests reschedule
        ("evt-demo-103", "apt-103", "tenho dor de dente severa"),  # Sofia asks clinical question -> human escalation
    ]

    by_id = {a["id"]: dict(a) for a in list_appointments(conn, config["clinic_id"])}

    for event_id, apt_id, reply_text in events:
        apt = by_id[apt_id]
        before_status = apt["status"]
        
        print(f"📥 INBOUND WEBHOOK [{event_id}] from {apt['patient_name']} ({apt['phone']}): \"{reply_text}\"")
        
        bot_reply = handle_reply(config, apt, reply_text)
        result = apply_webhook_reply(conn, event_id, apt_id, reply_text, apt["status"])

        if result["duplicate"]:
            print(f"   ⚡ [DEDUPED] Webhook {event_id} already processed. State unchanged (status={before_status}).")
        else:
            print(f"   🔄 State transition: {before_status} ➔ {apt['status']}")
            print(f"   🤖 BOT REPLY sent to patient:")
            print(f"      \"{bot_reply}\"")
        
        print("-" * 60)
        time.sleep(1)

    print_banner("STEP 3: Calendar Synchronization & Local Fallback")
    print("Syncing updated appointments to calendar (Offline Fallback Mode)...")
    os.environ["GOOGLE_CALENDAR_ENABLED"] = "false"

    final_rows = list_appointments(conn, config["clinic_id"])
    for row in final_rows:
        sync_res = sync_appointment_to_calendar(row, config)
        print(f"📅 Synced appointment {row['id']} ({row['patient_name']} - {row['status']}): mode={sync_res['mode']}")

    print(f"\n📂 Fallback records stored securely in outbox: {FALLBACK_PATH.relative_to(ROOT)}")
    time.sleep(1)

    print_banner("STEP 4: Final SQLite State & Audit Trail")
    for row in final_rows:
        print(
            f"  • ID: {row['id']} | Patient: {row['patient_name']:8s} | Service: {row['service']:22s} | "
            f"Status: {row['status']:20s} | Consent: {'Yes' if row['consent_whatsapp'] else 'No'}"
        )

    print("\n✅ Demo completed successfully! Ready for customer screen recording (OBS / Loom).\n")
    conn.close()


if __name__ == "__main__":
    main()
