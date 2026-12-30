"""Build the offer page into docs/ (ready for GitHub Pages).

    python -m supportkit.site            draft, with a banner listing what is missing
    python -m supportkit.site --publish  refuses to build until nothing is missing
"""
import argparse
import json
import sys
from html import escape

from . import ROOT, free_xray

CSS = """
:root{--ink:#14211b;--soft:#4f5d56;--line:#d5ddd8;--deep:#123b2a;--tint:#eaf1ed;--go:#f2c14b}
*{box-sizing:border-box}html{scroll-behavior:smooth}body{margin:0;color:var(--ink);background:#fff;font:18px/1.55 "Segoe UI","Helvetica Neue",Arial,sans-serif}
.w{max-width:1120px;margin:0 auto;padding:0 28px}a{color:var(--deep)}a:focus-visible{outline:3px solid #2a78d6;outline-offset:3px}
.draft{background:#fff3cd;color:#4a3500;padding:12px 0;font-size:16px}.draft ul{margin:4px 0 0;padding-left:20px}
.top{background:var(--deep);color:#fff}.top .w{padding-top:28px;padding-bottom:0}.who{font-weight:600}
h1{font-size:clamp(34px,5vw,58px);line-height:1.06;letter-spacing:-.025em;margin:64px 0 20px;max-width:17ch;text-wrap:balance}
.top p{font-size:20px;max-width:56ch;color:#dbe8e1;margin:0 0 28px}
.btn{display:inline-block;background:var(--go);color:#241a00;font-weight:600;padding:13px 24px;border-radius:6px;text-decoration:none}.btn:hover{background:#ffd268}
.top .also{color:#fff;margin-left:22px}.shot{display:block;width:100%;height:auto;margin-top:56px;border-radius:8px 8px 0 0}
h2{font-size:clamp(26px,3vw,36px);line-height:1.15;letter-spacing:-.015em;margin:0 0 14px;max-width:24ch;text-wrap:balance}section{padding:80px 0 0}
section p{max-width:64ch;margin:0 0 14px}.soft{color:var(--soft)}
.offer{display:grid;grid-template-columns:200px minmax(0,1fr) 190px;gap:12px 36px;padding:28px 0;border-top:1px solid var(--line)}.offer:last-of-type{border-bottom:1px solid var(--line)}
.offer h3{font-size:22px;margin:0;line-height:1.25}.offer ul{margin:0;padding-left:20px}.offer li{margin-bottom:5px}.price{font-size:22px;font-weight:600;text-align:right}
.two{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:28px 64px;align-items:start}
dl{margin:0}dt{font-weight:600}dd{margin:0 0 14px;color:var(--soft)}
.sample{background:var(--tint);border-radius:8px;padding:26px 30px}.sample b{display:block;font-size:38px;line-height:1.1}.sample div{margin-bottom:18px}
video{width:100%;border-radius:8px;background:#000;margin-top:12px}.end{background:var(--tint);margin-top:88px;padding:64px 0}.end p{max-width:58ch}
@media(max-width:760px){.offer,.two{grid-template-columns:1fr}.price{text-align:left}h1{margin-top:44px}section{padding-top:60px}.top .also{display:block;margin:18px 0 0}}
"""


