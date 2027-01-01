import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.clinic_config import load_clinic_config

FIXTURES_PATH = ROOT / "fixtures" / "demo_appointments.json"


def format_outbound(config: dict, apt: dict) -> str:
    templates = config["messages"]
    clinic_name = config["display_name"]
    status = apt["status"]

    if status == "pending_48h":
        key = "reminder_48h"
    elif status == "pending_24h":
        key = "reminder_24h"
    elif status == "no_show_candidate":
        key = "no_show_recall"
    else:
        return f"[SKIP] No template for status '{status}' ({apt['id']})"

    return templates[key].format(
        patient_name=apt["patient_name"],
        service=apt["service"],
        date=apt["date"],
        time=apt["time"],
        clinic_name=clinic_name,
        reschedule_url=f"https://example.local/remarcar/{apt['id']}",
    )


def handle_reply(config: dict, apt: dict, reply: str) -> str:
    templates = config["messages"]
    if reply == "1":
        apt["status"] = "confirmed"
        return templates["confirmed"].format(
            patient_name=apt["patient_name"],
            date=apt["date"],
            time=apt["time"],
        )
    if reply == "2":
        apt["status"] = "reschedule_requested"
        return templates["reschedule_link"].format(
            patient_name=apt["patient_name"],
            reschedule_url=f"https://example.local/remarcar/{apt['id']}",
        )
    apt["status"] = "escalated_human"
    return config["escalation"]["fallback_message"]


def main():
    parser = argparse.ArgumentParser(description="Offline clinic WhatsApp dry-run runner")
    parser.add_argument("--dry-run", action="store_true", help="Log payloads without calling WhatsApp API")
    parser.add_argument("--simulate-replies", action="store_true", help="Simulate 1/2/unknown replies")
    args = parser.parse_args()

    if not args.dry_run:
        print("Safety stop: pass --dry-run during local prototype testing.")
        sys.exit(1)

    config = load_clinic_config()
    appointments = json.loads(FIXTURES_PATH.read_text(encoding="utf-8"))

    print(f"=== DRY-RUN MODE | Clinic: {config['clinic_id']} ({config['timezone']}) ===\n")

    for apt in appointments:
        if config["lgpd"]["require_whatsapp_consent"] and not apt.get("consent_whatsapp"):
            print(f"[LGPD SKIP] {apt['id']} ({apt['patient_name']}) - missing WhatsApp consent\n")
            continue

        msg = format_outbound(config, apt)
        print(f"OUTBOUND -> {apt['phone']} ({apt['patient_name']} | {apt['status']})")
        print(msg)
        print("-" * 60)

        if args.simulate_replies:
            sample_reply = {"apt-101": "1", "apt-102": "2", "apt-103": "tenho dor de dente"}.get(apt["id"], "1")
            response = handle_reply(config, apt, sample_reply)
            print(f"INBOUND  <- {apt['patient_name']}: {sample_reply}")
            print(f"NEW STATE: {apt['status']}")
            print(f"BOT REPLY: {response}")
            print("=" * 60)


if __name__ == "__main__":
    main()
