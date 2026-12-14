"""Aggregate a month of session retros.

Usage:
    python .claude/skills/retro-rollup/scripts/rollup_stats.py            # last month
    python .claude/skills/retro-rollup/scripts/rollup_stats.py 2026-11    # a given month
    python ... 2026-11 --dir path/to/retros                               # another folder

Reads retros/YYYY-MM-*.md (frontmatter written by the session-retro skill).
Standard library only.
"""

import argparse
import re
from collections import Counter
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
DEFAULT_DIR = REPO / "retros"
REQUIRED = ["date", "author", "summary", "intervention_type", "failure_types", "charter_rules_fired",
            "efficiency_score", "communication_score", "tool_calls", "failed_tool_calls", "processed"]


def last_month():
    t = date.today()
    return f"{t.year - 1}-12" if t.month == 1 else f"{t.year}-{t.month - 1:02d}"


def frontmatter(text):
    m = re.match(r"^﻿?---\s*\n(.*?)\n---", text, re.S)
    return m.group(1) if m else ""


def yaml_list(fm, field):
    inline = re.search(rf"^{re.escape(field)}:\s*\[(.*?)\]", fm, re.M)
    if inline:
        return [v.strip().strip("\"'") for v in inline.group(1).split(",") if v.strip()]
    block = re.search(rf"^{re.escape(field)}:\s*\n((?:\s+-\s*.+\n?)*)", fm, re.M)
    if block:
        return [re.sub(r"^\s+-\s*", "", ln).strip().strip("\"'")
                for ln in block.group(1).splitlines() if ln.strip()]
    return []


def number(fm, field):
    m = re.search(rf"^{re.escape(field)}:\s*[\"']?([0-9.]+)", fm, re.M)
    return float(m.group(1)) if m else None


def charter_candidates(text):
    """The YAML block(s) under the '### 5. Charter candidates' heading."""
    m = re.search(r"^#+\s*5\.\s*Charter candidates\s*\n(.*?)(?=^#+\s|\Z)", text, re.M | re.S)
    if not m:
        return []
    return re.findall(r"^\s*-\s*id:\s*(\S+)", m.group(1), re.M)


def avg(xs):
    return f"{sum(xs) / len(xs):.1f} (n={len(xs)})" if xs else "n/a"


def show(title, counter):
    print(f"\n== {title}")
    if not counter:
        print("   (none)")
    for k, v in counter.most_common():
        print(f"   {v:4d}  {k}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("month", nargs="?", default=last_month())
    ap.add_argument("--dir", default=str(DEFAULT_DIR))
    args = ap.parse_args()

    files = sorted(Path(args.dir).glob(f"{args.month}-*.md"))
    print(f"Retro rollup stats for {args.month}: {len(files)} retros in {args.dir}")
    if not files:
        return

    eff, comm = [], []
    hours = tools = failed = pivots = 0.0
    failures, interventions, rules, authors = Counter(), Counter(), Counter(), Counter()
    low, high, missing, candidates = [], [], [], []

    for f in files:
        text = f.read_text(encoding="utf-8-sig", errors="replace")
        fm = frontmatter(text)
        gaps = [k for k in REQUIRED if not re.search(rf"^{k}:", fm, re.M)]
        if gaps:
            missing.append((f.name, gaps))
        e, c = number(fm, "efficiency_score"), number(fm, "communication_score")
        if e:
            eff.append(e)
            if e <= 5:
                low.append((e, f.name, (yaml_list(fm, "failure_types") or ["?"])[0]))
            if e >= 8:
                high.append((e, f.name))
        if c:
            comm.append(c)
        hours += number(fm, "duration_hours") or 0
        tools += number(fm, "tool_calls") or 0
        failed += number(fm, "failed_tool_calls") or 0
        pivots += number(fm, "major_pivots") or 0
        failures.update(x for x in yaml_list(fm, "failure_types") if x)
        interventions.update(x for x in yaml_list(fm, "intervention_type") if x)
        rules.update(x for x in yaml_list(fm, "charter_rules_fired") if x)
        a = re.search(r"^author:\s*[\"']?([^\"'\n]*)", fm, re.M)
        authors[(a.group(1).strip() if a else "") or "(no author)"] += 1
        candidates += [(f.name, cid) for cid in charter_candidates(text)]

    print("\n== Metadata audit")
    if not missing:
        print("   All required fields present.")
    for name, gaps in missing:
        print(f"   {name}: missing {', '.join(gaps)}")

    print("\n== Totals")
    print(f"   Sessions            {len(files)}")
    print(f"   Hours               {hours:.1f}")
    print(f"   Efficiency avg      {avg(eff)}")
    print(f"   Communication avg   {avg(comm)}")
    print(f"   Major pivots        {pivots:.0f}")
    waste = f" ({failed / tools:.0%} waste)" if tools else ""
    print(f"   Tool calls          {tools:.0f}, failed {failed:.0f}{waste}")

    show("Sessions by author", authors)
    show("Failure codes", failures)
    show("Intervention types", interventions)
    show("Charter rules fired", rules)

    print("\n== Low efficiency (<= 5)")
    for e, name, code in sorted(low):
        print(f"   {e:.0f}/10  {name}  ({code})")
    print("\n== High efficiency (>= 8)")
    for e, name in sorted(high, reverse=True):
        print(f"   {e:.0f}/10  {name}")

    print("\n== Charter candidates from retros")
    if not candidates:
        print("   (none)")
    for name, cid in candidates:
        print(f"   {cid}  <- {name}")


if __name__ == "__main__":
    main()
