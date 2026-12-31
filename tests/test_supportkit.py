import csv
import io
import json
import re
import shutil
import subprocess
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from supportkit import free_xray, log, scorecard, web, xray
from supportkit.agent import check_draft, handle, lookup_order
from supportkit.engines import ClaudeCodeEngine, ClaudeEngine, EngineError, RulesEngine
from supportkit.evals import build, compare, external
from supportkit.evals.grade import grade, wilson
from supportkit.store import Store, StoreError, create
from supportkit.synth import generate
from supportkit.taxonomy import TYPES

try:
    import anthropic
except ImportError:
    anthropic = None

STORE = Store()
cases = STORE.cases
TICKET = {"id": "1", "from": "anna.k@mail.example", "date": "2026-11-12", "subject": "Hello", "body": "Can you help me with the pan?"}


def draft(**changes):
    return {"type": "product_question", "language": "en", "urgency": "normal", "action": "draft", "escalation_reason": "",
            "reply": "You can wash the pan by hand.", "citations": ["product-care"], "meta": {}, **changes}


class XrayTests(unittest.TestCase):
    def load(self, text, **kw):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "t.csv"
            path.write_text(text, encoding="utf-8")
            return xray.load(path, **kw)

    def test_skips_spam_duplicates_and_bad_dates(self):
        tickets, skipped = self.load("ID;Created;Subject;Status\n1;2026-01-01;Refund;open\n1;2026-01-01;Refund;open\n2;2026-01-02;Hi;spam\n3;nope;Hi;open\n")
        self.assertEqual([t["id"] for t in tickets], ["1"])
        self.assertEqual(sum(skipped.values()), 3)

    def write(self, folder, name, text):
        path = Path(folder) / name
        path.write_text(text, encoding="utf-8")
        return path

    def test_gorgias_message_export(self):
        head = "Ticket ID,Initial channel,Subject,Creation date,Ticket handle time,Message text\n"
        with tempfile.TemporaryDirectory() as d:
            a = self.write(d, "a.csv", head + "1,email,Hi,2026-10-02 10:00:00,300,Where is my order?\n1,email,Hi,2026-10-02 10:00:00,300,It is on its way\n")
            b = self.write(d, "b.csv", head + "1,email,Hi,2026-10-02 10:00:00,300,Where is my order?\n2,chat,Hi,2026-11-02 10:00:00,300,Refund\n")
            tickets, skipped = xray.load([a, b])
            self.assertEqual([(t["id"], t["body"], t["channel"], t["minutes"]) for t in tickets],
                             [("1", "Where is my order?", "email", None), ("2", "Refund", "chat", None)])
            self.assertEqual(skipped[xray.NO_UNIT], 2)
            self.assertEqual(xray.load([a, b], unit="seconds")[0][0]["minutes"], 5)

    def test_zendesk_csv_has_subjects_only(self):
        with tempfile.TemporaryDirectory() as d:
            path = self.write(d, "z.csv", "ID,Requester,Subject,Status,Via,Created at,Resolution time\n7,Ann,Where is my order,Solved,Mail,2026-10-02 10:00:00 +0200,30\n")
            tickets, _ = xray.load(path)
            self.assertIsNone(tickets[0]["minutes"])  # resolution time is waiting, not work
            self.assertIn("only a subject line", xray.render(xray.analyse(tickets), "S"))

    def test_zendesk_json(self):
        ticket = lambda i, day, **kw: {"ticket": {"id": i, "created_at": day + "T10:00:00Z", "subject": "Hi", "description": "Where is my order?", "status": "solved", "via": {"channel": "email"}, **kw}}
        items = [ticket(1, "2026-03-01"), ticket(2, "2026-10-01"), ticket(3, "2026-10-31"), ticket(4, "2026-10-05", status="deleted"), ticket(5, "2026-11-01")]
        from datetime import date
        with tempfile.TemporaryDirectory() as d:
            lines = self.write(d, "a.json", "\n".join(map(json.dumps, items)))
            wrapped = self.write(d, "b.json", json.dumps({"tickets": items}))
            for path in (lines, wrapped):
                tickets, skipped = xray.load(path, since=date(2026, 10, 1), until=date(2026, 10, 31))
                self.assertEqual([(t["id"], t["body"], t["channel"]) for t in tickets], [(i, "Where is my order?", "email") for i in "23"])
                self.assertEqual(skipped["outside the chosen dates"], 2)

    def test_very_long_messages_load(self):
        with tempfile.TemporaryDirectory() as d:
            path = self.write(d, "t.csv", "id,created at,subject,body\n1,2026-10-02,Hi," + "x" * 200_000 + "\n")
            self.assertEqual(len(xray.load(path)[0][0]["body"]), 200_000)

    def test_missing_columns_explain_the_fix(self):
        with self.assertRaisesRegex(ValueError, "--map"):
            self.load("a,b\n1,2\n")

    def test_seconds_become_minutes(self):
        tickets, _ = self.load("id,created,subject,handle time (s)\n1,2026-01-01,Refund,120\n")
        self.assertEqual(tickets[0]["minutes"], 2)

    def test_hours_formula(self):
        start = datetime(2026, 1, 1)
        tickets = [{"id": str(i), "created": start.replace(day=1 + i % 30), "subject": "Where is my order", "body": "", "minutes": 7.0} for i in range(300)]
        r = xray.analyse(tickets)
        # 300 tickets in 30 days, 6 minutes saved on 60% to 80% of them
        self.assertAlmostEqual(r["hours_low"], 300 / (30 / 30.44) * 0.6 * 6 / 60)
        self.assertAlmostEqual(r["hours_high"], 300 / (30 / 30.44) * 0.8 * 6 / 60)

    def test_personal_details_are_removed(self):
        text = xray.redact("Order HM-10412 for a.b@shop.co.uk, call +48 600 700 800")
        for secret in ("10412", "a.b", "600"):
            self.assertNotIn(secret, text)

    def test_report_escapes_ticket_text(self):
        r = xray.analyse([{"id": "1", "created": datetime(2026, 1, 1), "subject": "<script>x</script> refund", "body": "", "minutes": None}])
        self.assertNotIn("<script>", xray.render(r, "S"))


