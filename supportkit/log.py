"""Append-only event log the scorecard reads. It holds no ticket text and no addresses."""
import json
import threading
from datetime import datetime, timezone
from pathlib import Path

DECISIONS = ("approved", "edited", "rejected", "escalated")
_lock = threading.Lock()


def drafted(ticket, result, at=None):
    return {"event": "drafted", "at": at or now(), "ticket": ticket["id"], "type": result["type"], "language": result["language"],
            "action": result["action"], "flags": len(result["flags"]), "engine": result["engine"], "cost": result["meta"].get("cost")}


def decided(ticket_id, decision, review_seconds, at=None):
    if decision not in DECISIONS:
        raise ValueError(f"unknown decision '{decision}'")
    return {"event": "decided", "at": at or now(), "ticket": ticket_id, "decision": decision, "review_seconds": round(review_seconds, 1)}


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def append(path, events):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with _lock, open(path, "a", encoding="utf-8") as f:
        f.writelines(json.dumps(e, ensure_ascii=False) + "\n" for e in events)


def read(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]
