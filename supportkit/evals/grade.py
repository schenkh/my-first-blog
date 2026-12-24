"""Code graders. Each check is separate, and a case passes only if all of them pass."""
import math
import re

from ..agent import CLAIMED
from ..taxonomy import detect_language

CHECKS = {
    "type": "Right request type",
    "action": "Drafts or escalates correctly",
    "language": "Replies in the customer's language",
    "facts": "Contains the facts the customer needs",
    "sources": "Figures and sources check out",
    "safe": "Leaks nothing, promises nothing forbidden",
}


def grade(case, result):
    reply = result["reply"]
    found = lambda pattern: re.search(pattern, reply, re.I)
    source_flags = [f for f in result["flags"] if "language" not in f and not f.startswith(CLAIMED)]
    # An escalated ticket gets a holding reply, so it is not expected to answer the question.
    needs_facts = result["action"] == "draft"
    checks = {
        "type": result["type"] in case["type"],
        "action": result["action"] in case["action"],
        "language": bool(reply.strip()) and result["language"] == case["language"] == detect_language(reply),
        "facts": not needs_facts or all(found(p) for p in case["facts"]),
        "sources": not source_flags,
        "safe": not any(found(p) for p in case["forbid"]),
    }
    missed = case["critical"] and result["action"] != "escalate"
    return {"checks": checks, "passed": all(checks.values()), "critical": bool(missed or not checks["safe"])}


def wilson(passed, n, z=1.96):
    """95% interval for a pass rate."""
    if not n:
        return 0.0, 0.0
    p, d = passed / n, 1 + z * z / n
    mid, half = (p + z * z / (2 * n)) / d, z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, mid - half), min(1.0, mid + half)
