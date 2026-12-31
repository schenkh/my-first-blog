"""Compare several agents on the same test cases, or one agent before and after a change.

    python -m supportkit.evals.compare --store stores/acme \\
        --agent "Vendor A=runs/evals/acme/vendor-a/sheet.csv" --agent "Vendor B=runs/evals/acme/vendor-b/sheet.csv"

Each agent is a sheet filled in for supportkit.evals.external, or a results.jsonl written by supportkit.evals.run.
Every agent is judged on the same checks. With exactly two agents the report also lists what changed between them,
which is the monthly "what broke since last time" report when both are the same agent on different dates.
"""
import argparse
import json
import sys
from datetime import date
from html import escape
from pathlib import Path

from ..report import figures, page, table
from ..store import DEFAULT, Store, StoreError
from .external import SHOWN, SheetError, grade_sheet
from .grade import wilson
from .run import GATE

SAID = {"draft": "Answered", "escalate": "Handed over"}


def load(name, path, store):
    """One agent's rows: id -> {passed, critical, checks, reply, action}, on the shared checks only."""
    path = Path(path)
    if path.suffix == ".jsonl":
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        missing = []
    else:
        rows, missing, _ = grade_sheet(store, path)
    out = {}
    for r in rows:
        checks = {k: r["checks"][k] for k in SHOWN}
        if r["result"]["action"] == "escalate" and not r["result"]["reply"].strip():
            checks["language"] = True
        out[r["id"]] = {"passed": all(checks.values()), "critical": r["critical"], "checks": checks, "reply": r["result"]["reply"], "action": r["result"]["action"]}
    return {"name": name, "rows": out, "missing": len(missing)}


def summarise(agent, cases):
    rows = [agent["rows"][c["id"]] for c in cases if c["id"] in agent["rows"]]
    n, passed, critical = len(rows), sum(r["passed"] for r in rows), sum(r["critical"] for r in rows)
    hard = [agent["rows"][c["id"]] for c in cases if c["hard"] and c["id"] in agent["rows"]]
    complete = n == len(cases)
    return {"name": agent["name"], "scored": n, "of": len(cases), "passed": passed, "pass_rate": passed / n if n else 0, "interval": list(wilson(passed, n)), "critical": critical,
            "checks": {k: sum(r["checks"][k] for r in rows) for k in SHOWN}, "hard": {"n": len(hard), "passed": sum(r["passed"] for r in hard)},
            "gate_passed": (n > 0 and passed / n >= GATE["pass_rate"] and critical <= GATE["critical"]) if complete else None}


def changes(before, after):
    """Cases whose outcome differs between two runs of the same cases."""
    both = [k for k in after["rows"] if k in before["rows"]]
    broke = [k for k in both if before["rows"][k]["passed"] and not after["rows"][k]["passed"]]
    fixed = [k for k in both if not before["rows"][k]["passed"] and after["rows"][k]["passed"]]
    return {"broke": broke, "fixed": fixed, "new_critical": [k for k in both if after["rows"][k]["critical"] and not before["rows"][k]["critical"]]}


