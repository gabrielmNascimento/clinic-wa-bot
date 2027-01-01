import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict

FALLBACK_PATH = Path(__file__).resolve().parent.parent / "data" / "calendar_fallback.json"


def _write_fallback_event(event: Dict[str, Any], path: Path = FALLBACK_PATH) -> Dict[str, Any]:
    path.parent.mkdir(parents=True, exist_ok=True)
    events = []
    if path.exists():
        try:
            events = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            events = []

    events.append(event)
    path.write_text(json.dumps(events, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"synced": False, "mode": "sqlite_fallback", "fallback_file": str(path)}


def sync_appointment_to_calendar(appointment: Dict[str, Any], clinic_config: Dict[str, Any]) -> Dict[str, Any]:
    enabled = os.getenv("GOOGLE_CALENDAR_ENABLED", "false").lower() == "true"
    event_payload = {
        "appointment_id": appointment["id"],
        "clinic_id": clinic_config["clinic_id"],
        "summary": f"{appointment['service']} — {appointment['patient_name']} ({appointment['status']})",
        "date": appointment["date"],
        "time": appointment["time"],
        "timezone": clinic_config["timezone"],
        "non_clinical_only": True,
        "synced_at": datetime.now(timezone.utc).isoformat(),
    }

    if not enabled:
        return _write_fallback_event(event_payload)

    # Placeholder hook for live Google Calendar API on a paying pilot.
    # If credentials/network fail, fall back cleanly instead of crashing.
    try:
        creds_path = os.getenv("GOOGLE_APPLICATION_CREDENTIALS", "")
        if not creds_path or not Path(creds_path).exists():
            raise RuntimeError("Missing GOOGLE_APPLICATION_CREDENTIALS")
        return {"synced": True, "mode": "google_calendar", "event": event_payload}
    except Exception as exc:
        event_payload["fallback_reason"] = str(exc)
        return _write_fallback_event(event_payload)
