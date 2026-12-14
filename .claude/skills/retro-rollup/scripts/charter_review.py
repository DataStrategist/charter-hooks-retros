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
    ap.add_argument("--log", nargs="+", default=[str(DEFAULT_LOG)],
                    help="one or more decisions.jsonl files (e.g. one per team member)")
    ap.add_argument("--samples", type=int, default=3)
    args = ap.parse_args()

    paths = [Path(p) for p in args.log if Path(p).exists()]
    if not paths:
        print(f"No decision log found at {', '.join(args.log)}")
        return

    total = Counter()
    flagged = defaultdict(Counter)        # rule -> {ask, deny}
    executed = Counter()                  # rule -> post records
    samples = defaultdict(list)
    def lines():
        for path in paths:
            with path.open(encoding="utf-8-sig") as f:
                yield from f

    for line in lines():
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
    print(f"Charter review {args.month or '(all time)'}: {n} gated tool calls from {len(paths)} log(s)")
    for d, c in total.most_common():
        print(f"   {d or 'none':6} {c:7d}  ({c / n:.1%})")

    print("\n== Per rule (asked / denied / ran afterwards)")
    for rule, c in sorted(flagged.items(), key=lambda kv: -sum(kv[1].values())):
        asked, denied, ran = c["ask"], c["deny"], executed[rule]
        note = ""
        if asked and not denied and ran >= asked:
            note = "  <- approved every time: consider narrowing (keep if it guards an irreversible action)"
        print(f"   {rule:28} ask {asked:4d}  deny {denied:4d}  ran {ran:4d}{note}")
        for s in samples[rule]:
            print(f"      e.g. {s}")


if __name__ == "__main__":
    main()
