"""Build docs/xray.html, the free ticket X-ray that runs in the visitor's browser.

One file, no libraries. Its content security policy forbids every connection and allows only its own scripts, so
the browser itself stops the page from sending a ticket anywhere. Built by supportkit.site.
"""
import base64
import hashlib
import json
from html import escape
from pathlib import Path

from .taxonomy import ENGLISH, POLISH, PRIORITY, TYPES
from .xray import ALIASES, ASSUMPTIONS, SKIP_STATUS

SOURCE = Path(__file__).parent / "browser"

REPORT_CSS = """
.report{--ink:#14211b;--soft:#4f5d56;--line:#d5ddd8;color:var(--ink);font:16px/1.5 "Segoe UI","Helvetica Neue",Arial,sans-serif;max-width:1000px}
main.report{margin:0 auto;padding:40px 24px}.report h2{font-size:30px;line-height:1.15;margin:0 0 8px;outline:0}.report h3{font-size:20px;margin:36px 0 10px}
.report p{max-width:68ch;margin:0 0 12px;font-size:16px}.soft{color:var(--soft)}.bad{color:#b3261e;font-weight:600}
.figs{display:flex;flex-wrap:wrap;gap:16px 44px;margin:24px 0}.figs b{display:block;font-size:34px;line-height:1.15}.figs span{color:var(--soft);font-size:15px}
.scroll{overflow-x:auto;margin-bottom:16px}table{border-collapse:collapse;width:100%;font-size:15px}th{text-align:left;color:var(--soft);font-size:13.5px;white-space:nowrap}
th,td{padding:8px 20px 8px 0;border-bottom:1px solid var(--line);vertical-align:top}.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.track{display:block;width:120px;height:12px;margin-top:5px}.fill{display:block;height:12px;background:#2a78d6;border-radius:0 4px 4px 0;min-width:2px}
@media(max-width:600px){.report .bar{display:none}th,td{padding-right:12px}}
@media print{.scroll{overflow:visible}tr{break-inside:avoid}}
"""

PAGE_CSS = """
.top .w{padding-bottom:56px}.top h1{margin:36px 0 16px}.top p{margin-bottom:24px}.who a{color:#fff;text-decoration:none}
.drop{background:#fff;color:var(--ink);border-radius:8px;padding:30px;border:3px dashed #8fb5a1;max-width:760px}.drop.over{border-color:var(--go);background:#fffaf0}
.drop p{color:var(--soft);font-size:16px;margin:12px 0 0}.drop label.btn{cursor:pointer}.drop input{position:absolute;opacity:0;width:1px;height:1px}
.drop input:focus-visible+label{outline:3px solid #2a78d6;outline-offset:3px}button{font:inherit;cursor:pointer}
.plain{background:none;border:0;padding:13px 0;margin-left:20px;color:var(--deep);text-decoration:underline}.btn{border:0}
#status{min-height:1.5em;margin:18px 0 0}#status.bad{color:#b3261e}[hidden]{display:none!important}
.panel{background:var(--tint);border-radius:8px;padding:22px 26px;margin-top:28px}.panel h2{font-size:21px}.fields{display:flex;flex-wrap:wrap;gap:16px 24px}
.fields label{font-size:15px;color:var(--soft)}.fields input,.fields select{display:block;font:16px/1.3 inherit;font-family:inherit;padding:9px 10px;margin-top:4px;border:1px solid #9aa8a0;border-radius:5px;background:#fff;color:var(--ink);max-width:230px}
#hint{font-weight:600}#report{margin-top:44px}.next{margin-top:36px}.next .plain{margin-left:20px}details{border-top:1px solid var(--line);padding:14px 0}details:last-of-type{border-bottom:1px solid var(--line)}summary{cursor:pointer;font-weight:600}details p{margin:10px 0 0}
section ol{padding-left:22px;max-width:64ch}section li{margin-bottom:8px}
@media(max-width:760px){.drop{padding:22px}.plain,.next .plain{margin-left:0;display:block}}
"""


def config(retainer=2500):
    return {"types": [{"key": t.key, "name": t.name, "fit": t.fit, "why": t.why, "patterns": t.patterns} for t in TYPES.values()], "priority": PRIORITY,
            "polish": sorted(POLISH), "english": sorted(ENGLISH), "aliases": ALIASES, "skip_status": sorted(SKIP_STATUS), "assumptions": ASSUMPTIONS, "retainer": retainer}


def data(value):
    """JSON that is safe inside a script element."""
    return json.dumps(value, ensure_ascii=False).replace("<", "\\u003c")


