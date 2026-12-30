"""Ticket X-ray: helpdesk export in, top request types and estimated hours saved out.

    python -m supportkit.xray export.csv --store "Shop name" --out runs/xray
    python -m supportkit.xray october.csv november.csv --since 2026-10-01

Reads CSV files and Zendesk JSON exports. Several files are combined and repeated tickets counted once.

Runs locally and sends nothing anywhere.
"""
import argparse
import csv
import json
import re
import statistics
import sys
from collections import Counter, defaultdict
from datetime import datetime
from html import escape
from pathlib import Path

from .report import bar, figures, page, table
from .taxonomy import TYPES, classify, detect_language

# Header names, lower case with underscores as spaces. Use --map for anything else. Checked on 2026-12-30 against
# Gorgias  docs.gorgias.com/en-US/export-tickets-from-gorgias-404844
# Zendesk  support.zendesk.com/hc/en-us/articles/4408886165402
# Freshdesk lets the user pick the columns and does not publish the header names, so those are unconfirmed.
ALIASES = {
    "id": ("ticket id", "id", "ticket number", "conversation id"),
    "created": ("created at", "created", "created date", "created time", "creation date", "creation time", "ticket created - date"),
    "subject": ("subject", "ticket subject", "title"),
    "body": ("message text", "message", "description", "body", "first message", "initial message", "ticket description"),
    "status": ("status", "ticket status"),
    "channel": ("channel", "source", "via", "ticket channel", "initial channel"),
    "minutes": ("ticket handle time", "handle time (min)", "handle time", "handle time (s)", "time spent", "agent work time (min)", "agent work time (s)"),
}
csv.field_size_limit(50_000_000)  # one cell can hold a whole conversation
SKIP_STATUS = {"spam", "merged", "deleted", "trashed"}

ASSUMPTIONS = {
    "handle_minutes": 6.0,  # used only where the export has no handle time
    "review_minutes": {"automate": 1.0, "assist": 2.0},
    # Share of tickets of that kind where the draft can be sent with little or no editing.
    "usable_share": {"automate": [0.60, 0.80], "assist": [0.25, 0.45], "human": [0.0, 0.0]},
}


NO_UNIT = "handling times ignored because the unit is unclear"


def map_columns(header, overrides=None):
    found, lower = {}, {h.strip().lower().replace("_", " "): h for h in header}
    for field, names in ALIASES.items():
        for name in names:
            if name in lower:
                found[field] = lower[name]
                break
    for field, column in (overrides or {}).items():
        if field not in ALIASES:
            raise ValueError(f"unknown field '{field}'; use one of {', '.join(ALIASES)}")
        if column not in header:
            raise ValueError(f"column '{column}' is not in the file; it has: {', '.join(header)}")
        found[field] = column
    if "created" not in found or not ({"subject", "body"} & found.keys()):
        raise ValueError("need a creation date and a subject or message column. The file has: "
                         f"{', '.join(header)}. Point to them with --map created=... subject=...")
    return found


def parse_date(text, fmt=None):
    text = text.strip()
    text = re.sub(r"\s+(?=[+-]\d\d:?\d\d$)", "", text.replace(" UTC", "+00:00"))
    parsed = datetime.strptime(text, fmt) if fmt else datetime.fromisoformat(text)
    return parsed.replace(tzinfo=None)


def time_unit(column):
    """The unit a handling-time column names, or None. Seconds read as minutes would inflate the hours 60 times."""
    found = re.search(r"\b(s|sec|seconds?|m|min|minutes?)\b", column.lower())
    return found and ("seconds" if found[1].startswith("s") else "minutes")


def parse_minutes(text, unit):
    text = (text or "").strip()
    if not text:
        return None
    try:
        if ":" in text:
            parts = [float(p) for p in text.split(":")]
            if len(parts) != 3:
                return None  # h:mm and mm:ss look the same, so do not guess
            return parts[0] * 60 + parts[1] + parts[2] / 60
        value = float(text.replace(",", "."))
    except ValueError:
        return None
    return {"seconds": value / 60, "minutes": value}.get(unit)


def redact(text):
    text = re.sub(r"[\w.+-]+@[\w-]+(\.[\w-]+)+", "[email]", text)
    text = re.sub(r"\+?\d[\d \-()]{7,}\d", "[number]", text)
    return re.sub(r"#?\b[A-Z]{0,4}-?\d{4,}\b", "[number]", text)