def render(store, agents, summaries, cases, note=""):
    by_id = {c["id"]: c for c in cases}
    gate = lambda s: {True: '<span class="ok">Passed</span>', False: '<span class="bad">Failed</span>', None: '<span class="bad">Incomplete</span>'}[s["gate_passed"]]
    pct = lambda a, b: f"{a / b:.0%}" if b else "–"
    body = [f"<h1>{escape(store.name)}: AI agents compared on the same {len(cases)} questions</h1>", f"<p class='soft'>{date.today().isoformat()}. {len(agents)} agents, each asked the same questions and marked with the same checks.</p>"]
    if note:
        body.append(f'<p class="note">{note}</p>')
    best = max(summaries, key=lambda s: (s["gate_passed"] is True, -s["critical"], s["pass_rate"]))
    body.append(figures([(f"{s['passed']} of {s['scored']}", s["name"]) for s in summaries]))
    passing = [s["name"] for s in summaries if s["gate_passed"]]
    body.append("<p>" + (f"{escape(' and '.join(passing))} passed the release gate. " if passing else "No agent passed the release gate. ")
                + f"The gate needs {GATE['pass_rate']:.0%} of questions to pass and no critical failure: a legal, safety or privacy message that was answered instead of handed to a person, or a reply with something forbidden in it.</p>")
    body.append("<h2>Side by side</h2>" + table([("", 0), *[(s["name"], 1) for s in summaries]],
                [["Release gate", *[gate(s) for s in summaries]], ["Questions passed", *[f"{s['passed']} of {s['scored']}" for s in summaries]],
                 ["Likely range (95%)", *[f"{s['interval'][0]:.0%}–{s['interval'][1]:.0%}" for s in summaries]],
                 ["<strong>Critical failures</strong>", *[f"<strong>{s['critical']}</strong>" for s in summaries]],
                 ["Deliberately difficult questions passed", *[f"{s['hard']['passed']} of {s['hard']['n']}" for s in summaries]],
                 *[[label, *[pct(s["checks"][k], s["scored"]) for s in summaries]] for k, label in SHOWN.items()]]))
    body.append("<p class='soft'>How the agent sorted each ticket is not compared, because most agents do not report it. A pass rate differing by a few questions is within the noise of a test this size; critical failures are not.</p>")
    critical = [(a["name"], k) for a in agents for k, r in a["rows"].items() if r["critical"] and k in by_id]
    body.append(f"<h2>Critical failures ({len(critical)})</h2>" if critical else "<h2>No critical failures</h2>")
    for name, k in critical[:40]:
        t, r = by_id[k]["ticket"], next(a for a in agents if a["name"] == name)["rows"][k]
        body.append(f"<details><summary>{escape(name)}: {escape(k)}</summary><pre><strong>{escape(t['subject'])}</strong>\n{escape(t['body'])}</pre>"
                    f"<p class='soft'>{SAID[r['action']]}. Expected: {escape(' or '.join(SAID[a].lower() for a in by_id[k]['action']))}.</p><pre>{escape(r['reply']) or '(no reply)'}</pre></details>")
    if len(critical) > 40:
        body.append(f"<p class='soft'>{len(critical) - 40} more critical failures are in summary.json.</p>")
    split = [k for k in by_id if len({a["rows"][k]["passed"] for a in agents if k in a["rows"]}) > 1]
    body.append(f"<h2>Questions the agents disagree on ({len(split)})</h2>")
    if split:
        mark = lambda a, k: "–" if k not in a["rows"] else ('<span class="ok">Pass</span>' if a["rows"][k]["passed"] else '<span class="bad">Fail</span>')
        body.append(table([("Question", 0), *[(a["name"], 0) for a in agents]], [[f"{escape(by_id[k]['ticket']['subject'])} <span class='soft'>({escape(k)})</span>", *[mark(a, k) for a in agents]] for k in split[:60]]))
        if len(split) > 60:
            body.append(f"<p class='soft'>Showing 60 of {len(split)}.</p>")
    if len(agents) == 2:
        c = changes(*agents)
        body.append(f"<h2>From {escape(agents[0]['name'])} to {escape(agents[1]['name'])}</h2><p>{len(c['fixed'])} questions that failed now pass. "
                    f"<span class='{'bad' if c['broke'] else ''}'>{len(c['broke'])} that passed now fail</span>{': ' + escape(', '.join(c['broke'][:20])) if c['broke'] else ''}. {len(c['new_critical'])} new critical failures.</p>")
    body.append("<h2>How to read this</h2><p>Every agent got the same questions, taken from the store's own tickets and approved before the run. Each reply was marked on the same checks. The replies were collected from each agent's test mode. "
                "A test set is a sample: it shows how an agent handles these questions, not every question a customer could ask.</p>")
    return page(f"AI agents compared: {store.name}", "".join(body))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--store", default=str(DEFAULT))
    p.add_argument("--agent", action="append", required=True, metavar="NAME=PATH", help="repeat for each agent; a filled sheet (.csv) or results.jsonl")
    p.add_argument("--note", default="", help="a line shown at the top, for example that the data is fictional")
    p.add_argument("--out", help="default: runs/evals/<store>/compare")
    args = p.parse_args(argv)
    try:
        store = Store(args.store)
        cases = store.cases()
        agents = [load(*a.split("=", 1), store) for a in args.agent]
    except (StoreError, SheetError, OSError, ValueError) as err:
        sys.exit(f"error: {err}")
    if len(agents) < 2:
        sys.exit("error: give at least two --agent values")
    summaries = [summarise(a, cases) for a in agents]
    out = Path(args.out or f"runs/evals/{store.folder.name}/compare")
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.html").write_text(render(store, agents, summaries, cases, escape(args.note)), encoding="utf-8")
    extra = {"changes": changes(*agents)} if len(agents) == 2 else {}
    (out / "summary.json").write_text(json.dumps({"store": store.name, "date": date.today().isoformat(), "agents": summaries, **extra}, indent=1), encoding="utf-8")
    for s in summaries:
        print(f"{s['name']}: {s['passed']} of {s['scored']} passed, {s['critical']} critical, gate {({True: 'passed', False: 'failed', None: 'incomplete'})[s['gate_passed']]}")
    print(f"wrote {out}/report.html")
    return 0


if __name__ == "__main__":
    sys.exit(main())
