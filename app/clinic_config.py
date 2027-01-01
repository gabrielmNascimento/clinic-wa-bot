import json
import os
from pathlib import Path
from typing import Any, Dict

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent.parent / "clinics" / "demo-clinic.json"


def load_clinic_config(path: str | Path | None = None) -> Dict[str, Any]:
    config_path = Path(path or os.getenv("CLINIC_CONFIG_PATH", DEFAULT_CONFIG_PATH))
    if not config_path.exists():
        raise FileNotFoundError(f"Clinic config not found: {config_path}")

    data = json.loads(config_path.read_text(encoding="utf-8"))

    if not data.get("non_clinical_only", False):
        raise ValueError("Safety check failed: non_clinical_only must be true.")

    return data