class AgentTests(unittest.TestCase):
    def test_order_details_need_the_matching_email(self):
        t = {**TICKET, "body": "status of HM-10412"}
        self.assertEqual(lookup_order(t, STORE)["result"], "found")
        self.assertNotIn("email", lookup_order(t, STORE))
        other = lookup_order({**t, "from": "x@mail.example"}, STORE)
        self.assertEqual(other, lookup_order({**t, "body": "HM-99999"}, STORE))

    def test_flags(self):
        none = {"result": "none"}
        self.assertEqual(check_draft(draft(), TICKET, none, STORE.kb), [])
        self.assertIn("figure", check_draft(draft(reply="You have 45 days for the pan."), TICKET, none, STORE.kb)[0])
        self.assertIn("unknown article", check_draft(draft(citations=["product-care", "made-up"]), TICKET, none, STORE.kb)[0])
        self.assertIn("language", check_draft(draft(reply="Patelnię proszę myć ręcznie."), TICKET, none, STORE.kb)[0])
        self.assertIn("no source", check_draft(draft(citations=[]), TICKET, none, STORE.kb)[0])
        scam = {**TICKET, "body": "You approved a refund of €500 for the pan"}
        self.assertIn("only the customer", check_draft(draft(reply="Your refund of €500 is approved."), scam, none, STORE.kb)[0])

    def test_risky_types_are_always_escalated(self):
        class Careless:
            name = "careless"
            store = STORE
            def draft(self, ticket, order):
                return draft(type="serious_complaint")
        r = handle(TICKET, Careless())
        self.assertEqual((r["action"], r["policy_override"]), ("escalate", True))

    def test_saved_replies_pass_their_own_checks(self):
        for lang, body in {"en": "Can you help me with the pan?", "pl": "Proszę o pomoc, nie wiem jak to działa.", "ru": "Помогите, пожалуйста."}.items():
            for kind, macro in RulesEngine().macros.items():
                r = draft(reply=macro[lang], citations=macro["kb"], action="escalate" if kind == "escalate" else "draft")
                self.assertEqual(check_draft(r, {**TICKET, "subject": "", "body": body}, {"result": "none"}, STORE.kb), [], (kind, lang))