def json_rows(f):
    """Zendesk's JSON export: one {"ticket": {...}} per line, or the same objects wrapped in {"tickets": [...]}."""
    text = f.read()
    try:
        whole = json.loads(text)
        items = whole["tickets"] if isinstance(whole, dict) and "tickets" in whole else whole if isinstance(whole, list) else [whole]
    except ValueError:
        items = [json.loads(line) for line in text.splitlines() if line.strip()]
    for item in items:
        t = item.get("ticket", item)
        via = t.get("via")
        yield {"id": str(t.get("id") or ""), "created": t.get("created_at"), "subject": t.get("subject") or t.get("raw_subject"),
               "description": t.get("description"), "status": t.get("status"), "channel": via.get("channel") if isinstance(via, dict) else via}


def read_rows(path):
    """Header and rows of one export file."""
    with open(path, encoding="utf-8-sig", newline="") as f:
        sample = f.read(8192)
        f.seek(0)
        if sample.lstrip()[:1] in ("{", "["):
            return ["id", "created", "subject", "description", "status", "channel"], list(json_rows(f))
        first_line = sample.splitlines()[0] if sample else ""
        reader = csv.DictReader(f, delimiter=max(",;\t", key=first_line.count))
        return reader.fieldnames or [], list(reader)


def load(paths, overrides=None, date_format=None, unit=None, since=None, until=None):
    """Tickets from one or more exports. since and until are dates; both days are included."""
    tickets, skipped, seen, unread = [], Counter(), set(), ""
    for path in [paths] if isinstance(paths, (str, Path)) else paths:
        header, rows = read_rows(path)
        cols = map_columns(header, overrides)
        file_unit = unit or time_unit(cols.get("minutes", ""))
        for n, row in enumerate(rows, start=2):
            get = lambda field: (row.get(cols.get(field, "")) or "").strip()
            tid = get("id") or f"{path}-row-{n}"
            if tid in seen:
                skipped["repeated rows for the same ticket"] += 1
                continue
            seen.add(tid)
            if get("status").lower() in SKIP_STATUS:
                skipped["spam, merged or deleted"] += 1
                continue
            if not (get("subject") or get("body")):
                skipped["no text"] += 1
                continue
            try:
                created = parse_date(get("created"), date_format)
            except ValueError:
                skipped["unreadable date"] += 1
                unread = get("created")
                continue
            if (since and created.date() < since) or (until and created.date() > until):
                skipped["outside the chosen dates"] += 1
                continue
            if get("minutes") and parse_minutes(get("minutes"), file_unit) is None:
                skipped[NO_UNIT] += 1
            tickets.append({"id": tid, "created": created, "subject": get("subject"), "body": get("body"),
                            "channel": get("channel"), "minutes": parse_minutes(get("minutes"), file_unit)})
    if not tickets:
        raise ValueError(f"no usable tickets. Skipped: {dict(skipped)}." + (f" Dates look like '{unread}': pass --date-format" if unread else ""))
    return tickets, skipped


def analyse(tickets, skipped=None, labels=None, assumptions=ASSUMPTIONS, hourly_cost=None, types=None):
    """types: ticket ID -> request type, to use hand-checked types in place of the keyword sorting."""
    first, last = min(t["created"] for t in tickets), max(t["created"] for t in tickets)
    days = (last.date() - first.date()).days + 1
    months = days / 30.44
    groups = defaultdict(list)
    for t in tickets:
        t["type"] = (types or {}).get(t["id"]) or classify(t["subject"], t["body"])[0]
        t["language"] = detect_language(t["subject"] + " " + t["body"])
        groups[t["type"]].append(t)

    rows = []
    for key, items in groups.items():
        kind = TYPES[key]
        timed = [t["minutes"] for t in items if t["minutes"]]
        measured = len(timed) >= 20
        minutes = statistics.median(timed) if measured else assumptions["handle_minutes"]
        per_ticket = max(0.0, minutes - assumptions["review_minutes"].get(kind.fit, 0))
        low, high = (len(items) / months * share * per_ticket / 60 for share in assumptions["usable_share"][kind.fit])
        examples = list(dict.fromkeys(redact(t["subject"] or t["body"])[:90] for t in items))[:3]
        rows.append({"type": key, "name": kind.name, "fit": kind.fit, "why": kind.why, "tickets": len(items),
                     "share": len(items) / len(tickets), "per_month": len(items) / months, "minutes": minutes,
                     "minutes_measured": measured, "hours_low": low, "hours_high": high, "examples": examples})
    rows.sort(key=lambda r: (-r["tickets"], r["type"]))

    check = None
    if labels:
        checked = [t for t in tickets if t["id"] in labels]
        if checked:
            check = {"n": len(checked), "correct": sum(t["type"] == labels[t["id"]] for t in checked)}
    words = Counter(w for t in groups.get("other", []) for w in set(re.findall(r"[^\W\d_]{5,}", redact(t["subject"]).lower())) - {"number", "email"})
    total = lambda k: sum(r[k] for r in rows)
    return {"tickets": len(tickets), "from": first.date().isoformat(), "to": last.date().isoformat(), "days": days,
            "per_month": len(tickets) / months, "rows": rows, "hours_low": total("hours_low"), "hours_high": total("hours_high"),
            "automate_share": sum(r["share"] for r in rows if r["fit"] == "automate"), "hourly_cost": hourly_cost,
            "languages": dict(Counter(t["language"] for t in tickets).most_common()), "skipped": dict(skipped or {}),
            "with_message": sum(bool(t["body"]) for t in tickets) / len(tickets), "check": check, "other_words": words.most_common(8), "assumptions": assumptions}


