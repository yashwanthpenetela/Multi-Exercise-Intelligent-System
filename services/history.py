"""Workout history: each finished session is appended to a JSON-lines file."""
import json
import threading
import uuid
from datetime import datetime

import config

_lock = threading.Lock()


def save(mode, summary, coaching=None):
    entry = {
        "id": uuid.uuid4().hex[:12],
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "mode": mode,
        "model": summary.get("model"),
        "duration_seconds": summary.get("duration_seconds"),
        "repetitions": summary.get("repetitions", {}),
        "total_repetitions": summary.get("total_repetitions", 0),
        "form_score": summary.get("form_score"),
        "form_errors": summary.get("form_errors", {}),
        "calories": summary.get("calories"),
        "coaching_provider": (coaching or {}).get("provider"),
    }
    config.HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
    with _lock, open(config.HISTORY_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")
    return entry


def load(limit=50):
    if not config.HISTORY_PATH.exists():
        return []
    entries = []
    with _lock, open(config.HISTORY_PATH, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    entries.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    return list(reversed(entries))[:limit]


def clear():
    with _lock:
        config.HISTORY_PATH.unlink(missing_ok=True)
