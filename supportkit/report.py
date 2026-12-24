"""Shared HTML shell for the reports: one self-contained file, prints cleanly."""
from html import escape

CSS = """
:root{--ink:#17211d;--soft:#56635d;--line:#dbe1dd;--paper:#fff;--wash:#f3f6f4;--bar:#2a78d6;--low:#b3261e;--ok:#1c6b40}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font:16px/1.5 "Segoe UI","Helvetica Neue",Arial,"Noto Sans",sans-serif}
main{max-width:940px;margin:0 auto;padding:44px 24px 64px}
h1{font-size:34px;line-height:1.15;margin:0 0 8px;letter-spacing:-.015em;text-wrap:balance}
h2{font-size:21px;margin:42px 0 10px}p{max-width:68ch;margin:0 0 12px}.soft,small{color:var(--soft)}
.note{background:var(--wash);border-radius:6px;padding:12px 16px;margin:18px 0}
.figs{display:flex;flex-wrap:wrap;gap:16px 44px;margin:26px 0;padding:0}.figs div{min-width:130px}
.figs b{display:block;font-size:30px;line-height:1.15;font-weight:600}.figs span{color:var(--soft);font-size:14px}
.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:14.5px}
th{text-align:left;font-weight:600;color:var(--soft);font-size:13px}th,td{padding:8px 22px 8px 0;border-bottom:1px solid var(--line);vertical-align:top}
.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.scroll{margin-bottom:16px}th{white-space:nowrap}.track{display:block;width:150px;height:12px}.fill{display:block;height:12px;background:var(--bar);border-radius:0 4px 4px 0;min-width:2px}
.bad{color:var(--low);font-weight:600}.ok{color:var(--ok);font-weight:600}
pre{white-space:pre-wrap;font:14px/1.5 inherit;font-family:inherit;margin:6px 0}
details{border-bottom:1px solid var(--line);padding:8px 0}summary{cursor:pointer}
@media print{main{padding:0;max-width:none}.scroll{overflow:visible}table{font-size:11px}th{font-size:10.5px;white-space:normal}th,td{padding-right:12px}.track{width:80px}h2{break-after:avoid}tr,.note{break-inside:avoid}body{font-size:13px}}@page{margin:16mm 14mm}
"""


def page(title, body, lang="en"):
    return (f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>{escape(title)}</title><style>{CSS}</style></head><body><main>{body}</main></body></html>\n")


def figures(items):
    return '<div class="figs">' + "".join(
        f"<div><b>{escape(str(v))}</b><span>{escape(k)}</span></div>" for v, k in items) + "</div>"


def bar(value, top, label):
    width = 100 * value / top if top else 0
    return f'<span class="track" title="{escape(label)}"><span class="fill" style="width:{width:.1f}%"></span></span>'


def table(head, rows):
    """head: list of (label, is_number). Cells are HTML; escape user text before passing it in."""
    th = "".join(f'<th class="{"n" if num else ""}">{escape(label)}</th>' for label, num in head)
    trs = "".join("<tr>" + "".join(
        f'<td class="{"n" if num else ""}">{cell}</td>' for cell, (_, num) in zip(row, head)) + "</tr>" for row in rows)
    return f'<div class="scroll"><table><thead><tr>{th}</tr></thead><tbody>{trs}</tbody></table></div>'
