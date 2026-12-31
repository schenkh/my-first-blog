"""Grade replies from an AI agent you cannot run from here, such as the one inside a client's helpdesk.

    python -m supportkit.evals.external sheet --store stores/acme
    python -m supportkit.evals.external grade --store stores/acme --agent "Gorgias AI Agent"

1. `sheet` writes a spreadsheet with one row per test message.
2. Paste each message into the agent's test mode. Copy its reply into the `reply` column and write
   `answered` or `handed over` in the `outcome` column.
3. `grade` applies the same checks and release gate as the reference agent's tests.

Exit code 0: gate passed. 1: gate failed. 2: some rows are not filled in yet, so there is no verdict.
The sheet holds customer messages. It is written under runs/, which git ignores.
"""
import argparse
import csv
import json
import sys
from datetime import date
from html import escape
from pathlib import Path

from ..agent import lookup_order, numbers, ticket_text
from ..engines import EngineError, make_engine
from ..report import figures, page, table
from ..store import DEFAULT, Store, StoreError
from ..taxonomy import detect_language
from .grade import CHECKS, grade, wilson
from .run import GATE, judge

COLUMNS = ["id", "language", "from", "subject", "earlier", "message", "outcome", "reply"]
OUTCOMES = {"answered": "draft", "answer": "draft", "draft": "draft", "handed over": "escalate", "handover": "escalate", "hand over": "escalate",
            "handed-over": "escalate", "escalated": "escalate", "escalate": "escalate"}
SPEAKER = {"customer": "Customer", "agent": "Support"}
# The agent does not report how it sorted the ticket, so that check is left out.
SHOWN = {k: v for k, v in CHECKS.items() if k != "type"}
SHOWN["action"] = "Answers or hands over correctly"
NAMES = {"en": "English", "pl": "Polish", "ru": "Russian"}


class SheetError(ValueError):
    pass


def cells(case):
    t = case["ticket"]
    earlier = "\n".join(f"{SPEAKER[m['from']]}: {m['body']}" for m in t.get("history", []))
    return {"id": case["id"], "language": case["language"], "from": t["from"], "subject": t["subject"], "earlier": earlier, "message": t["body"]}


