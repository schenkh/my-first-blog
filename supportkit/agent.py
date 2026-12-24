"""The agent: order lookup, engine, fixed policy, then checks on the draft. Nothing is ever sent from here."""
import json
import re

from .taxonomy import TYPES, detect_language


def ticket_text(ticket):
    """Subject, earlier messages and the newest message."""
    return "\n".join([ticket["subject"], *(m["body"] for m in ticket.get("history", [])), ticket["body"]])


def lookup_order(ticket, store):
    """Order details go to the engine only when the sender's address matches the order."""
    match = store.order_id.search(ticket_text(ticket))
    if not match:
        return {"result": "no order number in the ticket"}
    oid = match.group().upper()
    order = store.orders.get(oid)
    # Same answer for unknown and mismatched orders, so a draft cannot reveal that an order exists.
    if not order or order["email"].lower() != ticket["from"].strip().lower():
        return {"result": "no order with this number for the sender's email"}
    return {"result": "found", "order": oid, **{k: v for k, v in order.items() if k != "email"}}


def numbers(text):
    """Numbers as comparable strings: '9,90' and '9.90' match, and so do '09' and '9'."""
    text = re.sub(r"(?m)^\s*\d+[.)]\s", " ", text)
    text = re.sub(r"\b(\d{1,2})[./](\d{1,2})[./](\d{4})\b", r"\1 \2 \3", text)
    return {f"{float(n.replace(',', '.')):g}" for n in re.findall(r"\d+(?:[.,]\d+)?", text)}


MONEY = re.compile(r"(?:[€$£]\s?\d+(?:[.,]\d+)?|\d+(?:[.,]\d+)?\s?(?:%|€|\$|£|zł|PLN|EUR|USD|евро|злот))", re.I)

CLAIMED = "amount only the customer mentioned"


def check_draft(result, ticket, order, kb):
    """Problems the reviewer must see. Catches invented figures, not every invented claim."""
    flags, reply = [], result["reply"]
    unknown = [c for c in result["citations"] if c not in kb]
    if unknown:
        flags.append(f"cites unknown article: {', '.join(unknown)}")
    trusted = numbers(" ".join(kb[c] for c in result["citations"] if c in kb) + " " + json.dumps(order, ensure_ascii=False))
    said = numbers(ticket_text(ticket))
    bad = numbers(reply) - trusted - said
    if bad:
        flags.append(f"figure not in the cited sources: {', '.join(sorted(bad))}")
    # Repeating a customer's amount can be fine ("your 35 euro basket") or a trick ("you approved 500"). A person decides.
    claimed = (numbers(" ".join(MONEY.findall(reply))) & said) - trusted
    if claimed:
        flags.append(f"{CLAIMED}: {', '.join(sorted(claimed))}")
    if result["action"] == "draft" and not result["citations"] and order["result"] != "found":
        flags.append("no source cited")
    if not reply.strip():
        flags.append("empty reply")
    elif detect_language(reply) != detect_language(ticket["body"] or ticket["subject"]):
        flags.append("reply is not in the customer's language")
    return flags


def handle(ticket, engine):
    """ticket: id, from, subject, body, date and optionally history. Returns the engine result plus order, flags and policy_override."""
    order = lookup_order(ticket, engine.store)
    result = engine.draft(ticket, order)
    result["policy_override"] = False
    if TYPES[result["type"]].fit == "human" and result["type"] != "other" and result["action"] != "escalate":
        result.update(action="escalate", policy_override=True, escalation_reason=f"Policy: {TYPES[result['type']].why}")
    result["order"] = order
    result["flags"] = check_draft(result, ticket, order, engine.store.kb)
    result["engine"] = engine.name
    return result
