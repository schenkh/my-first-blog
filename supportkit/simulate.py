"""Simulate a month of approvals so the scorecard has something to show.

The rules engine drafts; a simulated reviewer decides using the generator's true type. These are not results.
"""
import random
from datetime import datetime, timedelta
from pathlib import Path

from . import log
from .agent import handle
from .engines import RulesEngine
from .synth import generate
from .taxonomy import TYPES

SHARES = {"automate": [48, 22, 30], "assist": [20, 15, 65]}


def month(start, days, per_month=2600, seed=11):
    rng, engine, events = random.Random(seed), RulesEngine(), []
    for t in generate(start, days, per_month, seed):
        ticket = {**t, "date": t["created"].date().isoformat()}
        result = handle(ticket, engine)
        at = t["created"].isoformat(timespec="seconds")
        if result["action"] == "escalate" or TYPES[t["type"]].fit == "human":
            decision, seconds = "escalated", rng.uniform(15, 50)
        elif result["type"] != t["type"]:
            decision, seconds = "rejected", rng.uniform(20, 70)
        else:  # assumed shares, set so that use matches the X-ray's assumptions
            decision = rng.choices(["approved", "edited", "rejected"], SHARES[TYPES[t["type"]].fit])[0]
            seconds = {"approved": rng.uniform(20, 60), "edited": rng.uniform(60, 180), "rejected": rng.uniform(20, 70)}[decision]
        events += [log.drafted(ticket, result, at), log.decided(t["id"], decision, seconds, (t["created"] + timedelta(minutes=30)).isoformat(timespec="seconds"))]
    return events


def main():
    path = Path("runs/simulated-log.jsonl")
    path.unlink(missing_ok=True)
    events = month(datetime(2026, 11, 1), 30)
    log.append(path, events)
    print(f"wrote {len(events):,} events to {path}")


if __name__ == "__main__":
    main()