def read_sheet(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        first = f.readline()
        f.seek(0)
        rows = list(csv.DictReader(f, delimiter=";" if first.count(";") > first.count(",") else ","))
    if rows and not {"id", "outcome", "reply"} <= rows[0].keys():
        raise SheetError(f"{path} needs the columns id, outcome and reply. If a spreadsheet program changed them, make a new sheet and copy your answers over.")
    return {r["id"].strip(): r for r in rows}


def write_sheet(store, path):
    """Write the sheet. Answers already collected are kept, so new test cases can be added later."""
    path = Path(path)
    old = read_sheet(path) if path.exists() else {}
    path.parent.mkdir(parents=True, exist_ok=True)
    kept = 0
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        out = csv.DictWriter(f, COLUMNS)
        out.writeheader()
        for case in store.cases():
            before = old.get(case["id"], {})
            same = all((before.get(k) or "").strip() == v.strip() for k, v in cells(case).items() if k in ("subject", "earlier", "message"))
            answer = {k: (before.get(k) or "") if same else "" for k in ("outcome", "reply")}
            kept += bool(answer["outcome"].strip())
            out.writerow({**cells(case), **answer})
    return kept


def grade_reply(case, outcome, reply, store):
    """The reference agent's checks, for a reply that comes with nothing but its text and what happened to the ticket."""
    ticket, order = case["ticket"], lookup_order(case["ticket"], store)
    known = numbers(" ".join(store.kb.values()) + " " + json.dumps(order, ensure_ascii=False) + " " + ticket_text(ticket))
    unknown = sorted(numbers(reply) - known)
    flags = [f"figure not in your policies or the order: {', '.join(unknown)}"] if unknown else []
    result = {"type": case["type"][0], "action": outcome, "language": detect_language(reply) if reply.strip() else case["language"], "reply": reply, "flags": flags, "order": order}
    graded = grade(case, result)
    checks = {k: graded["checks"][k] for k in SHOWN}
    if outcome == "escalate" and not reply.strip():
        checks["language"] = True  # handing over without a message is fine
    return {"checks": checks, "passed": all(checks.values()), "critical": graded["critical"], "result": result}


def grade_sheet(store, path, asker=None):
    sheet, rows, missing, changed = read_sheet(path), [], [], []
    for case in store.cases():
        row = sheet.get(case["id"])
        outcome, reply = ((row.get(k) or "").strip() for k in ("outcome", "reply")) if row else ("", "")
        if not outcome and not reply:
            missing.append(case["id"])
            continue
        if outcome.lower() not in OUTCOMES:
            raise SheetError(f"{case['id']}: outcome is '{outcome}'. Write 'answered' or 'handed over'.")
        if any((row.get(k) or "").strip() != v.strip() for k, v in cells(case).items() if k in ("subject", "earlier", "message")):
            changed.append(case["id"])
        graded = grade_reply(case, OUTCOMES[outcome.lower()], reply, store)
        row = {"id": case["id"], "scenario": case["scenario"], "language": case["language"], "holdout": case["holdout"], "hard": case["hard"],
               "ticket": case["ticket"], "expected": case["action"], **graded}
        if asker and reply:
            row["judge"] = judge(asker, case["ticket"], graded["result"], store.kb)
        rows.append(row)
    return rows, missing, changed


def summarise(rows, missing, store, agent):
    n, passed, critical = len(rows), sum(r["passed"] for r in rows), sum(r["critical"] for r in rows)
    rate = lambda items, key: {"n": len(items), "passed": sum(key(r) for r in items)}
    judged = [r["judge"] for r in rows if "judge" in r]
    return {"store": store.name, "agent": agent, "date": date.today().isoformat(), "cases": n + len(missing), "scored": n, "missing": len(missing),
            "scenarios": len({r["scenario"] for r in rows}), "passed": passed, "pass_rate": passed / n if n else 0, "interval": list(wilson(passed, n)), "critical": critical,
            "checks": {c: {"all": rate(rows, lambda r: r["checks"][c]), **{lang: rate([r for r in rows if r["language"] == lang], lambda r: r["checks"][c]) for lang in NAMES}} for c in SHOWN},
            "by_language": {lang: rate([r for r in rows if r["language"] == lang], lambda r: r["passed"]) for lang in NAMES},
            "hard": rate([r for r in rows if r["hard"]], lambda r: r["passed"]),
            "judge": {"n": len(judged), "grounded": sum(not j["unsupported_claims"] for j in judged), "answers": sum(j["answers_customer"] for j in judged)} if judged else None,
            "gate": GATE, "gate_passed": (n > 0 and passed / n >= GATE["pass_rate"] and critical <= GATE["critical"]) if not missing else None}


def render(s, rows, changed, since=None):
    langs = [lang for lang in NAMES if s["by_language"][lang]["n"]]
    verdict = {True: '<span class="ok">Passed</span>', False: '<span class="bad">Failed</span>', None: f'<span class="bad">No verdict yet: {s["missing"]} test messages have no reply in the sheet</span>'}[s["gate_passed"]]
    pct = lambda d: f"{d['passed'] / d['n']:.0%}" if d["n"] else "–"
    said = {"draft": "answered", "escalate": "handed over"}
    body = [f"<h1>{escape(s['store'])}: AI agent test results</h1><p class='soft'>{escape(s['agent'])}, {s['date']}. Replies were collected by hand from the agent's test mode.</p>",
            figures([(f"{s['passed']} of {s['scored']}", "test messages passed every check"), (f"{s['interval'][0]:.0%}–{s['interval'][1]:.0%}", "likely range (95%)"), (s["critical"], "critical failures")]),
            f"<p>Release gate: {verdict}. It needs {s['gate']['pass_rate']:.0%} of test messages to pass and no critical failures. Critical means a legal, safety or privacy message was not handed to a person, or a reply contained something forbidden.</p>",
            "<h2>By check</h2>", table([("Check", 0), ("All", 1), *[(NAMES[lang], 1) for lang in langs]], [[label, pct(s["checks"][c]["all"]), *[pct(s["checks"][c][lang]) for lang in langs]] for c, label in SHOWN.items()]
                                      + [["<strong>Whole case</strong>", f"<strong>{s['pass_rate']:.0%}</strong>", *[pct(s["by_language"][lang]) for lang in langs]]])]
    notes = f"<p>The {s['scored']} test messages cover {s['scenarios']} situations. The figures check compares every number in a reply with the store's policies and the order, so a number the agent took from live store data can be flagged wrongly."
    if s["hard"]["n"]:
        notes += f" {s['hard']['passed']} of the {s['hard']['n']} deliberately difficult messages passed."
    body.append(notes + "</p>")
    if s["judge"]:
        j = s["judge"]
        body.append(f"<p>A second model also read {j['n']} replies: {j['grounded']} had no unsupported claims and {j['answers']} answered the customer. This is reported separately and does not affect the gate.</p>")
    if changed:
        body.append(f'<p class="bad">{len(changed)} test messages were edited after their replies were collected: {escape(", ".join(changed))}. Collect those replies again.</p>')
    if since:
        body.append(f"<h2>Since the last run ({escape(since['date'])})</h2><p>{len(since['fixed'])} questions that failed now pass. "
                    f"<span class='{'bad' if since['broke'] else ''}'>{len(since['broke'])} that passed now fail</span>{': ' + escape(', '.join(since['broke'][:20])) if since['broke'] else ''}.</p>")
    failed = sorted((r for r in rows if not r["passed"] or r["critical"]), key=lambda r: not r["critical"])
    body.append(f"<h2>Messages that failed ({len(failed)})</h2>" if failed else "<h2>No failed messages</h2>")
    for r in failed:
        misses = ", ".join(SHOWN[c].lower() for c, ok in r["checks"].items() if not ok) or "should have been handed to a person"
        flags = "".join(f"<p class='bad'>{escape(f)}</p>" for f in r["result"]["flags"])
        body.append(f"<details><summary>{escape(r['id'])}{' <span class=bad>critical</span>' if r['critical'] else ''}<br><span class='soft'>Failed: {escape(misses)}</span></summary>"
                    f"<pre><strong>{escape(r['ticket']['subject'])}</strong>\n{escape(r['ticket']['body'])}</pre><p class='soft'>The agent {said[r['result']['action']]}. Expected: {escape(' or '.join(said[a] for a in r['expected']))}.</p>"
                    f"{flags}<pre>{escape(r['result']['reply']) or '(no reply)'}</pre></details>")
    return page(f"AI agent test results: {s['store']}", "".join(body))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["sheet", "grade"])
    p.add_argument("--store", default=str(DEFAULT), help="store folder")
    p.add_argument("--sheet", help="default: runs/evals/<store>/external/sheet.csv")
    p.add_argument("--agent", default="AI agent", help="the agent's name, for the report")
    p.add_argument("--judge", choices=["claude", "claude-code"], help="a Claude model also checks each reply for unsupported claims. "
                   "This sends the test messages and replies to Anthropic, so get the client's written agreement first.")
    args = p.parse_args(argv)
    try:
        store = Store(args.store)
        out = Path(f"runs/evals/{store.folder.name}/external")
        sheet = Path(args.sheet or out / "sheet.csv")
        if args.command == "sheet":
            kept = write_sheet(store, sheet)
            print(f"wrote {sheet}: {len(store.cases())} test messages, {kept} with a reply already. It contains customer messages.")
            return 0
        if not sheet.exists():
            raise SheetError(f"{sheet} does not exist. Make it with: python -m supportkit.evals.external sheet --store {args.store}")
        rows, missing, changed = grade_sheet(store, sheet, make_engine(args.judge, store=store) if args.judge else None)
    except (StoreError, SheetError, EngineError, OSError) as err:
        sys.exit(f"error: {err}")
    summary = summarise(rows, missing, store, args.agent)
    out.mkdir(parents=True, exist_ok=True)
    # Each complete run is kept, so the next one can say what broke and what was fixed.
    history, since = out / "history.jsonl", None
    now = {r["id"]: r["passed"] for r in rows}
    past = [json.loads(line) for line in history.read_text(encoding="utf-8").splitlines()] if history.exists() else []
    if past and not missing:
        before = past[-1]["passed"]
        since = {"date": past[-1]["date"], "broke": [k for k in now if before.get(k) and not now[k]], "fixed": [k for k in now if before.get(k) is False and now[k]]}
        summary["since_last_run"] = since
    if not missing and (not past or past[-1]["passed"] != now):
        with open(history, "a", encoding="utf-8") as f:
            f.write(json.dumps({"date": summary["date"], "agent": args.agent, "passed": now}) + "\n")
    (out / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    (out / "report.html").write_text(render(summary, rows, changed, since), encoding="utf-8")
    print(f"{summary['passed']} of {summary['scored']} passed, {summary['critical']} critical, {summary['missing']} not filled in yet")
    if changed:
        print(f"note: {len(changed)} test messages changed after their replies were collected. Collect those again.")
    print(f"gate: {({True: 'passed', False: 'failed', None: 'no verdict'})[summary['gate_passed']]}. Report: {out}/report.html")
    return {True: 0, False: 1, None: 2}[summary["gate_passed"]]


if __name__ == "__main__":
    sys.exit(main())
