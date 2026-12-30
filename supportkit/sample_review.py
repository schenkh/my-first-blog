"""Numbers for the sample review on the site: what a hand check of the fictional store's tickets would find.

    python -m supportkit.sample_review

The generator knows each ticket's true type, so the sample shows the X-ray's estimate next to the truth.
"""
import json
from datetime import datetime

from . import ROOT
from .synth import generate
from .xray import analyse, load


def main():
    tickets, skipped = load(ROOT / "data/synthetic/tickets.csv")
    truth = {str(t["id"]): t["type"] for t in generate(datetime(2026, 9, 1), 91, 2600)}
    result = analyse(tickets, skipped, types=truth)
    keep = ("per_month", "automate_share", "hours_low", "hours_high", "rows", "assumptions")
    (ROOT / "samples/review.json").write_text(json.dumps({k: result[k] for k in keep}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"sample review: {result['hours_low']:.0f}-{result['hours_high']:.0f} hours a month after the hand check")


if __name__ == "__main__":
    main()
