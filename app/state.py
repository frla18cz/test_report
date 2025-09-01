from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict


STATE_PATH = Path("data/state.json")


def default_state() -> Dict[str, Any]:
    return {
        "settings": {
            "delimiter": ",",   # ',', ';', or '\t'
            "encoding": "utf-8",
            "has_header": True,
        },
        "last_upload_path": None,
    }


def ensure_dirs() -> None:
    Path("data/uploads").mkdir(parents=True, exist_ok=True)
    Path("data/reports").mkdir(parents=True, exist_ok=True)
    if not STATE_PATH.exists():
        save_state(default_state())


def load_state() -> Dict[str, Any]:
    ensure_dirs()
    if STATE_PATH.exists():
        try:
            return json.loads(STATE_PATH.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return default_state()
    return default_state()


def save_state(state: Dict[str, Any]) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, indent=2), encoding="utf-8")