def build(site, sample, css, book):
    script = "\n" + (SOURCE / "core.js").read_text(encoding="utf-8") + (SOURCE / "page.js").read_text(encoding="utf-8")
    digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    policy = f"default-src 'none'; script-src 'sha256-{digest}'; style-src 'unsafe-inline'; connect-src 'none'; form-action 'none'; base-uri 'none'"
    fee = int("".join(c for c in site["retainer_price"] if c.isdigit()))
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="{policy}">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="referrer" content="no-referrer">
<title>Free ticket X-ray | {escape(site['name'])}</title><meta name="description" content="See which support tickets your store could automate. Runs in your browser; your tickets are never uploaded.">
<style>{css}{PAGE_CSS}</style><style id="report-css">{REPORT_CSS}</style></head><body>
<header class="top"><div class="w"><div class="who"><a href="index.html">{escape(site['name'])}</a></div>
<h1>See what your support tickets are made of</h1>
<p>Choose your helpdesk export. You get your most common request types, which ones could be drafted for you, and the hours that might save. It is free, and your tickets stay on your computer.</p>
<noscript><p>This tool needs JavaScript, because it runs in your browser instead of on a server.</p></noscript>
<div class="drop" id="drop" hidden><input type="file" id="file" multiple accept=".csv,.json,.ndjson,.txt,.tsv"><label class="btn" for="file">Choose your export</label><button class="plain" id="sample" type="button">See a sample first</button>
<p>CSV from Gorgias, Freshdesk or Zendesk, or JSON from Zendesk. You can also drop files here. Three months is ideal.</p><div id="status" role="status"></div></div></div></header>
<main class="w">
<div class="panel" id="columns" hidden><h2>Which columns should I use?</h2><div class="fields"><label>Date created<select id="col-created"></select></label><label>Subject<select id="col-subject"></select></label><label>First message<select id="col-body"></select></label></div><p style="margin:18px 0 0"><button class="btn" id="use-columns" type="button">Use these columns</button></p></div>
<div class="panel" id="adjust" hidden><h2>Make it match your store</h2><p id="hint" hidden></p><div class="fields">
<label id="order-row" hidden>Dates are written<select id="order"><option value="month">month first (12/30/2026)</option><option value="day">day first (30/12/2026)</option></select></label>
<label id="unit-row" hidden>Handling times are in<select id="unit"><option value="">not sure, ignore them</option><option value="seconds">seconds</option><option value="minutes">minutes</option></select></label>
<label>First day<input type="date" id="since"></label><label>Last day<input type="date" id="until"></label>
<label>Minutes per ticket, if not in the file<input type="number" id="handle" min="1" max="120" step="0.5" placeholder="{ASSUMPTIONS['handle_minutes']:g}"></label>
<label>Cost of a support hour, in $<input type="number" id="cost" min="1" max="500" step="1" placeholder="Optional"></label></div></div>
<div id="out" hidden><div class="report" id="report"></div>
<div class="next" id="next"><h2>Want a second opinion?</h2><p>Book a free call and share your screen, or save the report and send it to me. Check the examples for names first. I will tell you if a pilot is not worth it.</p>{book}</div>
<p style="margin-top:20px"><button class="plain" style="margin-left:0" id="save" type="button">Save the report</button></p></div>
<section><h2>Check that nothing is sent</h2><p>You should not have to take my word for it.</p>
<ol><li>Open this page, then turn off your internet connection. The tool still works.</li><li>Or press F12, open the Network tab and choose your file. No request appears.</li><li>The page tells your browser to block any connection it might try to make in the background. Look for "Content-Security-Policy" at the top of <a href="https://github.com/schenkh/my-first-blog/blob/master/docs/xray.html">its public code</a>.</li></ol></section>
<section><h2>How to get your export</h2>
<details><summary>Gorgias</summary><p>Go to Analytics, click a metric to open its tickets, then Export and "Export with message content". Each export covers up to 30 days, so make one per month and choose them together. The account owner, an admin or a lead can do this.</p></details>
<details><summary>Zendesk</summary><p>In Admin Center, go to Account, Tools, Reports and run a JSON export of tickets. Unzip it first. The account owner has to ask Zendesk Support to turn exports on, and Team plans do not have them. A CSV export also works, but has subjects only, so the sorting is less certain.</p></details>
<details><summary>Freshdesk</summary><p>In Tickets, filter to the period, click Export and choose CSV. Open "Show multiline text fields" and tick Description. An admin or supervisor can do this.</p></details>
<details><summary>Another helpdesk</summary><p>Any CSV with a creation date and a subject or message column works. If the names are unusual, the tool asks you which is which.</p></details></section>
<section><h2>What it cannot tell you</h2><p>It sorts tickets by looking for words, in English, Polish and Russian, so it makes mistakes. The hours are an estimate built on assumptions shown in the report. Treat the result as a reason to look closer, not as proof.</p></section>
</main><div class="end"><div class="w"><p style="margin:0"><a href="index.html">What happens after the X-ray</a></p></div></div>
<script type="application/json" id="config">{data(config(fee))}</script><script type="application/json" id="sample-data">{data(sample)}</script>
<script>{script}</script></body></html>
"""
