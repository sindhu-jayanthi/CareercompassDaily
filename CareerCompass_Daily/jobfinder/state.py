import json
from pathlib import Path
from threading import Lock

ROOT = Path(__file__).resolve().parents[1]
STATE_DIR = ROOT / "state"
STATE_FILE = STATE_DIR / "sent_jobs.json"
_LOCK = Lock()

def load_sent_ids() -> set[str]:
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        return set(data.get("sent_ids", []))
    except (FileNotFoundError, json.JSONDecodeError, AttributeError):
        return set()

def save_sent_ids(ids: set[str]) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    temp = STATE_FILE.with_suffix(".tmp")
    temp.write_text(json.dumps({"sent_ids": sorted(ids)}, indent=2), encoding="utf-8")
    temp.replace(STATE_FILE)

def mark_sent(ids: list[str]) -> None:
    with _LOCK:
        save_sent_ids(load_sent_ids().union(ids))
