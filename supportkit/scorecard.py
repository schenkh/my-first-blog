"""Monthly scorecard from the agent's log.

    python -m supportkit.scorecard --log runs/agent-log.jsonl --month 2026-11 --xray runs/xray/summary.json --evals runs/evals/claude/summary.json
"""
import argparse
import json
import sys
from collections import Counter, defaultdict
from html import escape
from pathlib import Path

from . import log
from .report import bar, figures, page, table
from .taxonomy import TYPES

DEFAULT_MINUTES = 6.0


def score(events, month, minutes_by_type=None):
    """Hours saved = handling time avoided on replies that were used, minus all time spent reviewing."""
    drafts = {e["ticket"]: e for e in events if e["event"] == "drafted" and e["at"].startswith(month)}
    decisions = {e["ticket"]: e for e in events if e["event"] == "decided"}
    minutes_by_type = minutes_by_type or {}
    counts, types, days, saved = Counter(), defaultdict(Counter), Counter(), 0.0
    for tid, d in drafts.items():
        decision = decisions.get(tid)
        outcome = decision["decision"] if decision else "waiting"
        counts[outcome] += 1
        types[d["type"]][outcome] += 1
        days[d["at"][:10]] += 1
        if decision:
            if outcome in ("approved", "edited"):
                saved += minutes_by_type.get(d["type"], DEFAULT_MINUTES)
            saved -= decision["review_seconds"] / 60
    costs = [d["cost"] for d in drafts.values()]
    decided = sum(v for k, v in counts.items() if k != "waiting")
    return {"month": month, "volume": len(drafts), "decided": decided, "counts": dict(counts), "types": {k: dict(v) for k, v in types.items()},
            "used": counts["approved"] + counts["edited"], "hours_saved": saved / 60, "engines": sorted({d["engine"] for d in drafts.values()}),
            "flagged": sum(d["flags"] > 0 for d in drafts.values()), "cost": None if None in costs else sum(costs)}


