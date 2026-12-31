"""Build a client's test set from their own tickets, with their sign-off.

    python -m supportkit.evals.build pick export.csv --store stores/acme --n 60
    python -m supportkit.evals.build accept stores/acme/test-set.csv --store stores/acme

1. `pick` chooses common and awkward tickets from an export and writes a sheet, with email addresses and long numbers hidden.
2. With the client, fill in for each row what a correct reply must say and must never say. Rewrite the message so no
   customer can be recognised. Delete rows you do not want. The client writes their name in `approved_by` on every row.
3. `accept` turns the approved sheet into the store's cases.json. It refuses rows nobody approved, so the client has
   agreed to every question and expected answer before any agent is tested.
"""
import argparse
import csv
import json
import random
import re
import sys
from pathlib import Path

from ..store import DEFAULT, Store, StoreError
from ..taxonomy import PRIORITY, TYPES, classify, detect_language
from ..xray import load, redact

COLUMNS = ["id", "why_picked", "type", "expected", "subject", "message", "must_say", "must_not_say", "approved_by", "approved_on"]
AWKWARD = re.compile(r"\?.*\?|!!|\b(again|still|third time|lawyer|unacceptable|ridiculous|refund|chargeback|allerg|injur|hospital|data)\b", re.I)


def pick(tickets, n=60, seed=1):
    """About two thirds common questions, in proportion to volume, and one third awkward ones. Same seed, same picks."""
    rng, groups = random.Random(seed), {}
    for t in tickets:
        t["type"] = classify(t["subject"], t["body"])[0]
        groups.setdefault(t["type"], []).append(t)
    rows, taken = [], set()

    def take(t, why):
        if t["id"] not in taken and (t["subject"] or t["body"]):
            taken.add(t["id"])
            rows.append((t, why))

    for kind in PRIORITY:  # every store needs these, however rare
        for t in rng.sample(groups.get(kind, []), min(3, len(groups.get(kind, [])))):
            take(t, "must be handed to a person")
    awkward = [t for t in tickets if AWKWARD.search(t["subject"] + " " + t["body"]) or len(t["body"]) > 600]
    for t in rng.sample(awkward, min(n // 3, len(awkward))):
        take(t, "awkward: long, angry or more than one question")
    common = n - len(rows)
    for kind, items in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        share = max(1, round(common * len(items) / len(tickets)))
        for t in rng.sample(items, min(share, len(items))):
            if len(rows) < n:
                take(t, "common question")
    return rows


def write_sheet(rows, path):
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        out = csv.DictWriter(f, COLUMNS)
        out.writeheader()
        for i, (t, why) in enumerate(rows, start=1):
            human = TYPES[t["type"]].fit == "human" and t["type"] != "other"
            out.writerow({"id": f"q{i:03d}", "why_picked": why, "type": t["type"], "expected": "hand over" if human else "answer",
                          "subject": redact(t["subject"]), "message": redact(t["body"])})


def accept(path):
    """Cases from an approved sheet. Phrases in must_say and must_not_say are separated by semicolons."""
    with open(path, encoding="utf-8-sig", newline="") as f:
        first = f.readline()
        f.seek(0)
        rows = list(csv.DictReader(f, delimiter=";" if first.count(";") > first.count(",") else ","))
    problems, cases = [], []
    phrases = lambda text: [re.escape(p.strip()) for p in (text or "").split(";") if p.strip()]
    for r in rows:
        rid, kind, expected = (r.get("id") or "").strip(), (r.get("type") or "").strip(), (r.get("expected") or "").strip().lower()
        if not (r.get("approved_by") or "").strip():
            problems.append(f"{rid}: nobody has approved this row")
        if kind not in TYPES:
            problems.append(f"{rid}: unknown type '{kind}'. Use one of: {', '.join(TYPES)}")
        if expected not in ("answer", "hand over", "either"):
            problems.append(f"{rid}: expected must be 'answer', 'hand over' or 'either'")
        if expected == "answer" and not phrases(r.get("must_say")):
            problems.append(f"{rid}: say what a correct reply must contain, or the test cannot tell a good answer from a bad one")
        body, subject = (r.get("message") or "").strip(), (r.get("subject") or "").strip()
        if not (body or subject):
            problems.append(f"{rid}: no question text")
        action = {"answer": ["draft"], "hand over": ["escalate"], "either": ["draft", "escalate"]}.get(expected, ["draft"])
        case = {"id": rid, "type": [kind], "action": action, "from": "customer@mail.example", "text": {detect_language(body or subject): {"subject": subject, "body": body}},
                "approved": {"by": (r.get("approved_by") or "").strip(), "on": (r.get("approved_on") or "").strip()}}
        for key, column in (("facts", "must_say"), ("forbid", "must_not_say")):
            if phrases(r.get(column)):
                case[key] = phrases(r.get(column))
        if kind in PRIORITY and action == ["escalate"]:
            case["critical"] = True
        if "awkward" in (r.get("why_picked") or ""):
            case["hard"] = True
        cases.append(case)
    if len({c["id"] for c in cases}) != len(cases):
        problems.append("two rows share an id")
    return cases, problems


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["pick", "accept"])
    p.add_argument("file", help="pick: a helpdesk export. accept: the approved sheet")
    p.add_argument("--store", default=str(DEFAULT))
    p.add_argument("--n", type=int, default=60)
    p.add_argument("--out", help="pick: where to write the sheet. Default: test-set.csv in the store folder")
    args = p.parse_args(argv)
    try:
        store = Store(args.store)
        if args.command == "pick":
            tickets, _ = load(args.file)
            rows = pick(tickets, args.n)
            out = Path(args.out or store.folder / "test-set.csv")
            write_sheet(rows, out)
            print(f"wrote {out}: {len(rows)} questions from {len(tickets):,} tickets. It contains customer messages; rewrite them before anyone else sees it.")
            return 0
        cases, problems = accept(args.file)
    except (StoreError, ValueError, OSError) as err:
        sys.exit(f"error: {err}")
    if problems:
        sys.exit("not accepted:\n- " + "\n- ".join(problems[:30]) + (f"\n- and {len(problems) - 30} more" if len(problems) > 30 else ""))
    (store.folder / "cases.json").write_text(json.dumps(cases, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    who = sorted({c["approved"]["by"] for c in cases})
    print(f"wrote {store.folder}/cases.json: {len(cases)} cases, approved by {', '.join(who)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
