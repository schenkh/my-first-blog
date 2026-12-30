"""Build the offer page into docs/ (ready for GitHub Pages).

    python -m supportkit.site            draft, with a banner listing what is missing
    python -m supportkit.site --publish  refuses to build until nothing is missing
"""
import argparse
import base64
import json
import sys
from html import escape

from . import ROOT, free_xray

CSS = """
:root{color-scheme:light;--ink:#0b0f0d;--soft:#47524c;--line:#d5dbd7;--em:#00a86b;--pink:#ffd6e0;--tint:#f2f5f3}
*{box-sizing:border-box;min-width:0}html{scroll-behavior:smooth;scroll-padding-top:24px}
body{margin:0;color:var(--ink);background:#fff;font:17px/1.55 "Schibsted Grotesk","Segoe UI","Helvetica Neue",Arial,sans-serif;overflow-x:clip}
.w{max-width:1240px;margin:0 auto;padding-left:max(5vw,18px);padding-right:max(5vw,18px)}img{max-width:100%}
a{color:inherit;text-underline-offset:3px}a:focus-visible,button:focus-visible,summary:focus-visible{outline:3px solid var(--ink);outline-offset:3px}
h1,h2,h3{font-weight:800;letter-spacing:-.025em;line-height:1.05;margin:0;text-wrap:balance}
h1{font-size:clamp(38px,5.4vw,66px)}h2{font-size:clamp(30px,3.6vw,46px);max-width:20ch;margin-bottom:18px}h3{font-size:24px;letter-spacing:-.015em}
p{margin:0 0 14px;max-width:62ch}.soft{color:var(--soft)}
.draft{background:#fff3cd;color:#4a3500;padding:10px 0;font-size:15px}.draft ul{margin:2px 0 0;padding-left:20px}
.btn{display:inline-block;background:var(--ink);color:#fff;font-weight:700;padding:15px 26px;border-radius:4px;text-decoration:none;font-size:17px;line-height:1.2}a.btn:hover,label.btn:hover,button.btn:hover{background:#2b3530}
.also{margin-left:22px;font-weight:600}.who{font-weight:800;font-size:18px}.who a{text-decoration:none}
.hero{display:grid;grid-template-columns:minmax(0,1.08fr) minmax(0,.92fr)}
.say{padding:28px max(4vw,18px) 64px max(5vw,18px);display:flex;flex-direction:column}.say h1{margin:auto 0 22px;padding-top:56px}.say p{font-size:20px;max-width:46ch;margin-bottom:28px}.say small{display:block;margin-top:22px;color:var(--soft);font-size:15px}
.shown{background:var(--em);padding:30px max(5vw,18px) 40px max(3.4vw,18px)}.shown .tag{font-weight:700;font-size:15px}
.shown .big{font-size:clamp(54px,7.6vw,104px);font-weight:800;letter-spacing:-.045em;line-height:.95;margin:20px 0 4px}.shown .cap{font-size:19px;font-weight:600;margin-bottom:26px;max-width:26ch}
.grp{border-top:2px solid var(--ink);padding:10px 0 12px}.grp b{display:flex;justify-content:space-between;font-size:16px;margin-bottom:6px}
.row{display:grid;grid-template-columns:minmax(0,13em) minmax(0,1fr) 4.6em;gap:10px;align-items:center;font-size:15px;line-height:1.25;padding:4px 0}.row i{display:block;height:13px;background:var(--ink)}.row.half i{background:#fff}.row.none i{background:none;border:2px solid var(--ink)}.row span:last-child{text-align:right;font-variant-numeric:tabular-nums}
.proof{background:var(--ink);color:#fff;padding:clamp(44px,6vw,84px) 0}.proof h2{max-width:22ch}.proof>.w>p{color:#c9d2cd;font-size:19px}
.three{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:0;margin-top:34px}.three div{border-top:3px solid var(--em);padding:18px 26px 0 0}.three b{display:block;font-size:21px;margin-bottom:6px;letter-spacing:-.01em}.three span{color:#c9d2cd}
section{padding:clamp(52px,7vw,104px) 0 0}
.steps{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));margin-top:30px;border:2px solid var(--ink)}
.step{padding:28px 28px 26px;display:flex;flex-direction:column;border-left:2px solid var(--ink)}.step:first-child{border-left:0}.step.p{background:var(--pink)}.step.e{background:var(--em)}
.step .price{font-size:clamp(34px,3.6vw,48px);font-weight:800;letter-spacing:-.035em;line-height:1;margin:14px 0 4px}.step .when{font-size:15px;font-weight:600;margin-bottom:16px}
.step ul{margin:0 0 20px;padding-left:19px}.step li{margin-bottom:6px}.step .risk{margin-top:auto;border-top:2px solid var(--ink);padding-top:14px;font-size:16px}.step .risk b{display:block}.step .btn{margin-top:18px;align-self:flex-start}
.two{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:28px 72px;align-items:start}
video,.shot{display:block;width:100%;height:auto;border:2px solid var(--ink);border-radius:4px;background:#000;margin-top:26px}
.crop{margin-top:0;aspect-ratio:620/600;background:#fff url(approval.png) right top/auto 111%}
.nums{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));border-top:2px solid var(--ink);border-bottom:2px solid var(--ink);margin:30px 0 22px}.nums div{padding:22px 20px 22px 0}.nums div+div{border-left:2px solid var(--ink);padding-left:26px}
.nums b{display:block;font-size:clamp(40px,5.6vw,76px);font-weight:800;letter-spacing:-.04em;line-height:1}.nums span{font-weight:600}
.fit{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);margin-top:28px}.fit div{padding:26px 28px}.fit .y{background:var(--em)}.fit .n{background:var(--tint)}.fit ul{margin:10px 0 0;padding-left:19px}.fit li{margin-bottom:6px}
details{border-top:2px solid var(--ink);padding:16px 0}details:last-of-type{border-bottom:2px solid var(--ink)}summary{cursor:pointer;font-weight:700;font-size:19px}details p{margin:10px 0 0}
.end{background:var(--em);margin-top:clamp(56px,7vw,104px);padding:clamp(48px,6vw,88px) 0}.end h2{max-width:18ch}.end p{font-size:19px}.end .also{display:inline-block;margin-top:14px}
@media(max-width:900px){.hero,.two,.fit{grid-template-columns:minmax(0,1fr)}.say{padding-bottom:40px}.say h1{padding-top:36px}.shown{padding-left:max(5vw,18px)}
.steps,.three{grid-template-columns:minmax(0,1fr)}.step{border-left:0;border-top:2px solid var(--ink)}.step:first-child{border-top:0}.three div{padding-bottom:18px}
.also{display:block;margin:18px 0 0}.nums{grid-template-columns:minmax(0,1fr)}.nums div+div{border-left:0;border-top:2px solid var(--ink);padding-left:0}}
@media(prefers-reduced-motion:reduce){html{scroll-behavior:auto}}
"""
FONT = ROOT / "docs" / "schibsted-grotesk.woff2"  # SIL Open Font License; hosted here so pages contact nobody else