FIT_LABEL = {"automate": "Automate", "assist": "Draft helps", "human": "Keep with a person"}


def render(r, store, synthetic=False):
    e, a = escape, r["assumptions"]
    top = max(row["tickets"] for row in r["rows"])
    body = [f"<h1>{e(store)}: what your support tickets are made of</h1>",
            f'<p class="soft">{r["tickets"]:,} tickets, {r["from"]} to {r["to"]}</p>']
    if synthetic:
        body.append('<p class="note"><strong>Sample report.</strong> The store is fictional and its tickets were generated for this example. No client data is used.</p>')
    body.append(figures([(f"{r['per_month']:,.0f}", "tickets a month"),
                         (f"{r['automate_share']:.0%}", "are types a draft can answer"),
                         (f"{r['hours_low']:,.0f}–{r['hours_high']:,.0f}", "hours saved a month, estimated")]))
    best = sorted((x for x in r["rows"] if x["hours_high"]), key=lambda x: -x["hours_high"])[:3]
    if best:
        share = sum(x["hours_high"] for x in best) / r["hours_high"]
        body.append(f"<h2>Start with these {len(best)}</h2><p>They account for {share:.0%} of the estimated saving.</p>")
        body.append(table([("Request type", 0), ("Hours saved a month", 1), ("Why it fits", 0)],
                          [[f"<strong>{e(x['name'])}</strong>", f"{x['hours_low']:.0f}–{x['hours_high']:.0f}", e(x["why"])] for x in best]))
    body.append("<h2>All request types by volume</h2>")
    body.append(table([("Request type", 0), ("", 0), ("Tickets", 1), ("Share", 1), ("Min each", 1), ("Hours saved / month", 1), ("Recommendation", 0)],
                      [[e(x["name"]), bar(x["tickets"], top, f"{x['tickets']:,} tickets"), f"{x['tickets']:,}", f"{x['share']:.1%}",
                        f"{x['minutes']:.1f}" + ("" if x["minutes_measured"] else "*"),
                        f"{x['hours_low']:.0f}–{x['hours_high']:.0f}" if x["hours_high"] else "–", e(FIT_LABEL[x["fit"]])] for x in r["rows"]]))
    if not all(x["minutes_measured"] for x in r["rows"]):
        body.append(f'<p class="soft">* Assumed {a["handle_minutes"]:g} minutes: the export has too few handle times for this type.</p>')
    body.append("<h2>What customers write</h2>")
    body.append(table([("Request type", 0), ("Example subjects, with email addresses and long numbers removed", 0)],
                      [[e(x["name"]), "<br>".join(e(s) for s in x["examples"])] for x in r["rows"][:8]]))
    body.append("<h2>How the hours are estimated</h2><p>Tickets a month × share with a usable draft × (handling time − review time). A person still approves every reply.</p>")
    share_txt = lambda k: f"{a['usable_share'][k][0]:.0%}–{a['usable_share'][k][1]:.0%}"
    body.append(table([("Assumption", 0), ("Automate", 1), ("Draft helps", 1)],
                      [["Share of drafts usable with little or no editing", share_txt("automate"), share_txt("assist")],
                       ["Minutes to review a draft", f"{a['review_minutes']['automate']:g}", f"{a['review_minutes']['assist']:g}"]]))
    body.append("<p>The usable share is an assumption until a pilot measures it on your tickets. Handling time is the median for each type, so a few very long tickets do not inflate it.</p>")
    if r["hourly_cost"]:
        lo, hi = r["hours_low"] * r["hourly_cost"], r["hours_high"] * r["hourly_cost"]
        body.append(f"<p>At ${r['hourly_cost']:g} an hour, that is ${lo:,.0f}–${hi:,.0f} of support time a month.</p>")
    body.append("<h2>How far to trust the sorting</h2>")
    if r["check"]:
        c = r["check"]
        source = "the known type of" if synthetic else "hand-checked labels for"
        body.append(f"<p>Sorting matched {source} {c['correct']} of {c['n']} sampled tickets ({c['correct'] / c['n']:.0%})."
                    + (" Real tickets are messier than generated ones, so expect less on a real export before tuning." if synthetic else "") + "</p>")
    else:
        body.append('<p class="bad">The sorting has not been checked by hand yet. Label a sample before relying on these numbers.</p>')
    other = next((x for x in r["rows"] if x["type"] == "other"), None)
    if other:
        words = ", ".join(e(w) for w, _ in r["other_words"])
        body.append(f"<p>{other['share']:.1%} of tickets matched no known type" + (f". Common words in them: {words}." if words else ".") + "</p>")
    names = {"en": "English", "pl": "Polish", "ru": "Russian"}
    body.append("<p>Languages: " + ", ".join(f"{names[k]} {v / r['tickets']:.0%}" for k, v in r["languages"].items()) + ".</p>")
    if r["with_message"] < 0.5:
        body.append('<p class="bad">Most tickets in this export have only a subject line, no message, so the sorting is less certain.</p>')
    left_out = [f"{v:,} {e(k)}" for k, v in r["skipped"].items() if k != NO_UNIT]
    if left_out:
        body.append("<p>Left out: " + ", ".join(left_out) + ".</p>")
    if r["days"] < 28:
        body.append(f'<p class="bad">The export covers only {r["days"]} days, so monthly figures are rough.</p>')
    return page(f"Ticket X-ray: {store}", "".join(body))