def render(s, store, evals=None, simulated=False, measured=False, causes=None):
    """causes: request type -> {"change": what to change on the store, "status": Proposed, Agreed or Done}."""
    pct = lambda a, b: f"{a / b:.0%}" if b else "–"
    c = lambda k: s["counts"].get(k, 0)
    body = [f"<h1>{escape(store)}: support agent, {s['month']}</h1>"]
    if simulated:
        body.append(f'<p class="note"><strong>Simulated month.</strong> Fictional store, generated tickets and a simulated reviewer. {'The drafts come from the rules baseline, not Claude.' if s['engines'] == ['rules'] else 'Claude wrote the drafts; each distinct message was drafted once and reused.'} It shows what the monthly report contains, not results to expect.</p>')
    body.append(figures([(f"{s['volume']:,}", "tickets handled"), (pct(s["used"], s["decided"]), "answered with a draft"), (f"{c('escalated'):,}", "passed to a person"), (f"{s['hours_saved']:,.0f}", "hours saved, net of review")]))
    body.append("<h2>What happened to the drafts</h2>")
    names = [("approved", "Approved unchanged"), ("edited", "Edited, then approved"), ("escalated", "Passed to a person"), ("rejected", "Rejected"), ("waiting", "Still waiting")]
    top = max(s["counts"].values(), default=0)
    body.append(table([("Outcome", 0), ("", 0), ("Tickets", 1), ("Share", 1)], [[label, bar(c(k), top, f"{c(k):,} tickets"), f"{c(k):,}", pct(c(k), s["volume"])] for k, label in names if c(k)]))
    body.append("<h2>Accuracy on the test set</h2>")
    if evals:
        gate = {True: "passed", False: "did not pass", None: "gave no verdict on"}[evals["gate_passed"]]
        body.append(f"<p>{evals['passed']} of {evals['scored']} test cases passed ({evals['pass_rate']:.0%}) on {evals['date']}, with {evals['critical']} critical failures. The agent {gate} the release gate.</p>")
        if evals["engine"] not in s["engines"]:
            body.append(f'<p class="bad">The test run used the {escape(evals["engine"])} engine, but this month\'s drafts did not. Rerun the tests.</p>')
    else:
        body.append('<p class="bad">No test run was supplied for this month.</p>')
    body.append("<h2>By request type</h2>")
    rows = sorted(s["types"].items(), key=lambda kv: -sum(kv[1].values()))
    body.append(table([("Request type", 0), ("Tickets", 1), ("Used", 1), ("Rejected", 1), ("To a person", 1)],
                      [[TYPES[k].name, f"{sum(v.values()):,}", pct(v.get("approved", 0) + v.get("edited", 0), sum(v.values())), pct(v.get("rejected", 0), sum(v.values())), pct(v.get("escalated", 0), sum(v.values()))] for k, v in rows]))
    weak = [(k, v) for k, v in rows if TYPES[k].fit != "human" and sum(v.values()) >= 20]
    if weak:
        k, v = max(weak, key=lambda kv: kv[1].get("rejected", 0) / sum(kv[1].values()))
        if v.get("rejected"):
            body.append(f"<h2>Work on next</h2><p>{TYPES[k].name}: {pct(v['rejected'], sum(v.values()))} of drafts were rejected, the highest share of any type.</p>")
    asked = [(k, v) for k, v in rows if TYPES[k].fit != "human"][:5]
    if causes is not None and asked:
        note = lambda k: causes.get(k, {})
        body.append("<h2>Why customers wrote, and what would prevent it</h2><p>A drafted reply saves minutes. A ticket nobody has to send saves all of them.</p>")
        body.append(table([("Why they wrote", 0), ("Tickets", 1), ("Share", 1), ("Change to your store", 0), ("Status", 0)],
                          [[TYPES[k].name, f"{sum(v.values()):,}", pct(sum(v.values()), s["volume"]), escape(note(k).get("change", "No recommendation yet")), escape(note(k).get("status", ""))] for k, v in asked]))
    body.append("<h2>How hours saved is counted</h2><p>Usual handling time for each draft that was used, minus the time spent reviewing every draft, including rejected ones. "
                + ("Handling times come from the ticket X-ray." if measured else f"Handling time is assumed to be {DEFAULT_MINUTES:g} minutes, because no X-ray was supplied.") + "</p>")
    if s["cost"]:
        body.append(f"<p>Model cost this month: ${s['cost']:,.2f}.</p>")
    if s["flagged"]:
        body.append(f"<p>The automatic checks flagged {s['flagged']:,} drafts for extra care.</p>")
    return page(f"Support agent scorecard {s['month']}: {store}", "".join(body))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--log", default="runs/agent-log.jsonl")
    p.add_argument("--month", required=True, help="YYYY-MM")
    p.add_argument("--store", default="Harrowmint")
    p.add_argument("--xray", help="X-ray summary.json, for real handling times")
    p.add_argument("--evals", help="eval summary.json")
    p.add_argument("--causes", help="causes.json from the store folder: the store changes recommended for each request type")
    p.add_argument("--simulated", action="store_true")
    p.add_argument("--out", default="runs/scorecard.html")
    args = p.parse_args(argv)
    read = lambda path: json.loads(Path(path).read_text(encoding="utf-8")) if path else None
    try:
        events, xray, evals, causes = log.read(args.log), read(args.xray), read(args.evals), read(args.causes)
    except (OSError, ValueError) as err:
        sys.exit(f"error: {err}")
    result = score(events, args.month, {r["type"]: r["minutes"] for r in xray["rows"]} if xray else None)
    if not result["volume"]:
        sys.exit(f"error: the log has no drafts for {args.month}")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(result, args.store, evals, args.simulated, bool(xray), causes), encoding="utf-8")
    print(f"{result['volume']:,} tickets, {result['used']:,} drafts used, {result['hours_saved']:.0f} hours saved. Wrote {out}")


if __name__ == "__main__":
    main()
