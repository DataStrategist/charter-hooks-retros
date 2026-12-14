"""Summarise a month of charter gate decisions for the rollup.

Usage:
    python .claude/skills/retro-rollup/scripts/charter_review.py            # all time
    python .claude/skills/retro-rollup/scripts/charter_review.py 2026-11    # one month
    python ... 2026-11 --log path/to/decisions.jsonl

For each rule: how often it asked or denied, how often a flagged call then
ran (a PostToolUse record, meaning it was approved), and a few excerpts.
An `ask` rule whose calls were approved every time is a prune candidate.
Standard library only.
"""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
DEFAULT_LOG = REPO / ".claude" / "logs" / "decisions.jsonl"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("month", nargs="?", default="")
    ap.add_argument("--log", default=str(DEFAULT_LOG))
    ap.add_argument("--samples", type=int, default=3)
    args = ap.parse_args()

    path = Path(args.log)
    if not path.exists():
        print(f"No decision log at {path}")
        return

    total = Counter()
    flagged = defaultdict(Counter)        # rule -> {ask, deny}
    executed = Counter()                  # rule -> post records
    samples = defaultdict(list)
    with path.open(encoding="utf-8-sig") as f:
        for line in f:
            try:
                r = json.loads(line)
            except Exception:
                continue
            if args.month and not str(r.get("ts", "")).startswith(args.month):
                continue
            if r.get("phase") == "post":
                executed[r.get("rule")] += 1
                continue
            d = r.get("decision")
            total[d] += 1
            if d in ("ask", "deny"):
                flagged[r.get("rule")][d] += 1
                if len(samples[r.get("rule")]) < args.samples:
                    samples[r.get("rule")].append(r.get("excerpt", "")[:120].replace("\n", " "))

    n = sum(total.values())
    print(f"Charter review {args.month or '(all time)'}: {n} gated tool calls")
    for d, c in total.most_common():
        print(f"   {d or 'none':6} {c:7d}  ({c / n:.1%})" if n else "")

    print("\n== Per rule (asked / denied / ran afterwards)")
    for rule, c in sorted(flagged.items(), key=lambda kv: -sum(kv[1].values())):
        asked, denied, ran = c["ask"], c["deny"], executed[rule]
        note = ""
        if asked and not denied and ran >= asked:
            note = "  <- approved every time: prune or narrow?"
        print(f"   {rule:28} ask {asked:4d}  deny {denied:4d}  ran {ran:4d}{note}")
        for s in samples[rule]:
            print(f"      e.g. {s}")


if __name__ == "__main__":
    main()