def write_sample(tickets, path, n=200):
    """Evenly spaced sample for hand-labelling: correct the `type` column, then pass it back with --labels."""
    step = max(1, len(tickets) // n)
    with open(path, "w", encoding="utf-8", newline="") as f:
        out = csv.writer(f)
        out.writerow(["id", "type", "subject", "body"])
        for t in tickets[::step][:n]:
            out.writerow([t["id"], t["type"], t["subject"], t["body"]])


def read_labels(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        labels = {row["id"]: row["type"].strip() for row in csv.DictReader(f)}
    unknown = set(labels.values()) - TYPES.keys()
    if unknown:
        raise ValueError(f"unknown types in labels file: {', '.join(sorted(unknown))}. Use: {', '.join(TYPES)}")
    return labels


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("files", nargs="+", help="CSV or Zendesk JSON")
    p.add_argument("--store", default="Your store")
    p.add_argument("--out", default="runs/xray")
    p.add_argument("--map", nargs="*", default=[], metavar="FIELD=COLUMN")
    p.add_argument("--date-format", help="for dates that are not ISO, e.g. %%d/%%m/%%Y")
    p.add_argument("--time-unit", choices=["seconds", "minutes"], help="when the handling-time column does not say")
    day = lambda s: datetime.strptime(s, "%Y-%m-%d").date()
    p.add_argument("--since", type=day, metavar="YYYY-MM-DD", help="leave out tickets created before this day")
    p.add_argument("--until", type=day, metavar="YYYY-MM-DD", help="leave out tickets created after this day")
    p.add_argument("--labels", help="hand-checked sample (id,type) to measure sorting accuracy")
    p.add_argument("--hourly-cost", type=float, help="loaded support cost per hour in USD")
    p.add_argument("--synthetic", action="store_true", help="mark the report as a sample")
    args = p.parse_args(argv)
    try:
        tickets, skipped = load(args.files, dict(m.split("=", 1) for m in args.map), args.date_format, args.time_unit, args.since, args.until)
        result = analyse(tickets, skipped, read_labels(args.labels) if args.labels else None, hourly_cost=args.hourly_cost)
    except (ValueError, OSError) as err:
        sys.exit(f"error: {err}")
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.html").write_text(render(result, args.store, args.synthetic), encoding="utf-8")
    (out / "summary.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    write_sample(tickets, out / "to-label.csv")
    print(f"{result['tickets']:,} tickets, {result['hours_low']:.0f}-{result['hours_high']:.0f} hours saved a month")
    if skipped[NO_UNIT]:
        print(f"note: {skipped[NO_UNIT]:,} {NO_UNIT}. Ask the client, then pass --time-unit seconds or minutes.")
    if result["with_message"] < 0.5:
        print("note: most tickets have no message text. See 'Which export to ask for' in the README.")
    print(f"wrote {out}/report.html, summary.json and to-label.csv (contains ticket text)")


if __name__ == "__main__":
    main()