def font_face(embed=False):
    if not FONT.exists():
        return ""
    src = "data:font/woff2;base64," + base64.b64encode(FONT.read_bytes()).decode() if embed else FONT.name
    return f'@font-face{{font-family:"Schibsted Grotesk";font-weight:400 900;font-display:swap;src:url({src}) format("woff2")}}'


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


GROUPS = (("automate", "A draft can answer these", ""), ("assist", "A draft helps a person", " half"), ("human", "These stay with people", " none"))


def sample_chart(xray):
    """The sample store's tickets, grouped by what could be done with them."""
    top, out = max(r["share"] for r in xray["rows"]), []
    for fit, label, style in GROUPS:
        rows = [r for r in xray["rows"] if r["fit"] == fit]
        bars = "".join(f'<div class="row{style}"><span>{escape(r["name"])}</span><i style="width:{100 * r["share"] / top:.1f}%"></i><span>{"under 1%" if r["share"] < 0.005 else format(r["share"], ".0%")}</span></div>' for r in rows[:3])
        out.append(f'<div class="grp"><b><span>{label}</span><span>{sum(r["share"] for r in rows):.0%}</span></b>{bars}</div>')
    return "".join(out)


def build(site, xray, evals, demo, todo):
    e = escape
    book = booking(site)
    run = '<a class="btn" href="xray.html">Run the free ticket X-ray</a>'
    banner = f'<div class="draft"><div class="w"><strong>Draft, not ready to publish</strong><ul>{"".join(f"<li>{e(t)}</li>" for t in todo)}</ul></div></div>' if todo else ""
    tested = ""
    if evals and evals["engine"] != "rules" and evals["gate_passed"] is not None:
        hard = evals["hard"]
        tested = f"""<section id="tested"><div class="w"><h2>It has to pass {evals['cases']} tests before it drafts a single reply</h2>
<p>The same tests run again after every change. If one legal, safety or privacy message is not handed to a person, the change does not ship, whatever the average score.</p>
<div class="nums"><div><b>{evals['passed']}/{evals['scored']}</b><span>test messages passed every check</span></div><div><b>{evals['critical']}</b><span>unsafe misses</span></div><div><b>{hard['passed']}/{hard['n']}</b><span>deliberately difficult cases passed: typos, impersonation, hidden injuries</span></div></div>
<p class="soft">Latest run on the demo store, {e(evals['date'])}, {e(evals['model'])}{', run through Claude Code' if evals['engine'] == 'claude-code' else ''}. {e(site['results_note'])} The demo store is fictional and its policies are tidy. Expect a lower first score on your own tickets; raising it is what the pilot is for.</p></div></section>"""
    video = ""
    if demo:
        minutes = f"{demo['seconds'] / 60:.1f}".rstrip("0").rstrip(".")
        video = f"""<section id="demo"><div class="w"><h2>Watch it work on five customer messages</h2><p>{minutes} minutes, no sound needed. A store report, messages in three languages, a customer who was hurt, and someone asking about an order that is not theirs. The store is fictional.</p>
<video controls preload="none" poster="approval.png" src="demo.mp4"><track kind="captions" srclang="en" label="English" src="demo.vtt"></video></div></section>"""
    faq = [("Will it answer my customers on its own?", "No. It sorts each ticket and writes a draft. Someone on your team approves, edits or rejects it. Legal threats, injuries and personal data requests always go to a person."),
           ("What do you see of my data?", "For the X-ray, nothing. It runs in your browser and the page is built so that it cannot send your file anywhere. In a pilot, ticket text is read by me and by Anthropic, the company behind the Claude model, under an account in your company's name. We agree that in writing before anything is shared."),
           ("How accurate is the X-ray?", "It sorts by keywords, in English, Polish and Russian, so it makes mistakes. That is why the report shows example subjects for every request type, so you can judge it yourself. The first week of a pilot checks the sorting by hand before any more of your money is spent."),
           ("Which helpdesks does it work with?", "The X-ray reads exports from Gorgias, Zendesk and Freshdesk, and any other CSV with a date and a subject. Connecting the agent to your helpdesk is part of the pilot."),
           ("Do you have client results to show?", "Not yet. This is new, and I would rather say so than show you invented numbers. It is why the first step is free, why every figure on this page is marked as coming from a fictional store, and why the pilot is refundable."),
           ("Why is the X-ray free?", "Because you should not have to pay, or hand over customer data, to find out whether this fits your store. If your numbers are good, you may want the pilot. If they are not, you have lost five minutes."),
           ("Who will I work with?", f"With me, {e(site['name'])}. One person, from the first call to the monthly scorecard.")]
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Support automation for Shopify stores | {e(site['name'])}</title><meta name="description" content="See which support tickets your Shopify store could have drafted for it. The X-ray is free and runs in your browser, so your tickets are never uploaded.">
<style>{font_face()}{CSS}</style></head><body>{banner}
<header class="hero"><div class="say"><div class="who">{e(site['name'])}</div>
<h1>Your team answers the same tickets every day</h1>
<p>See which ones could be drafted for them, and how many hours that would save. It takes five minutes, costs nothing, and your tickets never leave your computer.</p>
<div>{run}<a class="also" href="#demo">Watch the demo</a></div>
<small>For Shopify stores with about 2,500 tickets a month or more.</small></div>
<div class="shown"><div class="tag">What the X-ray shows. This sample is a fictional store.</div>
<div class="big">{xray['hours_low']:.0f}–{xray['hours_high']:.0f}</div><div class="cap">hours a month it estimates drafts could save, from {xray['per_month']:,.0f} tickets a month</div>
{sample_chart(xray)}</div></header>
<div class="proof"><div class="w"><h2>Hard to believe? Check it yourself.</h2><p>You do not know me, so the X-ray is built to need no trust at all.</p>
<div class="three"><div><b>Turn off your internet</b><span>Open the X-ray, disconnect, then choose your file. It still works, because nothing is sent.</span></div>
<div><b>Watch the network</b><span>Press F12 and open the Network tab. Choose your file. No request appears.</span></div>
<div><b>Read the code</b><span>It is one public file. At the very top, it tells your browser to block every connection. <a href="https://github.com/schenkh/my-first-blog/blob/master/docs/xray.html">See it on GitHub</a>.</span></div></div></div></div>
<main>
<section id="offer"><div class="w"><h2>Three steps. You can stop after any of them.</h2><p>Each step has to earn the next one. Here is what each costs, and the most you can lose.</p>
<div class="steps">
<div class="step"><h3>Ticket X-ray</h3><div class="price">Free</div><div class="when">Five minutes, today</div>
<ul><li>Your tickets sorted by what customers ask for</li><li>Which types to automate and which to leave with people</li><li>Estimated hours saved a month, with every assumption shown</li></ul>
<div class="risk"><b>The most you can lose: nothing</b>No sign-up, no email address, no upload.</div>{run}</div>
<div class="step p"><h3>Pilot</h3><div class="price">{e(site['pilot_price'])}</div><div class="when">Fixed price, four weeks</div>
<ul><li>An agent that drafts replies from your own policies, in English, Polish and Russian</li><li>Your team approves, edits or rejects every draft</li><li>A test set built from your own tickets, yours to keep</li><li>Hours saved, measured on your tickets</li></ul>
<div class="risk"><b>The most you can lose: one week</b>{e(site['pilot_promise'])}</div></div>
<div class="step e"><h3>Monthly care</h3><div class="price">{e(site['retainer_price'].replace(' a month', ''))}</div><div class="when">A month, only after a pilot</div>
<ul><li>A scorecard: volume, accuracy, tickets passed to people, hours saved</li><li>Fixes for the request types your team rejects most</li><li>Policy and product updates, retested before they go live</li></ul>
<div class="risk"><b>The most you can lose: one month</b>{e(site['care_promise'])}</div></div>
</div></div></section>
{video}
<section><div class="w two"><div><h2>Nothing reaches a customer without your team</h2><p>Each ticket arrives sorted, with a reply already drafted from your own policies. The draft shows its sources, and automatic checks flag any figure that is not in them.</p><p>One click approves it. Edits and rejections are counted, so you can see where the drafts fall short.</p></div>
<div class="shot crop" role="img" aria-label="A drafted reply with its automatic checks, sources and the Approve, Pass to a person and Reject buttons"></div></div></section>
{tested}
<section><div class="w"><h2>Who should not buy this</h2>
<div class="fit"><div class="y"><h3>A good fit</h3><ul><li>A Shopify store with about 2,500 tickets a month or more</li><li>Customers who write in English, Polish or Russian</li><li>Written policies for returns, delivery and refunds</li></ul></div>
<div class="n"><h3>Not worth it</h3><ul><li>Fewer than about 2,500 tickets a month: the monthly care would cost more than the time it saves</li><li>You want replies sent with nobody checking them</li><li>Most of your support is by phone</li></ul></div></div></div></section>
<section><div class="w"><h2>Questions a careful buyer asks</h2>{"".join(f"<details><summary>{q}</summary><p>{a}</p></details>" for q, a in faq)}</div></section>
</main>
<div class="end"><div class="w"><h2>Start with your own numbers</h2><p>Run the X-ray on your own tickets. If the hours look worth having, book a call and we will read the report together.</p>{run}<br><span class="also" style="margin-left:0">Already have your report? {book.replace('class="btn"', '')}</span></div></div>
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
    (docs / "xray.html").write_text(free_xray.build(site, {**xray, "hourly_cost": None}, font_face(embed=True) + CSS, booking(site)), encoding="utf-8")
    print(f"wrote docs/index.html and docs/xray.html ({'draft' if todo else 'ready'})" + "".join(f"\n- {t}" for t in todo))


if __name__ == "__main__":
    main()
