"""Close an escalation by hand. For humans, not agents.

Approved escalations close themselves when the gated call runs. A rejected
call never runs, so its record stays open until a person closes it here.

Usage:
    python .claude/hooks/close_escalation.py                      # list open escalations
    python .claude/hooks/close_escalation.py <id> rejected "why"  # close one
    python .claude/hooks/close_escalation.py <id> approved "why"
"""

import getpass
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ESCALATIONS = Path(os.environ.get("CHARTER_GATE_ESCALATIONS")
                   or Path(__file__).resolve().parents[1] / "logs" / "escalations.jsonl")


def load():
    if not ESCALATIONS.exists():
        return []
    return [json.loads(l) if l.strip() else None
            for l in ESCALATIONS.read_text(encoding="utf-8").splitlines()]


def main():
    records = load()
    if len(sys.argv) < 3:
        open_recs = [r for r in records if r and r.get("outcome") is None]
        print(f"{len(open_recs)} open escalation(s)")
        for r in open_recs:
            print(f"  {r.get('escalation_id')}  [{r.get('rule')}]  {r.get('excerpt', '')[:80]}")
        return
    esc_id, decision = sys.argv[1], sys.argv[2]
    note = sys.argv[3] if len(sys.argv) > 3 else ""
    if decision not in ("approved", "rejected"):
        sys.exit("decision must be 'approved' or 'rejected'")
    for r in records:
        if r and r.get("escalation_id") == esc_id:
            if r.get("outcome") is not None:
                sys.exit(f"{esc_id} is already closed")
            r["outcome"] = {"decided_by": getpass.getuser(), "decision": decision,
                            "ts_decided": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                            "note": note}
            break
    else:
        sys.exit(f"No escalation {esc_id}")
    ESCALATIONS.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records if r),
                           encoding="utf-8")
    print(f"Closed {esc_id} as {decision}")


if __name__ == "__main__":
    main()
