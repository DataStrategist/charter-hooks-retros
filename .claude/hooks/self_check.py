"""SessionStart hook: prove the gate can enforce before any work starts.

The gate fails open, so a missing PyYAML, a broken charter or the wrong
Python on PATH would otherwise switch enforcement off without anyone
noticing. This loads the charter with the same interpreter the hooks use
and runs one call that must be denied. On failure it shows a warning to
the human (systemMessage) and to the model (stdout context).

Run it by hand too: python .claude/hooks/self_check.py
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def problems():
    try:
        import yaml  # noqa: F401
    except ImportError:
        return [f"PyYAML is not installed for {sys.executable}. Run: {sys.executable} -m pip install pyyaml"]
    try:
        import charter_gate
        rules = charter_gate.load_rules()
    except Exception as e:
        return [f"Charter failed to load: {type(e).__name__}: {e}"]
    if not rules:
        return ["Charter loaded but has no rules."]
    probe = "gh repo " + "delete example/example --yes"
    hit = charter_gate.evaluate("Bash", {"command": probe})
    if not hit or hit[0] != "deny":
        return ["Probe call was not denied: the charter is not enforcing its deny rules."]
    return []


def main():
    found = problems()
    if not found:
        return
    msg = "CHARTER GATE IS NOT ENFORCING. " + " ".join(found)
    if sys.stdin.isatty():
        print(msg)
    else:
        print(json.dumps({"systemMessage": msg,
                          "hookSpecificOutput": {"hookEventName": "SessionStart",
                                                 "additionalContext": msg}}))
    sys.exit(0)


if __name__ == "__main__":
    main()
