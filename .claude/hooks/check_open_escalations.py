"""SessionStart/SessionEnd hook: list escalations still open (outcome: null).

Closing a rejected escalation is the human's job, and a rushed session can
skip it. This backstop prints the open ones at both ends of every session.
FAIL OPEN: any error prints nothing and exits 0.

Usage: python check_open_escalations.py ["<context label>"]
"""

import json
import os
import sys
from pathlib import Path

ESCALATIONS = Path(os.environ.get("CHARTER_GATE_ESCALATIONS")
                   or Path(__file__).resolve().parents[1] / "logs" / "escalations.jsonl")


def main():
    context = sys.argv[1] if len(sys.argv) > 1 else "new work"
    if not ESCALATIONS.exists():
        return
    open_records = []
    try:
        with ESCALATIONS.open(encoding="utf-8-sig") as f:
            for line in f:
                if line.strip():
                    rec = json.loads(line)
                    if rec.get("outcome") is None:
                        open_records.append(rec)
    except Exception:
        return
    if not open_records:
        return
    print(f"CHARTER: {len(open_records)} open escalation(s). A human closes them with "
          f"python .claude/hooks/close_escalation.py <id> rejected|approved \"why\":")
    for rec in open_records:
        print(f"  - {rec.get('escalation_id')} [{rec.get('rule')}] opened {rec.get('ts_opened')}: "
              f"{rec.get('excerpt', '')[:80]}")


if __name__ == "__main__":
    main()