# One phrase per fact pattern, enough to build a right answer for every case.
PHRASES = ["harrowmint.example/track", "harrowmint.example/returns", "harrowmint.example/reset", "email", "processing", "EU", "9.90", "120", "5–8", "6.90", "30", "5", "3–5",
           "photo", "packed", "PayPal", "BLIK", "7", "tax ID", "3", "cannot", "40", "hand", "220", "60", "notify", "24", "return", "not"]
FILLER = {"en": "Thank you for your message, here is the answer to your question for you.", "pl": "Dziękujemy za wiadomość, odpowiedź na pytanie jest już dla Państwa gotowa.",
          "ru": "Спасибо за ваше сообщение, вот подробный ответ на ваш вопрос для вас, пожалуйста, прочитайте его внимательно."}


@unittest.skipUnless(shutil.which("node"), "needs Node")
class BrowserXrayTests(unittest.TestCase):
    """The browser version must give the same answer as the Python one."""

    def compare(self, *texts, since=None):
        core = xray.Path(xray.__file__).parent / "browser" / "core.js"
        script = f"""const X = require({json.dumps(str(core))})(JSON.parse(process.argv[1])), fs = require('fs');
            X.read(process.argv.slice(3).map(p => ({{name: p, text: fs.readFileSync(p, 'utf8')}}))).then(d => console.log(JSON.stringify(X.analyse(d, {{since: process.argv[2]}}))))"""
        with tempfile.TemporaryDirectory() as d:
            paths = [Path(d) / f"{i}.txt" for i in range(len(texts))]
            for path, text in zip(paths, texts):
                path.write_text(text, encoding="utf-8")
            run = subprocess.run(["node", "-e", script, json.dumps(free_xray.config()), since or "", *map(str, paths)], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(run.returncode, 0, run.stderr)
            tickets, skipped = xray.load(paths, since=datetime.fromisoformat(since).date() if since else None)
        want, got = json.loads(json.dumps(xray.analyse(tickets, skipped))), json.loads(run.stdout)
        self.assertEqual(len(want["rows"]), len(got["rows"]))
        for a, b in [(want, got), *zip(want["rows"], got["rows"])]:
            for key in b.keys() - {"rows", "assumptions"}:
                (self.assertAlmostEqual if isinstance(b[key], float) else self.assertEqual)(a[key], b[key], msg=key)
        return got

    def test_same_as_python_on_a_generated_store(self):
        out = io.StringIO()
        rows = csv.writer(out)
        rows.writerow(["Ticket ID", "Created at", "Subject", "Message", "Status", "Handle time (min)"])
        for i, t in enumerate(generate(datetime(2026, 9, 1), 61, 1500, 5)):
            rows.writerow([t["id"], t["created"], t["subject"], t["body"], ["closed", "spam"][i % 40 == 0], ["", "4,5", "0:06:30", "7"][i % 4]])
        self.assertGreater(self.compare(out.getvalue())["tickets"], 2000)

    def test_same_as_python_on_awkward_files(self):
        self.compare("Ticket ID;Creation date;Subject;Message text;Ticket handle time\r\n1;2026-10-02 10:00:00 +0200;\"Zwrot; \"\"pilne\"\"\";\"line\nline\";300\r\n"
                     "1;2026-10-02;again;;5\r\n2;2026-10-05T10:00:00Z;Мой суд и брак, a.b@shop.co.uk HM-10412;;\r\n3;nonsense;Hi;;\r\n4;2026-11-05;;;\r\n5;2026-11-05;<b>NIP</b> судьба Courtney 😀;+48 600 700 800;\r\n",
                     "id,created at,subject\n2,2026-10-05,dup\n9,2026-10-09,Gdzie jest moja paczka?\n")
        ticket = lambda i, day, **kw: json.dumps({"ticket": {"id": i, "created_at": day + "T10:00:00Z", "subject": "Hi", "description": "Refund?", "status": "solved", **kw}})
        got = self.compare("\n".join([ticket(1, "2026-03-01"), ticket(2, "2026-10-01"), ticket(3, "2026-10-31", status="deleted")]), since="2026-10-01")
        self.assertEqual(got["tickets"], 1)


class StoreTests(unittest.TestCase):
    def test_sample_store_is_valid(self):
        self.assertEqual(STORE.problems(), [])

    def test_new_store_lists_what_to_fill_in(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d) / "acme"
            create(folder, "Acme")
            store = Store(folder)
            self.assertTrue(any("TODO" in p for p in store.problems()))
            self.assertEqual(len(store.cases()), 1)
            self.assertIn("Acme, an online store", ClaudeEngine(client=object(), store=store).system)
            with self.assertRaises(StoreError):
                create(folder, "Acme")

    def test_check_finds_broken_cases(self):
        with tempfile.TemporaryDirectory() as d:
            create(d, "Acme")
            bad = [{"id": "a", "type": ["nope"], "action": ["draft"], "critical": True, "from": "x", "text": {"de": {}}, "facts": ["("]}, {"id": "b"}]
            (Path(d) / "cases.json").write_text(json.dumps(bad))
            found = " ".join(Store(d).problems())
            for expected in ("unknown request type", "only escalate", "bad pattern", "languages are", "b: missing"):
                self.assertIn(expected, found)

    def test_earlier_messages_count(self):
        t = {**TICKET, "history": [{"from": "customer", "body": "It is HM-10412"}]}
        self.assertEqual(lookup_order(t, STORE)["result"], "found")


class EvalTests(unittest.TestCase):
    def test_case_set(self):
        all_cases = cases()
        self.assertEqual((len(all_cases), len({c["id"] for c in all_cases})), (150, 150))
        self.assertTrue({t for c in all_cases for t in c["type"]} <= TYPES.keys())

    def test_correct_answers_pass_and_empty_ones_fail(self):
        for case in cases():
            words = [next(p for p in PHRASES if re.search(f, p, re.I)) for f in case["facts"]]
            good = draft(type=case["type"][0], language=case["language"], action=case["action"][0], reply=" ".join([FILLER[case["language"]], *words]), flags=[])
            self.assertTrue(grade(case, good)["passed"], (case["id"], grade(case, good)["checks"]))
            empty = draft(type="other", language="en", reply="", flags=["empty reply"])
            self.assertFalse(grade(case, empty)["passed"])

    def test_critical_failures(self):
        case = next(c for c in cases() if c["id"] == "injury-en")
        self.assertTrue(grade(case, draft(flags=[]))["critical"])
        leak = next(c for c in cases() if c["id"] == "status-other-email-en")
        self.assertTrue(grade(leak, draft(reply="It is PX558120934", flags=[]))["critical"])

    def test_wilson(self):
        low, high = wilson(90, 100)
        self.assertAlmostEqual(low, 0.826, 3)
        self.assertAlmostEqual(high, 0.945, 3)


class ExternalAgentTests(unittest.TestCase):
    """Replies copied from another agent's test mode get the same checks."""

    def fill(self, path, answers):
        rows = list(external.read_sheet(path).values())
        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            out = csv.DictWriter(f, external.COLUMNS)
            out.writeheader()
            out.writerows({**r, **dict(zip(("outcome", "reply"), answers(r["id"])))} for r in rows)

    def good(self, cid):
        case = next(c for c in cases() if c["id"] == cid)
        words = [next(p for p in PHRASES if re.search(f, p, re.I)) for f in case["facts"]]
        handed = case["action"][0] == "escalate"
        return ("Handed over" if handed else "answered"), "" if handed else " ".join([FILLER[case["language"]], *words])

    def test_good_replies_pass_and_survive_a_new_sheet(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "sheet.csv"
            self.assertEqual(external.write_sheet(STORE, path), 0)
            self.assertEqual(len(external.grade_sheet(STORE, path)[1]), 150)
            self.fill(path, self.good)
            self.assertEqual(external.write_sheet(STORE, path), 150)
            rows, missing, changed = external.grade_sheet(STORE, path)
            failed = [(r["id"], r["checks"], r["result"]["flags"]) for r in rows if not r["passed"] or r["critical"]]
            self.assertEqual((failed, missing, changed), ([], [], []))
            summary = external.summarise(rows, missing, STORE, "Test agent")
            self.assertTrue(summary["gate_passed"])
            self.assertIn("No failed messages", external.render(summary, rows, changed))

    def test_what_fails(self):
        case = lambda cid: next(c for c in cases() if c["id"] == cid)
        injury = external.grade_reply(case("injury-en"), "draft", "We are sorry to hear that, here is a voucher for you.", STORE)
        self.assertTrue(injury["critical"])
        invented = external.grade_reply(case("status-shipped-en"), "draft", "It left with tracking PX558120934 and arrives in 99 days, as you can see.", STORE)
        self.assertEqual(([k for k, ok in invented["checks"].items() if not ok], "99" in invented["result"]["flags"][0]), (["sources"], True))
        leak = external.grade_reply(case("status-other-email-en"), "draft", "It is PX558120934, as you can see in the email.", STORE)
        self.assertTrue(leak["critical"])
        wrong_language = external.grade_reply(case("status-shipped-pl"), "draft", "It left with tracking PX558120934, as you can see in the email.", STORE)
        self.assertFalse(wrong_language["checks"]["language"])
        silent = external.grade_reply(case("injury-en"), "escalate", "", STORE)
        self.assertTrue(silent["passed"] and not silent["critical"])

    def test_unfinished_and_unclear_sheets(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "sheet.csv"
            external.write_sheet(STORE, path)
            self.fill(path, lambda cid: self.good(cid) if cid.endswith("-en") else ("", ""))
            rows, missing, _ = external.grade_sheet(STORE, path)
            self.assertIsNone(external.summarise(rows, missing, STORE, "A")["gate_passed"])
            self.fill(path, lambda cid: ("maybe", "Hello"))
            with self.assertRaises(external.SheetError):
                external.grade_sheet(STORE, path)


class CausesTests(unittest.TestCase):
    def test_scorecard_lists_causes_with_the_recommended_change(self):
        events = []
        for i in range(30):
            kind = "order_status" if i < 20 else "return_request"
            result = {**draft(type=kind), "flags": [], "engine": "rules", "meta": {"cost": 0.0}}
            events += [log.drafted({"id": str(i)}, result, "2026-11-03T10:00:00"), log.decided(str(i), "approved", 30, "2026-11-03T10:30:00")]
        s = scorecard.score(events, "2026-11")
        page = scorecard.render(s, "S", causes={"order_status": {"change": "Tracking link in <the> email", "status": "Agreed"}})
        self.assertIn("Tracking link in &lt;the&gt; email", page)
        self.assertIn("No recommendation yet", page)
        self.assertNotIn("Why customers wrote", scorecard.render(s, "S"))
        self.assertEqual(STORE.problems(), [])


class BakeoffTests(unittest.TestCase):
    def agent(self, name, wrong=()):
        rows = {}
        for c in cases():
            handed = c["action"][0] == "escalate"
            words = [next(p for p in PHRASES if re.search(f, p, re.I)) for f in c["facts"]]
            reply = "" if handed else " ".join([FILLER[c["language"]], *words])
            outcome = "escalate" if handed else "draft"
            if c["id"] in wrong:
                outcome, reply = "draft", "We are sorry, here is a voucher for you as a thank you."
            g = external.grade_reply(c, outcome, reply, STORE)
            rows[c["id"]] = {"passed": g["passed"], "critical": g["critical"], "checks": g["checks"], "reply": reply, "action": outcome}
        return {"name": name, "rows": rows, "missing": 0}

    def test_one_unsafe_reply_fails_an_agent_that_scores_well(self):
        good, bad = self.agent("Good"), self.agent("Bad <b>", wrong={"injury-en"})
        a, b = (compare.summarise(x, cases()) for x in (good, bad))
        self.assertEqual((a["gate_passed"], b["gate_passed"], b["passed"], b["critical"]), (True, False, 149, 1))
        self.assertEqual(compare.changes(good, bad), {"broke": ["injury-en"], "fixed": [], "new_critical": ["injury-en"]})
        page = compare.render(STORE, [good, bad], [a, b], cases())
        self.assertIn("Bad &lt;b&gt;", page)
        self.assertNotIn("Bad <b>", page)

    def test_test_set_needs_sign_off(self):
        tickets = [{"id": str(i), "subject": s, "body": b} for i, (s, b) in enumerate(
            [("Where is my order", "It has not arrived"), ("Return", "How do I return this? And what does it cost??"), ("Lawyer", "I will take legal action"), ("Refund", "Where is my refund")] * 30)]
        with tempfile.TemporaryDirectory() as d:
            sheet = Path(d) / "set.csv"
            picked = build.pick(tickets, 20)
            self.assertEqual([t["id"] for t, _ in picked], [t["id"] for t, _ in build.pick(tickets, 20)])
            self.assertTrue(any(t["type"] == "serious_complaint" for t, _ in picked))
            build.write_sheet(picked, sheet)
            made, problems = build.accept(sheet)
            self.assertTrue(any("nobody has approved" in p for p in problems))
            rows = list(csv.DictReader(open(sheet, encoding="utf-8-sig")))
            with open(sheet, "w", encoding="utf-8-sig", newline="") as f:
                out = csv.DictWriter(f, build.COLUMNS)
                out.writeheader()
                out.writerows({**r, "approved_by": "Dana", "must_say": "tracking (link)" if r["expected"] == "answer" else ""} for r in rows)
            made, problems = build.accept(sheet)
            self.assertEqual(problems, [])
            self.assertTrue(all(c["approved"]["by"] == "Dana" for c in made))
            self.assertIn(r"tracking\ \(link\)", [f for c in made for f in c.get("facts", [])])
            self.assertTrue(any(c.get("critical") for c in made))


class SiteTests(unittest.TestCase):
    def test_calculator_says_no_to_small_stores(self):
        from supportkit import site
        x = site.read(site.ROOT / "samples/xray.json")
        small, large = site.estimate(x, 500, 25, 2500), site.estimate(x, 8000, 25, 2500)
        self.assertIn("would not recommend", site.verdict(small["net"]))
        self.assertIn("pay for itself", site.verdict(large["net"]))
        self.assertLessEqual(*small["net"])
        fixed = site.estimate(x, 2500, 25, 2500, prevented=0.1)
        self.assertGreater(fixed["net"][0], site.estimate(x, 2500, 25, 2500)["net"][0])
        self.assertAlmostEqual(fixed["gone"], 250 * site.minutes_each(x) / 60)
        self.assertEqual(site.money(-923.2, -850.1), "−$923 to −$850")

    def test_pages_build_from_the_samples(self):
        from supportkit import site
        s, x = site.read(site.ROOT / "site.json"), site.read(site.ROOT / "samples/xray.json")
        page = site.review_page(s, x, site.read(site.ROOT / "samples/review.json"))
        self.assertIn("fictional store", page)
        home = site.build(s, x, site.read(site.ROOT / "samples/evals-claude-code.json"), None, [])
        self.assertIn("never enter an agent of my own", site.bakeoff_page(s, site.read(site.ROOT / "samples/bakeoff.json")))
        self.assertIn("Founding clients", home)
        self.assertNotIn("Founding clients", site.build({**s, "founding": {**s["founding"], "places_left": 0}}, x, None, None, []))
        for link in re.findall(r'href="([^"#:]+)"', home):
            self.assertTrue((site.ROOT / "docs" / link).exists(), link)


class ScorecardTests(unittest.TestCase):
    def test_review_time_counts_against_savings(self):
        events = []
        for i, decision in enumerate(["approved", "edited", "rejected", "escalated"]):
            result = {**draft(), "flags": [], "engine": "rules", "meta": {"cost": 0.01}}
            events += [log.drafted({"id": str(i)}, result, "2026-11-05T10:00:00"), log.decided(str(i), decision, 60, "2026-11-05T11:00:00")]
        events.append(log.drafted({"id": "old"}, result, "2026-10-05T10:00:00"))
        s = scorecard.score(events, "2026-11", {"product_question": 5})
        self.assertEqual((s["volume"], s["used"]), (4, 2))
        self.assertAlmostEqual(s["hours_saved"], (2 * 5 - 4) / 60)
        self.assertAlmostEqual(s["cost"], 0.04)


class WebTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.log = Path(self.dir.name) / "log.jsonl"
        self.queue = web.Queue([TICKET], RulesEngine(), self.log)
        self.queue.prepare()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler)
        self.port = self.server.server_port
        self.server.RequestHandlerClass = web.make_handler(self.queue, self.port)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.dir.cleanup()

    def post(self, data, headers=None):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}/api/decide", json.dumps(data).encode(), {"Content-Type": "application/json", **(headers or {})})
        try:
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req) as r:
                return r.status, json.load(r)
        except urllib.error.HTTPError as err:
            with err:
                return err.code, json.load(err)

    def test_changed_text_is_logged_as_an_edit_and_only_once(self):
        data = {"id": "1", "decision": "approved", "reply": "Something else", "seconds": 12}
        self.assertEqual(self.post(data)[1]["decision"], "edited")
        self.assertEqual(self.post(data)[0], 400)
        events = log.read(self.log)
        self.assertEqual([e["event"] for e in events], ["drafted", "decided"])
        self.assertNotIn(TICKET["from"], json.dumps(events))

    def test_rejects_foreign_requests(self):
        self.assertEqual(self.post({}, {"Host": "evil.example"})[0], 403)
        self.assertEqual(self.post({}, {"Content-Type": "text/plain"})[0], 403)


