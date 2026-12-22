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


def git_hook_problems():
    """Pushes to main are stopped by .claude/githooks/pre-push, which only runs
    once git's core.hooksPath points at that folder (for this repo or globally)."""
    import subprocess
    root = Path(__file__).resolve().parents[2]
    want = (root / ".claude" / "githooks").resolve()
    if not (want / "pre-push").is_file():
        return ["the pre-push hook file is missing from .claude/githooks/."]
    try:
        r = subprocess.run(["git", "-C", str(root), "config", "--get", "core.hooksPath"],
                           capture_output=True, text=True, timeout=10)
    except Exception:
        return []  # no git here: nothing to protect
    got = r.stdout.strip()
    if got and (root / got if not Path(got).is_absolute() else Path(got)).resolve() == want:
        return []
    return [f"pushes to main are not blocked: git's core.hooksPath is '{got or 'unset'}'. "
            "Run: git config core.hooksPath .claude/githooks"]


def main():
    found = problems()
    hook = git_hook_problems()
    if not found and not hook:
        return
    parts = []
    if found:
        parts.append("CHARTER GATE IS NOT ENFORCING. " + " ".join(found))
    if hook:
        parts.append("GIT HOOK NOT INSTALLED: " + " ".join(hook))
    msg = " ".join(parts)
    if sys.stdin.isatty():
        print(msg)
    else:
        print(json.dumps({"systemMessage": msg,
                          "hookSpecificOutput": {"hookEventName": "SessionStart",
                                                 "additionalContext": msg}}))
    sys.exit(0)


if __name__ == "__main__":
    main()
