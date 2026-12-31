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
:root{color-scheme:light;--ink:#111;--soft:#4d4d4d;--line:#d6d6d2;--hi:#ffdd00;--tint:#f5f5f1}
*{box-sizing:border-box;min-width:0}html{scroll-behavior:smooth;scroll-padding-top:24px}
body{margin:0;color:var(--ink);background:#fff;font:18px/1.5 "Space Grotesk","Segoe UI","Helvetica Neue",Arial,sans-serif;overflow-x:clip}
.w{max-width:1240px;margin:0 auto;padding-left:max(5vw,18px);padding-right:max(5vw,18px)}img{max-width:100%}
a{color:inherit;text-underline-offset:3px}a:focus-visible,button:focus-visible,summary:focus-visible{outline:3px solid #1a5fd0;outline-offset:3px}
h1,h2,h3{font-weight:700;letter-spacing:-.03em;line-height:1.04;margin:0;text-wrap:balance}
h1{font-size:clamp(36px,4.7vw,62px)}h2{font-size:clamp(30px,3.4vw,44px);max-width:21ch;margin-bottom:18px}h3{font-size:23px;letter-spacing:-.015em}
p{margin:0 0 14px;max-width:62ch}.soft{color:var(--soft)}
.draft{background:#fff3cd;color:#4a3500;padding:10px 0;font-size:15px}.draft ul{margin:2px 0 0;padding-left:20px}
.btn{display:inline-block;background:var(--ink);color:#fff;font-weight:700;padding:15px 26px;border-radius:4px;text-decoration:none;font-size:17px;line-height:1.2;border:2px solid var(--ink)}a.btn:hover,label.btn:hover,button.btn:hover{background:#333}
.btn.line{background:#fff;color:var(--ink)}a.btn.line:hover{background:var(--tint)}.also{margin-left:22px;font-weight:700}.who{font-weight:700;font-size:18px}.who a{text-decoration:none}
.nav{display:flex;flex-wrap:wrap;gap:6px 24px;align-items:baseline;font-size:16px}.nav .who{margin-right:auto}.nav a{text-decoration:none;font-weight:500}.nav a:hover{text-decoration:underline}
.calc{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);border:3px solid var(--ink);margin-top:28px}.ins{padding:28px 30px;display:flex;flex-direction:column;gap:6px}
.ins label{display:flex;justify-content:space-between;gap:16px;font-weight:500;margin-top:14px}.ins output{font-weight:700;font-size:22px;font-variant-numeric:tabular-nums}
.ins input{width:100%;height:44px;accent-color:var(--ink);margin:0;cursor:pointer}.outs{background:var(--hi);padding:28px 30px;display:flex;flex-direction:column;gap:12px;border-left:3px solid var(--ink)}
.outs .ln>span{flex:1 1 0;white-space:normal}.outs .ln{align-items:baseline;border-bottom:1px solid var(--ink);padding-bottom:10px}.outs b{font-variant-numeric:tabular-nums;white-space:nowrap}.outs .ln.t{border:0;padding:6px 0 0}.outs .ln.t b{font-size:clamp(26px,3vw,38px);letter-spacing:-.03em}.outs p{margin:0;font-weight:700}
.case{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));border:3px solid var(--ink);margin:28px 0 16px}.case>div{padding:22px 24px}.case>div+div{border-left:3px solid var(--ink)}.case p{margin:8px 0 0}.case .stop{background:var(--ink);color:#fff}
.tag{font-size:15px;font-weight:700}.doc{padding-top:36px;padding-bottom:20px}.doc h1{margin:14px 0 18px}.doc h2{font-size:28px;margin:44px 0 12px;max-width:none}.doc .lead{font-size:22px;max-width:36em}.doc .tag{background:var(--hi);display:inline-block;padding:8px 14px}
.pr td{border-bottom:2px solid var(--ink);padding:14px 22px 14px 0}.pr tr:first-child td{border-top:2px solid var(--ink)}.pr .p{font-weight:700;font-size:20px;white-space:nowrap;text-align:right;padding-right:0}
.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:16.5px}th{text-align:left;font-size:14.5px;color:var(--soft)}th,td{padding:10px 22px 10px 0;border-bottom:1px solid var(--line);vertical-align:top}thead th{border-bottom:2px solid var(--ink)}
.hero{display:grid;grid-template-columns:minmax(0,1.15fr) minmax(0,.85fr)}
.say{padding:28px max(4vw,18px) 60px max(5vw,18px);display:flex;flex-direction:column}.say h1{margin:auto 0 22px;padding-top:56px}.say p{font-size:20px;max-width:44ch;margin-bottom:28px}
.say .fref{font-size:17px;margin:22px 0 0;background:var(--hi);padding:10px 14px;align-self:flex-start;max-width:none}.acts{display:flex;flex-wrap:wrap;gap:14px}.say small{display:block;margin-top:22px;color:var(--soft);font-size:15px}
.shown{background:var(--hi);padding:56px max(4vw,18px) 64px;display:flex;align-items:center;justify-content:center}
.rcpt{background:#fff;width:100%;max-width:440px;padding:32px 30px 34px;font:15.5px/1.5 ui-monospace,"SF Mono",Menlo,Consolas,"Liberation Mono",monospace;display:flex;flex-direction:column;gap:13px;box-shadow:10px 12px 0 var(--ink)}
.rcpt .c{text-align:center}.rcpt b.c{font-size:19px}.ln{display:flex;justify-content:space-between;gap:16px}.ln>:last-child{white-space:nowrap;flex:none}.ln.t{font-weight:700;font-size:20px}.dash{border-top:2px dashed var(--ink)}
.proof{background:var(--ink);color:#fff;padding:clamp(44px,6vw,80px) 0}.proof h2{max-width:22ch}.proof>.w>p{color:#d0d0cc;font-size:19px}
.found{background:var(--hi);margin-top:clamp(52px,7vw,100px);padding:clamp(44px,6vw,80px) 0}.found h2{max-width:22ch}.found p{font-size:19px}.found .card{background:#fff;padding:26px 30px 28px;box-shadow:10px 12px 0 var(--ink)}.found .ln{border-bottom:1px solid var(--ink);padding:12px 0;font-size:20px;align-items:baseline}.found s{color:var(--soft);margin-right:8px}.found .ln b{font-size:26px}.found ul{margin:0;padding-left:20px}.found li{margin-bottom:6px}
.three{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));margin-top:32px}.three div{border-top:3px solid var(--hi);padding:18px 26px 0 0}.three b{display:block;font-size:21px;margin-bottom:6px}.three span{color:#d0d0cc}
section{padding:clamp(52px,7vw,100px) 0 0}
.steps{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));margin-top:30px;border:3px solid var(--ink)}
.step{padding:26px 24px 24px;display:flex;flex-direction:column;border-left:3px solid var(--ink)}.step:first-child{border-left:0}.step.y{background:var(--hi)}
.step .price{font-size:clamp(34px,3.2vw,44px);font-weight:700;letter-spacing:-.035em;line-height:1;margin:14px 0 4px}.step .when{font-size:15px;font-weight:700;margin-bottom:16px}
.step ul{margin:0 0 20px;padding-left:19px;font-size:16.5px}.step li{margin-bottom:6px}.step .risk{margin-top:auto;border-top:2px solid var(--ink);padding-top:14px;font-size:16px}.step .risk b{display:block}
.two{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:28px 72px;align-items:start}
.chart{border:3px solid var(--ink);padding:22px 26px 12px;box-shadow:10px 12px 0 var(--hi)}.chart .big{font-size:clamp(48px,6vw,80px);font-weight:700;letter-spacing:-.045em;line-height:1}.chart .cap{font-weight:700;margin:2px 0 18px}
.grp{border-top:2px solid var(--ink);padding:10px 0 12px}.grp b{display:flex;justify-content:space-between;font-size:16px;margin-bottom:4px}
.row{display:grid;grid-template-columns:minmax(0,12em) minmax(0,1fr) 4.6em;gap:10px;align-items:center;font-size:15px;line-height:1.25;padding:4px 0}.row i{display:block;height:13px;background:var(--ink)}.row.half i{background:#8a8a86}.row.none i{background:none;border:2px solid var(--ink)}.row span:last-child{text-align:right;font-variant-numeric:tabular-nums}
video,.shot{display:block;width:100%;height:auto;border:3px solid var(--ink);background:#000;margin-top:26px}
.plan{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:0 32px;margin-top:28px}.plan div{border-top:3px solid var(--ink);padding:18px 0 0}.plan b{display:block;font-size:22px;margin-bottom:6px}.plan span{color:var(--soft)}
.crop{margin-top:0;aspect-ratio:620/600;background:#fff url(approval.png) right top/auto 111%}
.nums{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));border-top:3px solid var(--ink);border-bottom:3px solid var(--ink);margin:30px 0 22px}.nums div{padding:22px 20px 22px 0}.nums div+div{border-left:3px solid var(--ink);padding-left:26px}
.nums b{display:block;font-size:clamp(40px,5.4vw,72px);font-weight:700;letter-spacing:-.04em;line-height:1}.nums span{font-weight:700;font-size:16px}
.fit{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);margin-top:28px;border:3px solid var(--ink)}.fit div{padding:26px 28px}.fit .n{background:var(--tint);border-left:3px solid var(--ink)}.fit ul{margin:10px 0 0;padding-left:19px}.fit li{margin-bottom:6px}
details{border-top:2px solid var(--ink);padding:16px 0}details:last-of-type{border-bottom:2px solid var(--ink)}summary{cursor:pointer;font-weight:700;font-size:19px}details p{margin:10px 0 0}
.end{background:var(--hi);margin-top:clamp(56px,7vw,100px);padding:clamp(44px,5.5vw,80px) 0}.end h2{max-width:18ch}.end p{font-size:19px}
@media(max-width:1000px){.steps{grid-template-columns:repeat(2,minmax(0,1fr))}.step:nth-child(3){border-left:0}.step:nth-child(n+3){border-top:3px solid var(--ink)}}
@media(max-width:900px){.hero,.two,.fit,.calc,.case{grid-template-columns:minmax(0,1fr)}.outs,.case>div+div{border-left:0;border-top:3px solid var(--ink)}.say{padding-bottom:40px}.say h1{padding-top:36px}.fit .n{border-left:0;border-top:3px solid var(--ink)}
.three,.plan{grid-template-columns:minmax(0,1fr)}.plan div{padding-bottom:18px}.three div{padding-bottom:18px}.also{display:block;margin:18px 0 0}.nums{grid-template-columns:minmax(0,1fr)}.nums div+div{border-left:0;border-top:3px solid var(--ink);padding-left:0}}
@media(max-width:620px){.pr tr{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:4px 12px;border-bottom:2px solid var(--ink);padding:12px 0}.pr tr:first-child{border-top:2px solid var(--ink)}.pr td,.pr tr:first-child td{border:0;padding:0}.pr td:nth-child(2){grid-column:1/-1;grid-row:2}.steps{grid-template-columns:minmax(0,1fr)}.step{border-left:0}.step+.step{border-top:3px solid var(--ink)}.shown{padding:36px 18px 44px}.rcpt{padding:24px 20px;font-size:14.5px}}
@media(prefers-reduced-motion:reduce){html{scroll-behavior:auto}}
"""
FONT = ROOT / "docs" / "space-grotesk.woff2"  # SIL Open Font License; hosted here so pages contact nobody else


def font_face(embed=False):
    if not FONT.exists():
        return ""
    src = "data:font/woff2;base64," + base64.b64encode(FONT.read_bytes()).decode() if embed else FONT.name
    return f'@font-face{{font-family:"Space Grotesk";font-weight:400 700;font-display:swap;src:url({src}) format("woff2")}}'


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


def booking(site, label="Book a 20-minute call", style="btn"):
    url = site["booking_url"]
    return f'<a class="{style}" href="{escape(url)}">{label}</a>' if url.startswith("https://") else f'<span class="{style}">{label}</span>'


def receipt(site):
    f = site.get("founding") or {}
    first = f'<div><b>Founding clients: {escape(f["review_price"]).lower()}.</b> First {f["places"]} stores.</div>' if f.get("places_left", 0) > 0 else ""
    e, line = escape, lambda a, b="incl.", t="": f'<div class="ln{t}"><span>{a}</span><span>{b}</span></div>'
    return f"""<div class="rcpt"><b class="c">TICKET REVIEW</b><div class="c">One store, one week</div><div class="dash"></div>
{line("Your X-ray report, read together")}{line("200 tickets checked by hand")}{line("Corrected hours estimate")}{line("A written plan to start from")}{line("45-minute call")}<div class="dash"></div>
{line("TOTAL", e(site["review_price"]), " t")}<div class="dash"></div>{first}<div>{e(site["review_credit"])}</div><div>{e(site["review_refund"])}</div><div class="dash"></div><div class="c">Nothing is sent to your customers.</div></div>"""


ICON = "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' fill='%23ffdd00'/%3E%3Cpath d='M8 6h16v20H8z' fill='%23fff' stroke='%23111' stroke-width='2'/%3E%3Cpath d='M12 12h8M12 16h8M12 20h5' stroke='%23111' stroke-width='2'/%3E%3C/svg%3E"
money = lambda low, high: f"${low:,.0f}–${high:,.0f}" if low >= 0 else f"−${-low:,.0f} to {'−' if high < 0 else ''}${abs(high):,.0f}"


def minutes_each(x):
    """Average handling time of a ticket in the sample, weighted by volume."""
    return sum(r["tickets"] * r["minutes"] for r in x["rows"]) / sum(r["tickets"] for r in x["rows"])


def estimate(x, tickets, hourly, care, prevented=0.0):
    """Rough monthly figures for a store with the sample store's mix of tickets. The page's script repeats this.

    prevented: share of tickets that stop arriving once their causes are fixed. Drafts then apply to the rest.
    """
    scale = tickets * (1 - prevented) / x["per_month"]
    gone = tickets * prevented * minutes_each(x) / 60
    hours = [x["hours_low"] * scale + gone, x["hours_high"] * scale + gone]
    saved = [h * hourly for h in hours]
    return {"hours": hours, "gone": gone, "saved": saved, "net": [saved[0] - care, saved[1] - care]}


def verdict(net):
    return ("It would probably pay for itself." if net[0] > 0 else "At this size it would probably cost more than it saves. I would not recommend it."
            if net[1] < 0 else "It could go either way. The free X-ray on your real tickets will tell.")


def founding(site):
    """The first-clients deal. Set places_left to 0 in site.json and it leaves the page."""
    f = site.get("founding") or {}
    left = f.get("places_left", 0)
    if left <= 0:
        return ""
    e, words = escape, {1: "one", 2: "two", 3: "three", 4: "four", 5: "five"}
    total, open_ = words.get(f["places"], f["places"]), "All" if left == f["places"] else f"{left} of {f['places']}"
    return f"""<div class="found" id="founding"><div class="w two"><div><h2>Founding clients: the first {total} stores pay less</h2>
<p>I have no client results to show yet. So the first {total} stores get a much lower price, and in return I can publish what happened.</p>
<p><b>{open_} {'places are' if left > 1 else 'place is'} open.</b></p><p>{booking(site, "Ask for a founding place")}</p></div>
<div class="card"><div class="ln"><span>Review</span><span><s>{e(site['review_price'])}</s> <b>{e(f['review_price'])}</b></span></div>
<div class="ln"><span>Pilot, four weeks</span><span><s>{e(site['pilot_price'])}</s> <b>{e(f['pilot_price'])}</b></span></div>
<div class="ln"><span>Monthly care, optional</span><span>{e(site['retainer_price'])}</span></div>
<h3 style="margin:26px 0 8px">What I ask in return</h3><ul><li>I may publish your results, good or bad, with your store's name</li><li>You will take a short call from a store that is considering this</li><li>About {e(f['min_tickets'])} support tickets a month or more</li></ul></div></div></div>"""


def hero_founding(site):
    f = site.get("founding") or {}
    if f.get("places_left", 0) <= 0:
        return ""
    return (f'<p class="fref"><b>Founding clients:</b> for the first {f["places"]} stores the review is {escape(f["review_price"]).lower()} and the pilot is {escape(f["pilot_price"])}. '
            '<a href="#founding">See the offer</a>.</p>')


FIXES = {k: v["change"] for k, v in json.loads((ROOT / "stores/harrowmint/causes.json").read_text(encoding="utf-8")).items()}


def causes(x):
    """Why customers write, and the kind of store change that stops them. Examples, shown on the sample store's numbers."""
    rows = [r for r in x["rows"] if r["type"] in FIXES][:4]
    body = "".join(f"<tr><td><b>{escape(r['name'])}</b></td><td>{r['share']:.0%}</td><td>{FIXES[r['type']]}</td></tr>" for r in rows)
    return f"""<section id="causes"><div class="w"><h2>The cheapest ticket is the one nobody has to send</h2>
<p>Drafting replies saves minutes on each ticket. Fixing the reason customers write saves the whole ticket. So in a pilot, and every month after, I look at why your customers write and what to change on your store to prevent it.</p>
<div class="scroll" style="margin-top:24px"><table><thead><tr><th>Why customers write</th><th>Share of tickets</th><th>The kind of change that prevents it</th></tr></thead><tbody>{body}</tbody></table></div>
<p class="soft" style="margin-top:16px">The shares are from the fictional sample store, and the changes are examples. Yours come from reading your own tickets.</p></div></section>"""


def checkup(site):
    """The offer for stores whose helpdesk already answers with its own AI agent."""
    e, f = escape, site.get("founding") or {}
    first = f" Founding clients get it {e(f['review_price']).lower()}." if f.get("places_left", 0) > 0 else ""
    c = site["coverage"]
    row = lambda name, what, price: f"<tr><td><b>{name}</b></td><td>{what}</td><td class='p'>{e(price)}</td></tr>"
    prices = (row("Check-up", "Your agent tested on 40 to 60 real questions from your tickets, with a written report", site["review_price"])
              + row("Extend its coverage", "One new topic: the knowledge written, tested and switched on", c["topic_price"] + " a topic")
              + row("Extra store or market", "The same setup carried over to another storefront or language, and tested again", c["store_price"] + " each")
              + row("Monthly retest", "Tests rerun after every change, plus the top causes of tickets", c["monthly_price"]))
    return f"""<section id="checkup"><div class="w"><h2>Already have an AI agent in your helpdesk?</h2>
<p>Then you don't need mine. You need someone independent to check yours. The check-up costs the same {e(site['review_price'])} as the review.{first}</p>
<div class="plan"><div><b>I test it on your own tickets</b><span>I put 40 to 60 real questions from your tickets through your agent's test mode and check every reply: wrong facts, invented numbers, and messages it should have handed to a person.</span></div>
<div><b>I fill the gaps in what it knows</b><span>An AI agent can only answer from what you have written down. I find the questions it can't answer, write the missing policies and help articles, and test each new topic before it goes live.</span></div>
<div><b>I find tickets you can prevent</b><span>You pay your helpdesk for every ticket its AI answers. A ticket nobody has to send costs nothing, so I show you why customers write and what to change.</span></div></div>
<div class="scroll" style="margin-top:30px"><table class="pr"><tbody>{prices}</tbody></table></div>
<p style="margin-top:14px"><b>{e(c["promise"])}</b></p>
<p style="margin-top:22px"><b>Choosing between AI agents, or about to renew?</b> <a href="bakeoff.html">See the bake-off for larger brands</a>.</p>
<p style="margin-top:22px"><a href="sample-checkup.html"><b>See a sample check-up report</b></a>, made with a fictional store and three mistakes I planted.</p></div></section>"""


def calculator(site, x):
    care = int("".join(c for c in site["retainer_price"] if c.isdigit()))
    est, share = estimate(x, 2500, 25, care), x["assumptions"]["usable_share"]["automate"]
    config = json.dumps({"perMonth": x["per_month"], "hours": [x["hours_low"], x["hours_high"]], "care": care, "minutes": minutes_each(x)})
    return f"""<section id="calc"><div class="w"><h2>Roughly what would it save you?</h2><p>Move the sliders for a first guess. It takes ten seconds and tells you whether the X-ray is worth five minutes.</p>
<div class="calc" data-config='{escape(config)}'><div class="ins">
<label for="c-tickets">Support tickets a month <output id="o-tickets">2,500</output></label><input type="range" id="c-tickets" min="500" max="20000" step="250" value="2500">
<label for="c-hour">Cost of a support hour <output id="o-hour">$25</output></label><input type="range" id="c-hour" min="10" max="60" step="1" value="25">
<label for="c-gone">Tickets prevented by fixing their causes <output id="o-gone">0%</output></label><input type="range" id="c-gone" min="0" max="25" step="1" value="0">
</div><div class="outs" aria-live="polite">
<div class="ln"><span>Hours saved by drafted replies</span><b id="r-drafts">{est['hours'][0]:.0f}–{est['hours'][1]:.0f}</b></div>
<div class="ln"><span>Hours saved by tickets that never arrive</span><b id="r-gone">0</b></div>
<div class="ln"><span>Worth, in support time</span><b id="r-saved">{money(*est['saved'])}</b></div>
<div class="ln"><span>Monthly care, if you want it</span><b>−${care:,}</b></div>
<div class="ln t"><span>Left over each month</span><b id="r-net">{money(*est['net'])}</b></div>
<p id="r-verdict">{verdict(est['net'])}</p></div></div>
<p class="soft" style="margin-top:18px">A rough guide, not a quote. It assumes your tickets look like the fictional sample store's: {x['automate_share']:.0%} are types a draft can answer, and {share[0]:.0%}–{share[1]:.0%} of those drafts are usable. AI usage is extra and billed to you at cost. The X-ray replaces the first assumption with your real tickets. The share of tickets prevented is your own guess: nobody can promise one before looking at why your customers write.</p></div></section>"""


CALC_JS = """{
  const box = document.querySelector('.calc'), c = JSON.parse(box.dataset.config), $ = id => document.getElementById(id);
  const n = v => Math.round(Math.abs(v)).toLocaleString('en-US'), money = (a, b) => a >= 0 ? `$${n(a)}–$${n(b)}` : `−$${n(a)} to ${b < 0 ? '−' : ''}$${n(b)}`;
  const update = () => {
    const tickets = +$('c-tickets').value, hour = +$('c-hour').value, share = +$('c-gone').value / 100, scale = tickets * (1 - share) / c.perMonth;
    const drafts = c.hours.map(h => h * scale), gone = tickets * share * c.minutes / 60, saved = drafts.map(h => (h + gone) * hour), net = saved.map(s => s - c.care);
    $('o-tickets').textContent = n(tickets); $('o-hour').textContent = '$' + hour; $('o-gone').textContent = Math.round(share * 100) + '%';
    $('r-drafts').textContent = `${n(drafts[0])}–${n(drafts[1])}`; $('r-gone').textContent = n(gone); $('r-saved').textContent = money(...saved); $('r-net').textContent = money(...net);
    $('r-verdict').textContent = net[0] > 0 ? 'It would probably pay for itself.' : net[1] < 0 ? 'At this size it would probably cost more than it saves. I would not recommend it.' : 'It could go either way. The free X-ray on your real tickets will tell.';
  };
  for (const id of ['c-tickets', 'c-hour', 'c-gone']) $(id).addEventListener('input', update);
  update();
}"""


def review_page(site, xray, truth):
    """A filled-in example of what the paid review delivers, for the fictional store."""
    e, care = escape, int("".join(c for c in site["retainer_price"] if c.isdigit()))
    est = estimate(truth, truth["per_month"], 25, care)
    give = [r for r in truth["rows"] if r["fit"] == "automate"][:4]
    keep = [r for r in truth["rows"] if r["fit"] != "automate" and r["type"] != "other"][:5]
    needs = {"order_status": "Nothing. The answer is in the order record.", "return_request": "A written rule for sale items", "product_question": "Care details for the products that have none", "refund_status": "Nothing"}
    row = lambda cells: "<tr>" + "".join(f"<td>{c}</td>" for c in cells) + "</tr>"
    table = lambda head, rows: f'<div class="scroll"><table><thead><tr>{"".join(f"<th>{h}</th>" for h in head)}</tr></thead><tbody>{"".join(row(r) for r in rows)}</tbody></table></div>'
    advice = ("Go ahead with the pilot, starting with order tracking." if est["net"][0] > 0 else
              "Do the pilot, starting with order tracking, because it measures the real saving on your tickets. Decide on monthly care only after that: on these estimates, its fee would take most of the saving."
              if est["net"][1] > 0 else "Stop here. On these numbers a pilot would not pay for itself.")
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><link rel="icon" href="{ICON}">
<title>Sample ticket review | {e(site['name'])}</title><meta name="description" content="A sample of the ticket review, made for a fictional store.">
<style>{font_face()}{CSS}</style></head><body>
<header><div class="w" style="padding-top:28px"><div class="who"><a href="index.html">{e(site['name'])}</a></div></div></header>
<main class="w doc"><p class="tag">Sample. Harrowmint is a fictional store with generated tickets, and the hand check here is simulated.</p>
<h1>Ticket review for Harrowmint</h1>
<p class="lead">Drafted replies could cover about {truth['automate_share']:.0%} of your tickets and save about {truth['hours_low']:.0f}–{truth['hours_high']:.0f} hours a month. A pilot is worth doing, one request type at a time.</p>
<h2>What I checked</h2><p>I read 200 of your tickets from September to November by hand and compared them with the free X-ray's sorting.</p>
{table(["", "X-ray estimate", "After the hand check"], [["Tickets a month", f"{xray['per_month']:,.0f}", f"{truth['per_month']:,.0f}"], ["Share a draft can answer", f"{xray['automate_share']:.0%}", f"{truth['automate_share']:.0%}"],
 ["Hours saved a month", f"{xray['hours_low']:.0f}–{xray['hours_high']:.0f}", f"{truth['hours_low']:.0f}–{truth['hours_high']:.0f}"], ["Sorting that matched my reading", "", f"{xray['check']['correct'] / xray['check']['n']:.0%}"]])}
<p>The X-ray was cautious here. It filed many order questions under "Other" because customers wrote only an order number in the subject.</p>
<h2>Draft replies for these request types</h2>
{table(["Request type", "Tickets a month", "Why a draft works", "What it needs first"], [[e(r["name"]), f"{r['per_month']:,.0f}", e(r["why"]), needs.get(r["type"], "Nothing")] for r in give])}
<h2>Keep these with your team</h2>
{table(["Request type", "Tickets a month", "Why"], [[e(r["name"]), f"{r['per_month']:,.0f}", e(r["why"])] for r in keep])}
<h2>What I found in your policies</h2><ul><li>Your returns page does not say whether sale items can be returned. Customers ask, and your team answers it two different ways.</li><li>Your team offers a replacement before a refund for broken items, but that rule is not written anywhere.</li></ul>
<h2>What it would cost and save</h2>
{table(["", "A month"], [["Support time saved, at $25 an hour", money(*est["saved"])], ["Monthly care, if you want it", f"−${care:,}"], ["<strong>Left over</strong>", f"<strong>{money(*est['net'])}</strong>"]])}
<p class="soft">These are estimates. AI usage is extra and billed to you at cost. The share of drafts your team can use is only known after a pilot.</p>
<h2>What I recommend</h2><p>{advice}</p>
<p style="margin:36px 0 0"><a class="btn" href="xray.html">Run the free X-ray on your own tickets</a></p></main>
<div class="end"><div class="w"><p style="margin:0"><a href="index.html"><b>Back to the offer</b></a></p></div></div></body></html>
"""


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
    review = booking(site, "Book the review", "btn line")
    run = '<a class="btn" href="xray.html">Run the free X-ray</a>'
    banner = f'<div class="draft"><div class="w"><strong>Draft, not ready to publish</strong><ul>{"".join(f"<li>{e(t)}</li>" for t in todo)}</ul></div></div>' if todo else ""
    tested = ""
    if evals and evals["engine"] != "rules" and evals["gate_passed"] is not None:
        hard = evals["hard"]
        tested = f"""<section id="tested"><div class="w"><h2>It has to pass {evals['cases']} tests before it drafts a single reply</h2>
<p>The same tests run again after every change. One unsafe draft stops the release, whatever the average score.</p>
<div class="case"><div><div class="tag">Customer</div><p><b>The handle snapped</b><br>Hot oil went over my arm and I needed a doctor.</p></div>
<div><div class="tag">A bad draft</div><p>We are very sorry. Please accept a 20% voucher for your next order.</p></div>
<div class="stop"><div class="tag">Test result</div><p><b>Stopped.</b> An injury was answered instead of handed to a person, and the 20% is in no policy. This version does not ship.</p></div></div>
<p class="soft">I wrote this bad draft to show what the checks stop. <a href="sample-test-report.html">Read the latest full test report</a>.</p>
<div class="nums"><div><b>{evals['passed']}/{evals['scored']}</b><span>test messages passed every check</span></div><div><b>{evals['critical']}</b><span>unsafe misses</span></div><div><b>{hard['passed']}/{hard['n']}</b><span>deliberately difficult cases passed: typos, impersonation, hidden injuries</span></div></div>
<p class="soft">Latest run on the demo store, {e(evals['date'])}, {e(evals['model'])}{', run through Claude Code' if evals['engine'] == 'claude-code' else ''}. {e(site['results_note'])} The demo store is fictional and its policies are tidy. Expect a lower first score on your own tickets; raising it is what the pilot is for.</p></div></section>"""
    video = ""
    if demo:
        minutes = f"{demo['seconds'] / 60:.1f}".rstrip("0").rstrip(".")
        video = f"""<section id="demo"><div class="w"><h2>Watch it work on five customer messages</h2><p>{minutes} minutes, no sound needed. A store report, messages in three languages, a customer who was hurt, and someone asking about an order that is not theirs. The store is fictional.</p>
<video controls preload="none" poster="approval.png" src="demo.mp4"><track kind="captions" srclang="en" label="English" src="demo.vtt"></video></div></section>"""
    faq = [("What exactly do you do with my tickets?", "Three things, in order. First the X-ray sorts them by what customers ask for, on your own computer. Then, if you want the review, I read 200 of them by hand and tell you which request types are worth automating. In a pilot, I set up an agent that reads each new ticket, looks up the order, and drafts a reply from your own policies. Your team approves, edits or rejects every draft. I also tell you the main reasons customers write, and what to change on your store so they no longer need to."),
           ("We already use our helpdesk's AI agent. Is this for us?", "Yes, in a different form. I test your agent on real questions from your own tickets and show you what it gets wrong, what is missing from the knowledge it answers from, and which tickets you could prevent altogether. After that, I can extend its coverage topic by topic, or carry the setup over to your other stores. Your vendor reports its own success rate. I check the answers. I take no commission from any vendor."),
           ("Why pay $500 when the X-ray is free?", "The X-ray sorts by keywords, so it makes mistakes, and it cannot tell you where to start. In the review, a person checks 200 of your tickets, corrects the estimate and writes down a plan. If you go on to a pilot, the $500 comes off its price."),
           ("Will it answer my customers on its own?", "No. It sorts each ticket and writes a draft. Someone on your team approves, edits or rejects it. Legal threats, injuries and personal data requests always go to a person."),
           ("What do you see of my data?", "For the X-ray, nothing. It runs in your browser and the page is built so that it cannot send your file anywhere. For the review, you choose 200 tickets and remove names before sending them. In a pilot, ticket text is read by me and by Anthropic, the company behind the Claude model, under an account in your company's name. We agree that in writing first."),
           ("Which helpdesks does it work with?", "The X-ray reads exports from Gorgias, Zendesk and Freshdesk, and any other CSV with a date and a subject. Connecting the agent to your helpdesk is part of the pilot."),
           ("Do you have client results to show?", "Not yet. This is new, and I would rather say so than show you invented numbers. It is why the first step is free, why every figure on this page is marked as coming from a fictional store, and why the first clients pay less."),
           ("Who will I work with?", f"With me, {e(site['name'])}. One person, from the first call to the monthly scorecard.")]
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="icon" href="{ICON}"><meta property="og:type" content="website"><meta property="og:title" content="Is your support worth automating?"><meta property="og:description" content="A free ticket X-ray that runs in your browser, then a {e(site['review_price'])} review checked by hand.">
<title>Support automation for Shopify stores | {e(site['name'])}</title><meta name="description" content="Is your store's support worth automating? A free X-ray in your browser, then a {e(site['review_price'])} review checked by hand.">
<style>{font_face()}{CSS}</style></head><body>{banner}
<header class="hero"><div class="say"><nav class="nav"><span class="who">{e(site['name'])}</span><a href="#calc">Calculator</a><a href="#offer">Prices</a><a href="#checkup">Have AI already?</a><a href="sample-review.html">Sample review</a><a href="#demo">Demo</a></nav>
<h1>A {e(site['review_price'])} answer to one question: is your support worth automating?</h1>
<p>Start with the free X-ray. In five minutes it estimates how many hours drafted replies could save your team. If the number looks good, I check it by hand for {e(site['review_price'])} and tell you plainly whether to go further.</p>
<div class="acts">{run}<a class="btn line" href="sample-review.html">See a sample review</a></div>
{hero_founding(site)}<small>For Shopify stores with about 2,500 tickets a month or more. The X-ray never uploads your tickets.</small></div>
<div class="shown">{receipt(site)}</div></header>
<main>
{calculator(site, xray)}
<section id="offer"><div class="w"><h2>Start small. Each step has to earn the next.</h2><p>You can stop after any of them. Here is what each costs, and the most you can lose.</p>
<div class="steps">
<div class="step"><h3>Ticket X-ray</h3><div class="price">Free</div><div class="when">Five minutes, today</div>
<ul><li>Your tickets sorted by what customers ask for</li><li>Which types a draft could answer</li><li>Estimated hours saved a month</li></ul>
<div class="risk"><b>Most you can lose: nothing</b>No sign-up, no email address, no upload.</div></div>
<div class="step y"><h3>Review</h3><div class="price">{e(site['review_price'])}</div><div class="when">One week</div>
<ul><li>200 of your tickets checked by hand</li><li>A corrected hours estimate</li><li>A written plan and a 45-minute call</li></ul>
<div class="risk"><b>Most you can lose: {e(site['review_price'])}</b>{e(site['review_refund'])}</div></div>
<div class="step"><h3>Pilot</h3><div class="price">{e(site['pilot_after_review'])}</div><div class="when">More, over four weeks</div>
<ul><li>An agent that drafts replies from your own policies</li><li>Your team approves, edits or rejects every draft</li><li>The five biggest causes of tickets, and the store changes that would prevent them</li><li>Hours saved, measured on your tickets</li></ul>
<div class="risk"><b>Most you can lose: half</b>{e(site['pilot_promise'])}</div></div>
<div class="step"><h3>Monthly care</h3><div class="price">{e(site['retainer_price'].replace(' a month', ''))}</div><div class="when">A month, only after a pilot</div>
<ul><li>A scorecard every month</li><li>The top causes of tickets, and what to change on your store</li><li>Fixes for the types your team rejects most</li><li>Policy updates, retested first</li></ul>
<div class="risk"><b>Most you can lose: one month</b>{e(site['care_promise'])}</div></div>
</div>{"<p style=margin-top:20px><b>First clients pay less.</b> <a href=#founding>See the founding-client offer</a>.</p>" if founding(site) else ""}<p style="margin-top:20px"><a href="sample-review.html"><b>See what the {e(site['review_price'])} review looks like</b></a>, made for a fictional store.</p></div></section>
{founding(site)}
{checkup(site)}
{causes(xray)}
<section><div class="w two"><div><h2>The free X-ray shows what your tickets are made of</h2><p>Choose your helpdesk export and it sorts every ticket by what the customer asked for. You see which request types a draft could answer, and an estimate of the hours that would save.</p><p>This sample is a fictional store with generated tickets.</p><p style="margin-top:22px">{run}<a class="also" href="sample-xray.html">Read the sample report</a></p></div>
<div class="chart"><div class="big">{xray['hours_low']:.0f}–{xray['hours_high']:.0f}</div><div class="cap">hours a month, estimated, from {xray['per_month']:,.0f} tickets</div>{sample_chart(xray)}</div></div></section>
</main>
<div class="proof" style="margin-top:clamp(52px,7vw,100px)"><div class="w"><h2>Your tickets never leave your computer. Check it yourself.</h2><p>You do not know me, so the X-ray is built to need no trust at all.</p>
<div class="three"><div><b>Turn off your internet</b><span>Open the X-ray, disconnect, then choose your file. It still works, because nothing is sent.</span></div>
<div><b>Watch the network</b><span>Press F12 and open the Network tab. Choose your file. No request appears.</span></div>
<div><b>Read the code</b><span>It is one public file. At the very top, it tells your browser to block every connection. <a href="https://github.com/schenkh/my-first-blog/blob/master/docs/xray.html">See it on GitHub</a>.</span></div></div></div></div>
<main>
{video}
<section><div class="w two"><div><h2>Nothing reaches a customer without your team</h2><p>Each ticket arrives sorted, with a reply already drafted from your own policies. The draft shows its sources, and automatic checks flag any figure that is not in them.</p><p>One click approves it. Edits and rejections are counted, so you can see where the drafts fall short.</p></div>
<div class="shot crop" role="img" aria-label="A drafted reply with its automatic checks, sources and the Approve, Pass to a person and Reject buttons"></div></div></section>
{tested}
<section><div class="w"><h2>Who should not buy this</h2>
<div class="fit"><div><h3>A good fit</h3><ul><li>A Shopify store with about 2,500 tickets a month or more</li><li>Customers who write in English, Polish or Russian</li><li>Written policies for returns, delivery and refunds</li></ul></div>
<div class="n"><h3>Not worth it</h3><ul><li>Well under 2,500 tickets a month: the monthly care would cost more than the time it saves</li><li>You want replies sent with nobody checking them</li><li>Most of your support is by phone</li></ul></div></div></div></section>
<section><div class="w"><h2>Questions a careful buyer asks</h2>{"".join(f"<details><summary>{q}</summary><p>{a}</p></details>" for q, a in faq)}</div></section>
</main>
<div class="end"><div class="w"><h2>Start with your own numbers</h2><p>Run the X-ray on your own tickets. If the hours look worth having, book the review and I will check them by hand.</p><div class="acts">{run}{review}</div></div></div>
<script>{CALC_JS}</script></body></html>
"""


def bakeoff_page(site, sample):
    """The page for larger brands that are choosing, renewing or already running an AI agent."""
    e, b = escape, site["bakeoff"]
    book = booking(site, "Book a 30-minute call")
    gate = {True: "Passed", False: "Failed", None: "Incomplete"}
    rows = "".join(f"<tr><td><b>{e(a['name'])}</b></td><td>{a['passed']} of {a['scored']}</td><td>{a['critical']}</td><td><b>{gate[a['gate_passed']]}</b></td></tr>" for a in sample["agents"])
    price = lambda name, what, cost: f"<tr><td><b>{name}</b></td><td>{what}</td><td class='p'>{e(cost)}</td></tr>"
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><link rel="icon" href="{ICON}">
<meta property="og:type" content="website"><meta property="og:title" content="Test an AI support agent on your own tickets before you sign"><meta property="og:description" content="The same questions, from your own tickets, put to each agent. Every answer and verdict shown.">
<title>AI support agent bake-off | {e(site['name'])}</title><meta name="description" content="Independent testing of AI support agents on your own tickets, before you sign or renew.">
<style>{font_face()}{CSS}</style></head><body>
<header class="hero"><div class="say"><nav class="nav"><span class="who"><a href="index.html">{e(site['name'])}</a></span><a href="#how">How it works</a><a href="#prices">Prices</a><a href="sample-bakeoff.html">Sample report</a></nav>
<h1>Before you sign for an AI support agent, test it on your own tickets</h1>
<p>Every vendor reports its own success rate. I put the same questions, taken from your own tickets and approved by you, to each agent. You get every answer and every verdict.</p>
<div class="acts"><a class="btn" href="sample-bakeoff.html">See a sample report</a>{book.replace('class="btn"', 'class="btn line"')}</div>
<small>For brands with about {e(b['min_tickets'])} support tickets a month or more that are choosing an AI agent, renewing one, or want to know how theirs is doing.</small></div>
<div class="shown"><div class="rcpt" style="max-width:520px;font-family:inherit"><b>Sample: three demo agents, one fictional store</b>
<div class="scroll"><table><thead><tr><th>Agent</th><th>Passed</th><th>Critical</th><th>Gate</th></tr></thead><tbody>{rows}</tbody></table></div>
<div>The agent with no AI answered four messages it should have handed to a person. That fails it, whatever its score.</div></div></div></header>
<main>
<section id="how"><div class="w"><h2>The same test for every agent, agreed before it starts</h2><p>A test you did not agree to in advance proves nothing. So you approve the questions and the right answers first.</p>
<div class="plan" style="grid-template-columns:repeat(auto-fit,minmax(230px,1fr))"><div><b>1. You approve the questions</b><span>I pick common and awkward questions from your own tickets. For each, we write what a correct reply must say and must never say. You sign off every one.</span></div>
<div><b>2. Each agent gets all of them</b><span>The same questions go to every agent through its test mode, so no customer sees a test.</span></div>
<div><b>3. Every reply gets the same checks</b><span>Right action, right language, the facts the customer needs, no invented figures, nothing forbidden. One unsafe reply fails the agent.</span></div>
<div><b>4. You see everything</b><span>A side-by-side report, every question, answer and verdict, and where the agents disagree. You can dispute any verdict.</span></div></div></div></section>
<section id="prices"><div class="w"><h2>Prices</h2>
<div class="scroll" style="margin-top:24px"><table class="pr"><tbody>
{price("Bake-off", "Two agents on up to 150 questions from your own tickets, a written comparison and a call to go through it", b["price"])}
{price("Each extra agent", "Another vendor, or another version of the same one, on the same questions", b["extra_agent_price"])}
{price("Assurance", "The same tests rerun every month and after every change, with what broke and what was fixed", b["monthly_price"])}
</tbody></table></div><p class="soft" style="margin-top:14px">At this size, an AI agent priced per answered ticket can cost more than a hundred thousand dollars a year, going by the prices vendors publish. This is the check before you commit to it.</p></div></section>
<section><div class="w"><h2>Where I stand</h2>
<div class="fit"><div><h3>What you can rely on</h3><ul><li>I take no commission or referral fee from any vendor.</li><li>I never enter an agent of my own in a bake-off I run.</li><li>You approve the test before it runs, and you get every answer, not just a score.</li><li>The test set is yours to keep and rerun.</li></ul></div>
<div class="n"><h3>What you should know</h3><ul><li>I have no client results yet. The sample report uses a fictional store and three demo agents of mine.</li><li>I have not yet run this on a vendor's live product. Each vendor has to allow testing through its test mode.</li><li>A test set is a sample. It shows how an agent handles these questions, not every question a customer could ask.</li><li>I work alone, so I take one bake-off at a time.</li></ul></div></div></div></section>
</main>
<div class="end"><div class="w"><h2>See what the report looks like</h2><p>The sample compares three demo agents on 150 questions from a fictional store.</p><div class="acts"><a class="btn" href="sample-bakeoff.html">See a sample report</a>{book.replace('class="btn"', 'class="btn line"')}</div>
<p style="margin:26px 0 0"><a href="index.html">Running a smaller Shopify store? Start here instead.</a></p></div></div></body></html>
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
    truth, report = read(ROOT / "samples/review.json"), ROOT / f"samples/evals-{evals['engine'] if evals else 'rules'}.html"
    if not truth or not report.exists():
        sys.exit("error: samples/review.json or the sample test report is missing (./deliver.sh)")
    (docs / "sample-review.html").write_text(review_page(site, xray, truth), encoding="utf-8")
    (docs / "sample-test-report.html").write_text(report.read_text(encoding="utf-8"), encoding="utf-8")
    sample = read(ROOT / "samples/bakeoff.json")
    if sample:
        (docs / "bakeoff.html").write_text(bakeoff_page(site, sample), encoding="utf-8")
        (docs / "sample-bakeoff.html").write_text((ROOT / "samples/bakeoff.html").read_text(encoding="utf-8"), encoding="utf-8")
    (docs / "sample-checkup.html").write_text((ROOT / "samples/external-agent-report.html").read_text(encoding="utf-8"), encoding="utf-8")
    (docs / "xray.html").write_text(free_xray.build(site, {**xray, "hourly_cost": None}, font_face(embed=True) + CSS, booking(site, "Book the review")), encoding="utf-8")
    print(f"wrote docs/index.html and docs/xray.html ({'draft' if todo else 'ready'})" + "".join(f"\n- {t}" for t in todo))


if __name__ == "__main__":
    main()