def read(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def missing(site, evals, demo):
    out = []
    if not site["booking_url"].startswith("https://"):
        out.append("Booking link: set booking_url in site.json.")
    if not evals or evals["engine"] == "rules" or evals["gate_passed"] is None:
        out.append("Agent test results: run the full test set with Claude.")
    elif not evals["gate_passed"]:
        out.append("The Claude test run did not pass the release gate.")
    if not demo or demo["engine"] == "rules":
        out.append("Demo video: record it with Claude. The current one is a rehearsal with saved replies.")
    return out


def booking(site):
    url = site["booking_url"]
    return f'<a class="btn" href="{escape(url)}">Book a 20-minute call</a>' if url.startswith("https://") else '<span class="btn">Book a 20-minute call</span>'


def build(site, xray, evals, demo, todo):
    e = escape
    book = booking(site)
    banner = f'<div class="draft"><div class="w"><strong>Draft, not ready to publish</strong><ul>{"".join(f"<li>{e(t)}</li>" for t in todo)}</ul></div></div>' if todo else ""
    scored = ""
    if evals and evals["engine"] != "rules" and evals["gate_passed"] is not None:
        scored = f"<p>Latest run on the demo store: <strong>{evals['passed']} of {evals['scored']} cases passed every check</strong>, with {evals['critical']} critical failures ({e(evals['date'])}, {e(evals['model'])}{', run through Claude Code' if evals['engine'] == 'claude-code' else ''}). {e(site['results_note'])} The demo store's policies are short and tidy. Expect a lower first score on your own tickets; raising it is what the pilot is for.</p>"
    video = ""
    if demo:
        video = f"""<section id="demo"><h2>See it work</h2><p>A store report, five customer messages in three languages, and the tests behind them. The store is fictional.</p>
<video controls preload="none" poster="approval.png" src="demo.mp4"><track kind="captions" srclang="en" label="English" src="demo.vtt"></video></section>"""
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Support automation for Shopify stores | {e(site['name'])}</title><meta name="description" content="Find out which support tickets your Shopify store can automate, then draft the replies with a person approving each one.">
<style>{CSS}</style></head><body>{banner}
<header class="top"><div class="w"><div class="who">{e(site['name'])}</div>
<h1>Your store answers the same tickets every day</h1>
<p>Find out which ones could be drafted for you, and how many hours that might save. The X-ray is free and runs in your browser, so your tickets never leave your computer.</p>
<a class="btn" href="xray.html">Run the free ticket X-ray</a><a class="also" href="sample-xray.html">See a sample report</a>
<img class="shot" src="approval.png" width="1440" height="720" alt="Approval screen: a customer message on the left, the drafted reply with its checks and sources on the right"></div></header>
<main class="w">
<section id="price"><h2>Start free, stop whenever you like</h2><p>You see your own numbers before you pay for anything or share any data.</p>
<div class="offer"><h3><a href="xray.html">Ticket X-ray</a></h3><ul><li>Your tickets sorted by what customers ask for</li><li>Which types to automate and which to leave with people</li><li>Estimated hours saved a month, with every assumption shown</li></ul><div class="price">Free</div></div>
<div class="offer"><h3>Pilot</h3><ul><li>An agent that sorts tickets and drafts replies in English, Polish and Russian, from your own policies</li><li>Your team approves, edits or rejects every draft</li><li>A test set built from your own tickets, run before every change</li></ul><div class="price">{e(site['pilot_price'])}</div></div>
<div class="offer"><h3>Monthly care</h3><ul><li>A scorecard: volume, accuracy, tickets passed to people, hours saved</li><li>Fixes for the request types that get rejected most</li><li>Policy and product updates, retested before they go live</li></ul><div class="price">{e(site['retainer_price'])}</div></div>
</section>
<section class="two"><div><h2>What the X-ray tells you</h2><p>This sample comes from a fictional store with generated tickets, so you can see the report before you export anything.</p><p><a href="sample-xray.html">Read the sample report</a> or <a href="sample-xray.pdf">download the PDF</a>.</p></div>
<div class="sample"><div><b>{xray['per_month']:,.0f}</b>tickets a month</div><div><b>{xray['automate_share']:.0%}</b>are types a draft can answer</div><div style="margin:0"><b>{xray['hours_low']:.0f}–{xray['hours_high']:.0f}</b>hours saved a month, estimated</div></div></section>
{video}
<section class="two"><div><h2>Tested before it touches a customer</h2><p>Every change to the agent has to pass the same test set first. If a legal, safety or privacy message is not handed to a person, the change does not ship, whatever the average score.</p>{scored}</div>
<dl><dt>{evals["cases"] if evals else 150} test messages</dt><dd>{evals["scenarios"] if evals else 50} situations, each in English, Polish and Russian. Yours are added during the pilot.</dd><dt>Six checks on each reply</dt><dd>Request type, when to escalate, language, required facts, sources, and nothing private or forbidden.</dd><dt>Nothing is sent on its own</dt><dd>The agent drafts. A person decides.</dd></dl></section>
<section><h2>Who this suits</h2><p>Shopify stores with about 2,500 support tickets a month or more. With fewer, the monthly care usually costs more than the time it saves, and I will tell you so.</p></section>
</main>
<div class="end"><div class="w"><h2>Start with your own numbers</h2><p>Run the X-ray first. If the hours look worth having, book a call and we will go through the report together.</p><a class="btn" href="xray.html">Run the free ticket X-ray</a><p style="margin:26px 0 0">Already have your report?</p><p>{book}</p></div></div>
</body></html>
"""


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--publish", action="store_true")
    args = p.parse_args()
    docs = ROOT / "docs"
    site, xray = read(ROOT / "site.json"), read(ROOT / "samples/xray.json")
    evals, demo = read(ROOT / "samples/evals-claude.json") or read(ROOT / "samples/evals-claude-code.json"), read(docs / "demo.json")
    if not xray:
        sys.exit("error: run the X-ray first (./deliver.sh)")
    todo = missing(site, evals, demo)
    if args.publish and todo:
        sys.exit("not ready to publish:\n- " + "\n- ".join(todo))
    docs.mkdir(exist_ok=True)
    (docs / "index.html").write_text(build(site, xray, evals, demo, todo), encoding="utf-8")
    (docs / "xray.html").write_text(free_xray.build(site, {**xray, "hourly_cost": None}, CSS, booking(site)), encoding="utf-8")
    print(f"wrote docs/index.html and docs/xray.html ({'draft' if todo else 'ready'})" + "".join(f"\n- {t}" for t in todo))


if __name__ == "__main__":
    main()
