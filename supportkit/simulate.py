"""Simulate a month of approvals so the scorecard has something to show. These are not results.

    python -m supportkit.simulate --engine claude-code

The engine drafts for real. Generated tickets repeat a few dozen messages, so each distinct message is drafted once
and reused. A simulated reviewer then decides, using the generator's true type.
"""
import argparse
import hashlib
import json
import random
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

from . import log
from .agent import handle
from .engines import ENGINES, EngineError, make_engine
from .synth import generate
from .taxonomy import TYPES

# Assumed outcomes (approved, edited, rejected) for a well-sorted draft, set to match the X-ray's assumptions.
SHARES = {"automate": [48, 22, 30], "assist": [20, 15, 65]}


def draft_all(tickets, engine, cache_dir, workers=8):
    """One draft per distinct message, kept on disk so a rerun is free."""
    distinct = {json.dumps(t["template"], ensure_ascii=False): t for t in tickets}
    key = hashlib.sha256((engine.fingerprint() + (Path(__file__).parent / "agent.py").read_text(encoding="utf-8")).encode()).hexdigest()[:16]
    path = Path(cache_dir) / f"{key}.json"
    results = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    todo = [k for k in distinct if k not in results]

    def one(k):
        return k, handle({**{f: distinct[k][f] for f in ("id", "from", "subject", "body")}, "date": distinct[k]["created"].date().isoformat()}, engine)

    try:
        with ThreadPoolExecutor(workers) as pool:
            for k, result in pool.map(one, todo):
                results[k] = result
    finally:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(results, ensure_ascii=False), encoding="utf-8")
    return results, len(distinct)


def month(engine, start, days, per_month=2600, seed=11, cache_dir="runs/month-drafts"):
    rng, events = random.Random(seed), []
    tickets = generate(start, days, per_month, seed)
    drafts, distinct = draft_all(tickets, engine, cache_dir)
    for t in tickets:
        result = drafts[json.dumps(t["template"], ensure_ascii=False)]
        at = t["created"].isoformat(timespec="seconds")
        if result["action"] == "escalate" or TYPES[t["type"]].fit == "human":
            decision, seconds = "escalated", rng.uniform(15, 50)
        elif result["type"] != t["type"]:
            decision, seconds = "rejected", rng.uniform(20, 70)
        else:
            decision = rng.choices(["approved", "edited", "rejected"], SHARES[TYPES[t["type"]].fit])[0]
            seconds = {"approved": rng.uniform(20, 60), "edited": rng.uniform(60, 180), "rejected": rng.uniform(20, 70)}[decision]
        # No cost: reused drafts would make a month look cheaper than it is.
        events += [{**log.drafted(t, result, at), "cost": None}, log.decided(t["id"], decision, seconds, (t["created"] + timedelta(minutes=30)).isoformat(timespec="seconds"))]
    return events, distinct


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--engine", choices=ENGINES, default="rules")
    p.add_argument("--model")
    args = p.parse_args()
    try:
        events, distinct = month(make_engine(args.engine, args.model), datetime(2026, 11, 1), 30)
    except EngineError as err:
        sys.exit(f"error: {err}. Finished drafts are kept, so run it again to continue.")
    path = Path("runs/simulated-log.jsonl")
    path.unlink(missing_ok=True)
    log.append(path, events)
    print(f"wrote {len(events):,} events to {path}, from {distinct} distinct messages")


if __name__ == "__main__":
    main()
