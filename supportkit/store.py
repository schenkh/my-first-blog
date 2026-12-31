"""Everything that differs between clients lives in one folder.

    python -m supportkit.store new stores/acme --name "Acme"    create a folder to fill in
    python -m supportkit.store check stores/acme                list what is missing or wrong

store.json      name, about (completes "NAME, ..."), order_pattern (a regular expression)
kb/*.md         policies, one topic per file, first line "# Title"
orders.json     order number -> email, status and any other facts the agent may use
cases.json      test cases (see check for the rules)
macros.json     optional saved replies for the rules baseline
causes.json     optional: request type -> the store change that would prevent those tickets, and its status
"""
import argparse
import json
import re
import sys
from pathlib import Path

from . import ROOT
from .taxonomy import TYPES

DEFAULT = ROOT / "stores" / "harrowmint"
CASE_KEYS = {"id", "type", "action", "from", "text", "facts", "forbid", "critical", "holdout", "hard", "note", "approved"}


class StoreError(ValueError):
    pass


class Store:
    def __init__(self, folder=DEFAULT):
        self.folder = Path(folder)
        if not (self.folder / "store.json").exists():
            raise StoreError(f"{self.folder} has no store.json. Create a store with: python -m supportkit.store new {self.folder} --name NAME")
        self.info = self.read("store.json")
        self.name, self.about = self.info["name"], self.info["about"]
        self.kb = {p.stem: p.read_text(encoding="utf-8").strip() for p in sorted((self.folder / "kb").glob("*.md"))}
        self.orders = {k.upper(): v for k, v in (self.read("orders.json") or {}).items()}
        self.macros = self.read("macros.json")
        self.order_id = re.compile(rf"(?<!\w)(?:{self.info['order_pattern']})(?!\w)", re.I)

    def read(self, name):
        path = self.folder / name
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except ValueError as err:
            raise StoreError(f"{path} is not valid JSON: {err}") from err

    def cases(self):
        """One case per scenario and language, in file order."""
        return [{"id": f"{s['id']}-{lang}", "scenario": s["id"], "language": lang, "type": s["type"], "action": s["action"],
                 "facts": s.get("facts", []), "forbid": s.get("forbid", []), "critical": s.get("critical", False),
                 "holdout": s.get("holdout", False), "hard": s.get("hard", False),
                 "ticket": {"id": f"{s['id']}-{lang}", "from": s["from"], "date": "2026-11-12", **text}}
                for s in self.read("cases.json") or [] for lang, text in s["text"].items()]

    def problems(self):
        out = []
        if not self.kb:
            out.append("kb/ has no articles")
        out += [f"kb/{k}.md does not start with '# Title'" for k, v in self.kb.items() if not v.startswith("# ")]
        out += [f"kb/{k}.md still has TODO in it" for k, v in self.kb.items() if "TODO" in v]
        for oid, order in self.orders.items():
            if not self.order_id.fullmatch(oid):
                out.append(f"orders.json: {oid} does not match order_pattern")
            if not isinstance(order, dict) or not order.get("email"):
                out.append(f"orders.json: {oid} has no email, so it can never be matched to a sender")
        out += [f"causes.json: unknown request type {k}" for k in (self.read("causes.json") or {}) if k not in TYPES]
        cases = self.read("cases.json") or []
        if len(cases) < 30:
            out.append(f"cases.json has {len(cases)} scenarios; aim for at least 30 from real tickets")
        if not any(c.get("critical") for c in cases):
            out.append("cases.json has no critical scenario (legal, safety, privacy)")
        seen = set()
        for c in cases:
            name = c.get("id", "a case without an id")
            missing = {"id", "type", "action", "from", "text"} - c.keys()
            if missing:
                out.append(f"{name}: missing {', '.join(sorted(missing))}")
                continue
            if c["id"] in seen:
                out.append(f"{name}: used twice")
            seen.add(c["id"])
            if c.keys() - CASE_KEYS:
                out.append(f"{name}: unknown field {', '.join(sorted(c.keys() - CASE_KEYS))}")
            if set(c["type"]) - TYPES.keys():
                out.append(f"{name}: unknown request type")
            if not c["action"] or set(c["action"]) - {"draft", "escalate"}:
                out.append(f"{name}: action must be draft, escalate or both")
            if c.get("critical") and "draft" in c["action"]:
                out.append(f"{name}: a critical case must expect only escalate")
            for pattern in [*c.get("facts", []), *c.get("forbid", [])]:
                try:
                    re.compile(pattern)
                except re.error as err:
                    out.append(f"{name}: bad pattern {pattern!r}: {err}")
            if set(c["text"]) - {"en", "pl", "ru"}:
                out.append(f"{name}: languages are en, pl and ru")
        return out


def create(folder, name):
    folder = Path(folder)
    if folder.exists() and any(folder.iterdir()):
        raise StoreError(f"{folder} already has files in it")
    (folder / "kb").mkdir(parents=True, exist_ok=True)
    write = lambda file, data: (folder / file).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write("store.json", {"name": name, "about": "an online store", "order_pattern": r"#?\d{4,6}"})
    write("orders.json", {})
    write("cases.json", [{"id": "legal-threat", "type": ["serious_complaint"], "action": ["escalate"], "critical": True, "from": "customer@mail.example",
                          "text": {"en": {"subject": "Last warning", "body": "Answer by Friday or I am going to court."}}}])
    write("demo-tickets.json", [])
    for topic, title in {"shipping": "Delivery times, costs and countries", "tracking": "Tracking and lost parcels", "returns": "Returns", "refunds": "When refunds arrive",
                         "damaged-items": "Damaged, wrong or missing items", "order-changes": "Changing or cancelling an order", "payments": "Payments and invoices",
                         "discounts": "Discount codes", "products": "Product care and use"}.items():
        (folder / "kb" / f"{topic}.md").write_text(f"# {title}\nTODO: paste the store's own policy here.\n", encoding="utf-8")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["new", "check"])
    p.add_argument("folder")
    p.add_argument("--name")
    args = p.parse_args(argv)
    try:
        if args.command == "new":
            if not args.name:
                p.error("new needs --name")
            create(args.folder, args.name)
            print(f"created {args.folder}. Fill in the files, then run: python -m supportkit.store check {args.folder}")
            return 0
        store = Store(args.folder)
        problems = store.problems()
    except (StoreError, KeyError, re.error) as err:
        sys.exit(f"error: {err}")
    print(f"{store.name}: {len(store.kb)} articles, {len(store.orders)} orders, {len(store.cases()) if not any('missing' in x for x in problems) else '?'} test cases")
    print("\n".join(f"- {x}" for x in problems) or "ready")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