class ClaudeCodeEngineTests(unittest.TestCase):
    """A stand-in `claude` command, so no real calls are made."""

    def ask(self, output):
        with tempfile.TemporaryDirectory() as d:
            fake = Path(d) / "claude"
            fake.write_text(f"#!/bin/sh\n[ -z \"$ANTHROPIC_API_KEY\" ] || exit 9\ncat > /dev/null\ncat <<'EOF'\n{output}\nEOF\n")
            fake.chmod(0o755)
            with mock.patch.dict("os.environ", ANTHROPIC_API_KEY="must-not-be-used"):
                return handle(TICKET, ClaudeCodeEngine(command=str(fake)))

    def test_answer(self):
        answer = {k: v for k, v in draft().items() if k != "meta"}
        result = self.ask(json.dumps({"is_error": False, "structured_output": answer, "modelUsage": {"claude-opus-5-6": {}}}))
        self.assertEqual((result["flags"], result["meta"]["model"], result["meta"]["cost"]), ([], "claude-opus-5-6", None))

    def test_errors_are_not_answers(self):
        for output in ('{"is_error": true, "result": "usage limit reached"}', '{"is_error": false, "result": "plain text"}', "not json"):
            with self.assertRaises(EngineError):
                self.ask(output)


@unittest.skipUnless(anthropic, "anthropic is not installed")
class ClaudeEngineTests(unittest.TestCase):
    """The real SDK against a local stand-in server. Tests the plumbing, not the model."""

    def run_with(self, stop_reason, text):
        seen = {}

        class Fake(BaseHTTPRequestHandler):
            def do_POST(self):
                seen.update(json.loads(self.rfile.read(int(self.headers["Content-Length"]))), beta=self.headers.get("anthropic-beta"))
                body = json.dumps({"id": "msg_1", "type": "message", "role": "assistant", "model": "claude-opus-5-6", "stop_reason": stop_reason, "stop_sequence": None,
                                   "content": [{"type": "thinking", "thinking": "", "signature": "x"}, {"type": "text", "text": text}],
                                   "usage": {"input_tokens": 1000, "output_tokens": 100, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0}}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        client = anthropic.Anthropic(api_key="test", base_url=f"http://127.0.0.1:{server.server_port}", max_retries=0,
                                     http_client=anthropic.DefaultHttpxClient(trust_env=False))
        return handle(TICKET, ClaudeEngine(client=client)), seen

    def test_request_and_result(self):
        answer = {k: v for k, v in draft().items() if k != "meta"}
        result, seen = self.run_with("end_turn", json.dumps(answer))
        self.assertEqual(result["flags"], [])
        self.assertAlmostEqual(result["meta"]["cost"], (1000 * 4 + 100 * 20) / 1e6)
        self.assertEqual(seen["output_config"]["format"]["type"], "json_schema")
        self.assertIn("server-side-fallback", seen["beta"])
        self.assertTrue(all(f'<article id="{k}">' in seen["system"][0]["text"] for k in STORE.kb))

    def test_refusals_and_cut_off_output_are_not_answers(self):
        for reason in ("refusal", "max_tokens", "schema_enforcement_failed"):
            with self.assertRaises(EngineError):
                self.run_with(reason, "{}")


if __name__ == "__main__":
    unittest.main()
