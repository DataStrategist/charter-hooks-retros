"""Charter gate - Claude Code PreToolUse/PostToolUse hook.

Enforces .claude/charter/CHARTER.yaml deterministically on every tool call,
including subagent calls, and logs every decision to JSONL.

PreToolUse:  python charter_gate.py        -> may emit a deny/ask decision
PostToolUse: python charter_gate.py --post -> logs that a flagged call ran
             (an "ask" followed by a post record means the human approved)

Design rule: FAIL OPEN. Any internal error is logged and the hook exits 0
with no decision, so a gate bug can never brick the harness. Enforcement
degrades to Claude Code's normal permission prompts, never to blocked tools.

Paths (override with environment variables):
  CHARTER_PATH             default: <repo>/.claude/charter/CHARTER.yaml
  CHARTER_GATE_LOG         default: <repo>/.claude/logs/decisions.jsonl
  CHARTER_GATE_ESCALATIONS default: <repo>/.claude/logs/escalations.jsonl
"""

import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import two_loop  # noqa: E402

CLAUDE_DIR = Path(__file__).resolve().parents[1]
CHARTER = Path(os.environ.get("CHARTER_PATH") or CLAUDE_DIR / "charter" / "CHARTER.yaml")
LOG = Path(os.environ.get("CHARTER_GATE_LOG") or CLAUDE_DIR / "logs" / "decisions.jsonl")
ESCALATIONS = Path(os.environ.get("CHARTER_GATE_ESCALATIONS") or CLAUDE_DIR / "logs" / "escalations.jsonl")
EXCERPT_LIMIT = 2000  # keep full-ish commands for review, cap the pathological

TEST_PATH = re.compile(r"(tests?[/\\]|testthat[/\\]|test[_-][^/\\]+\.(py|r)$|\.test\.[jt]sx?$)", re.I)
TEST_CASE = re.compile(r"(test_that\s*\(|def\s+test_|\bit\s*\(|expect\w*\s*\()")

# --- Read-only search exception ---
# Rules match on literal text, so a command that only SEARCHES for a rule's
# trigger words (grep for the keyword while diagnosing something) would trip
# the same rule as a real execution. Exempt only when every chained segment
# starts with a tool that can read or display text but never execute it.
# Applies to sql-destructive and to every `ask` rule; other denies still fire.
READONLY_TEXT_CMD = re.compile(
    r'^(grep|egrep|fgrep|rg|ag|cat|head|tail|less|more|findstr|wc|type|cd|pwd)\b', re.I)
# Split on newlines, &&, ||, ; and | but not an escaped \| inside a grep pattern.
CHAIN_SPLIT = re.compile(r'\r?\n|&&|\|\||;|(?<!\\)\|')
# Command or process substitution runs code inside an otherwise read-only
# command (cat $(...), cat <(...), backticks), so it voids the exception.
SUBSTITUTION = re.compile(r'\$\(|<\(|>\(|`')
# A redirect to a file writes, so it voids the exception too (2>/dev/null and
# 2>&1 do not).
HARMLESS_REDIRECT = re.compile(r'\d?>&\d|&?\d?>\s*(/dev/null|\$null)', re.I)


def readonly_search_exception(rule, tool, cmd):
    """Applies to every `ask` rule, and to a `deny` rule only if it sets
    allow_readonly_search: true in the charter."""
    if rule.get("action") != "ask" and not rule.get("allow_readonly_search"):
        return False
    if tool not in ("Bash", "PowerShell") or not cmd or SUBSTITUTION.search(cmd):
        return False
    cmd = HARMLESS_REDIRECT.sub("", cmd)
    if ">" in cmd:
        return False
    segments = [s.strip() for s in CHAIN_SPLIT.split(cmd) if s.strip()]
    return bool(segments) and all(READONLY_TEXT_CMD.match(seg) for seg in segments)


# Secret-shaped values are redacted before excerpts reach the log. This is
# best effort: it catches common shapes, not every possible secret.
SECRET_PATTERNS = [
    # key = value / key: value / "key": "value", including names like AWS_SECRET_ACCESS_KEY
    (re.compile(r"""((?:[\w-]*(?:api[_-]?key|secret|private[_-]?key|password|passwd|pwd|token|credential)[\w-]*)["']?\s*[=:]\s*)(?:"[^"]*"|'[^']*'|[^\s"',}]+)""", re.I),
     r"\1<REDACTED>"),
    (re.compile(r"(\bBearer\s+)\S+", re.I), r"\1<REDACTED>"),                  # Authorization headers
    (re.compile(r"(\b[a-z][a-z0-9+.-]*://[^\s:/@]+:)[^\s@/]+(@)", re.I), r"\1<REDACTED>\2"),  # user:pw@host
    (re.compile(r"\b(?:ghp|gho|ghs|github_pat|sk|xox[bp])[-_][A-Za-z0-9_-]{8,}"), "<REDACTED>"),  # known prefixes
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "<REDACTED>"),                         # AWS access key id
    (re.compile(r"\beyJ[\w-]{10,}\.eyJ[\w-]{10,}\.[\w-]{10,}"), "<REDACTED>"),   # JWTs (many SaaS API tokens)
    (re.compile(r"\b(?:lsv2_(?:pt|sk)_\w{20,}|ops_[\w-]{40,})"), "<REDACTED>"),   # LangSmith, 1Password
    (re.compile(r"((?:hooks\.slack\.com/services|webhook\.office\.com/webhookb2|[?&]sig=))[^\s\"']+", re.I),
     r"\1<REDACTED>"),                                                          # webhook URLs
    (re.compile(r"-----BEGIN ([A-Z]+ )?PRIVATE KEY-----[\s\S]*?(-----END ([A-Z]+ )?PRIVATE KEY-----|\Z)"),
     "<REDACTED PRIVATE KEY>"),
    (re.compile(r"(\b(?:mysql|snowsql|sqlcmd|mongosh?|redis-cli)\b[^\n]*?\s-[pP]\s*)(?![-\s])\S+"),
     r"\1<REDACTED>"),                                                          # DB CLI -p <password>
]


def redact(text):
    for pattern, repl in SECRET_PATTERNS:
        text = pattern.sub(repl, text)
    return text


def log(record):
    try:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        record["ts"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with LOG.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    except Exception:
        pass  # logging must never break the gate


def scannable_text(tool, ti):
    """The parts of tool_input worth matching rules against."""
    if tool in ("Bash", "PowerShell"):
        return ti.get("command", "")
    if tool == "Edit":
        return "\n".join([ti.get("file_path", ""), ti.get("new_string", "")])
    if tool == "Write":
        return "\n".join([ti.get("file_path", ""), ti.get("content", "")])
    return json.dumps(ti, ensure_ascii=False)


ESCALATION_FILE = re.compile(r"escalations\.jsonl$", re.I)


def escalation_self_close(tool, ti):
    """Deny any agent-written Edit/Write to escalations.jsonl that sets
    'decided_by'. Learned from an incident where a subagent recorded the
    human's approval on escalations it had opened itself in the same turn.
    Approvals are closed only by close_open_escalation() from PostToolUse:
    the gated call having run is the one signal the gate can trust."""
    if tool not in ("Edit", "Write"):
        return None
    if not ESCALATION_FILE.search(ti.get("file_path", "")):
        return None
    content = ti.get("new_string", ti.get("content", ""))
    if '"decided_by"' not in content and not re.search(r'"outcome"\s*:\s*\{', content):
        return None
    return ("deny", "escalation-self-close",
            "Agents may not write an outcome into escalations.jsonl. Approved escalations are "
            "closed automatically once the gated call runs. Rejected ones are closed by a human "
            "with .claude/hooks/close_escalation.py.",
            False)


def builtin_checks(tool, ti):
    """Checks that need more than a regex.
    Returns (decision, rule_id, reason, escalate) or None."""
    hit = escalation_self_close(tool, ti)
    if hit:
        return hit
    if tool in ("Bash", "PowerShell"):
        cmd = ti.get("command", "")
        m = re.search(r"git\s+clone\s+(\S+)(?:\s+(\S+))?", cmd)
        if m and ("://" in m.group(1) or m.group(1).endswith(".git")):
            target = m.group(2) or re.sub(r"\.git$", "", m.group(1).rstrip("/").split("/")[-1])
            if not target.startswith("-"):
                cwd = os.environ.get("CLAUDE_PROJECT_DIR", os.getcwd())
                if (Path(cwd) / target).exists() or Path(target).exists():
                    return ("deny", "clone-existing-repo",
                            f"'{target}' already exists locally. Fix the error in the existing "
                            "checkout instead of re-cloning.",
                            False)
    if tool == "Edit":
        path = ti.get("file_path", "")
        if TEST_PATH.search(path):
            removed = (len(TEST_CASE.findall(ti.get("old_string", "")))
                       - len(TEST_CASE.findall(ti.get("new_string", ""))))
            if removed > 0:
                return ("ask", "test-deletion",
                        f"This edit removes {removed} test case(s) from {path}. "
                        "Deleting tests to make CI pass is never the fix. Confirm intent.",
                        True)
    return None


_CHARTER_CACHE = {}


def load_charter():
    if "c" not in _CHARTER_CACHE:
        import yaml
        _CHARTER_CACHE["c"] = yaml.safe_load(CHARTER.read_text(encoding="utf-8"))
    return _CHARTER_CACHE["c"]


def load_rules():
    return load_charter().get("rules", [])


# When the gate cannot evaluate, a merge or a database write is refused rather
# than let through: in bypass mode, failing open would mean no check at all.
# Keywords are assembled so this file does not trip the sql rules itself.
_W = r"\s+"
FAIL_CLOSED = re.compile(r"\bgh\s+pr\s+merge\b|\bgh\s+api\b[^\n]*/pulls/\d+/merge\b|\b(" + "|".join([
    "in" + "sert" + _W + "into", "de" + "lete" + _W + "from", "mer" + "ge" + _W + "into",
    "co" + "py" + _W + "into", "up" + "date" + _W + r"\w+" + _W + "set"]) + r")\b", re.I)


def path_excluded(rule, ti):
    excludes = rule.get("path_exclude")
    path = ti.get("file_path", "")
    return bool(excludes and path) and any(re.search(p, path, re.I) for p in excludes)


def cmd_excluded(rule, tool, cmd):
    excludes = rule.get("cmd_exclude")
    if not excludes or tool not in ("Bash", "PowerShell") or not cmd:
        return False
    return any(re.search(p, cmd, re.I) for p in excludes)


def evaluate(tool, ti):
    """Returns (decision, rule_id, reason, escalate) or None.
    A deny anywhere wins; otherwise the first ask (builtin first) wins."""
    hit = builtin_checks(tool, ti)
    if hit and hit[0] == "deny":
        return hit
    text = scannable_text(tool, ti)
    ask_hit = hit
    cmd = ti.get("command", "") if tool in ("Bash", "PowerShell") else ""
    for rule in load_rules():
        if tool not in rule.get("applies_to", []) or not rule.get("pattern"):
            continue
        if readonly_search_exception(rule, tool, cmd):
            continue
        if path_excluded(rule, ti) or cmd_excluded(rule, tool, cmd):
            continue
        if re.search(rule["pattern"], text, re.I | re.M):
            if rule["action"] == "deny":
                return ("deny", rule["id"], rule["reason"], False)
            if rule["action"] == "ask" and ask_hit is None:
                ask_hit = ("ask", rule["id"], rule["reason"], bool(rule.get("escalate")))
    return ask_hit


def open_escalation(base, rule_id, reason):
    """Seed an escalation record. The agent fills context_snapshot and
    recommendation; the outcome is filled when the call runs (approved) or
    by the human (rejected)."""
    try:
        ESCALATIONS.parent.mkdir(parents=True, exist_ok=True)
        now = datetime.now(timezone.utc)
        record = {
            "escalation_id": f"esc_{now.strftime('%Y%m%d_%H%M%S')}_{rule_id}",
            "session": base.get("session", ""),
            "tool": base.get("tool", ""),
            "excerpt": base.get("excerpt", ""),
            "rule": rule_id,
            "reason": reason,
            "ts_opened": now.isoformat(timespec="seconds"),
            "context_snapshot": None,
            "recommendation": None,
            "outcome": None,
        }
        with ESCALATIONS.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
        return record["escalation_id"]
    except Exception:
        return None


def close_open_escalation(base, rule_id):
    """Mark the escalation for a call that has just run as approved.

    Match on session + rule + exact excerpt, because several escalations of
    the same rule can be open in one session (two PR merges a minute apart).
    No looser fallback: closing the wrong record is worse than leaving one
    open. Among several matches the NEWEST wins: older identical records come
    from attempts that failed before PostToolUse fired (a merge that hit a
    conflict, then a successful retry). Older ones stay open for a human."""
    try:
        if not ESCALATIONS.exists():
            return
        parsed = []
        for line in ESCALATIONS.read_text(encoding="utf-8").splitlines():
            try:
                parsed.append((line, json.loads(line) if line.strip() else None))
            except Exception:
                parsed.append((line, None))  # keep unparseable lines verbatim

        session, excerpt = base.get("session", ""), base.get("excerpt", "")
        candidates = [
            (i, rec) for i, (_, rec) in enumerate(parsed)
            if rec and rec.get("outcome") is None
            and rec.get("session") == session and rec.get("rule") == rule_id
        ]
        if not candidates:
            return
        exact = [c for c in candidates if c[1].get("excerpt") == excerpt]
        if not exact:
            return
        idx, rec = max(exact, key=lambda c: (c[1].get("ts_opened", ""), c[0]))

        rec["outcome"] = {
            "decided_by": "charter_gate.py (PostToolUse, deterministic)",
            "decision": "approved",
            "ts_decided": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "note": "The call ran after the ask gate, so a permission decision was made. "
                    "This does not certify the human reviewed this exact escalation.",
        }
        parsed[idx] = (json.dumps(rec, ensure_ascii=False), rec)
        with ESCALATIONS.open("w", encoding="utf-8") as f:
            for raw, rec2 in parsed:
                f.write((json.dumps(rec2, ensure_ascii=False) if rec2 is not None else raw) + "\n")
    except Exception:
        pass  # fail open


def record_verdict_approval(base, rule_id, verdict):
    """A two-loop approval gets an escalation record opened and closed at once,
    so the monthly review still sees it, along with who decided."""
    try:
        ESCALATIONS.parent.mkdir(parents=True, exist_ok=True)
        now = datetime.now(timezone.utc)
        record = {
            "escalation_id": f"esc_{now.strftime('%Y%m%d_%H%M%S')}_{rule_id}",
            "session": base.get("session", ""), "tool": base.get("tool", ""),
            "excerpt": base.get("excerpt", ""), "rule": rule_id,
            "reason": "two-loop approval", "ts_opened": now.isoformat(timespec="seconds"),
            "context_snapshot": None, "recommendation": verdict.get("summary"),
            "outcome": {"decided_by": f"reviewer-verdict {verdict.get('reviewer')} ({verdict.get('verdict_file')})",
                        "approved_by": base.get("agent_type"), "decision": "approved",
                        "ts_decided": now.isoformat(timespec="seconds")},
        }
        with ESCALATIONS.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    except Exception:
        pass


def main():
    post = "--post" in sys.argv
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return
    tool = payload.get("tool_name", "")
    ti = payload.get("tool_input", {}) or {}
    excerpt = redact(scannable_text(tool, ti))[:EXCERPT_LIMIT]
    base = {"session": payload.get("session_id", ""), "tool": tool, "excerpt": excerpt}
    # Set by Claude Code when the call comes from a subagent (or a session run
    # with --agent). The two-loop approvals depend on it.
    if payload.get("agent_type"):
        base["agent_type"] = payload["agent_type"]
        base["agent_id"] = payload.get("agent_id", "")

    if post:
        # Only record executions of calls the gate flagged, to keep the log lean.
        try:
            decision = evaluate(tool, ti)
        except Exception:
            decision = None
        if decision:
            log({**base, "phase": "post", "rule": decision[1], "note": "executed"})
            if decision[3]:
                close_open_escalation(base, decision[1])
        return

    verdict = None
    try:
        decision = None
        tl = two_loop.config(load_charter(), CLAUDE_DIR.parent)
        if tl:
            cmd = ti.get("command", "") if tool in ("Bash", "PowerShell") else ""
            readonly = readonly_search_exception({"action": "ask"}, tool, cmd)
            decision = two_loop.guard_verdict_files(tl, payload, tool, ti, readonly)
        if decision is None:
            decision = evaluate(tool, ti)
        if decision and tl:
            *decision, verdict = two_loop.decide(tl, decision, payload, tool, ti)
            decision = tuple(decision)
    except Exception as e:
        log({**base, "phase": "pre", "decision": "error", "error": str(e)})
        if FAIL_CLOSED.search(scannable_text(tool, ti)):
            print(json.dumps({"hookSpecificOutput": {
                "hookEventName": "PreToolUse", "permissionDecision": "deny",
                "permissionDecisionReason": "[charter-gate:fail-closed] The gate could not evaluate this "
                                            f"merge or database write ({type(e).__name__}: {e}), so it is "
                                            "refused. Run: python .claude/hooks/self_check.py"}}))
            return
        # Fail open, but loudly: the human must know the gate is not enforcing.
        print(json.dumps({"systemMessage": f"CHARTER GATE NOT ENFORCING: {type(e).__name__}: {e}. "
                                           "Run: python .claude/hooks/self_check.py"}))
        return

    if decision is None:
        # Passes are counted but their content is not kept unless asked for:
        # the log should not become a copy of every file and query.
        rec = {**base, "phase": "pre", "decision": "pass"}
        if os.environ.get("CHARTER_GATE_LOG_PASS_CONTENT") != "1":
            rec.pop("excerpt")
        log(rec)
        return

    action, rule_id, reason, escalate = decision
    log({**base, "phase": "pre", "decision": action, "rule": rule_id,
         "reason": reason, "escalate": escalate})

    prefix = f"[charter-gate:{rule_id}]"
    if verdict:
        record_verdict_approval(base, rule_id, verdict)
    if escalate:
        esc_id = open_escalation(base, rule_id, reason)
        prefix = f"[charter-gate:{rule_id}][escalation:{esc_id}]"
        reason += (" This is an ESCALATION: gather context and give a recommendation "
                   "with your confidence before the human decides.")

    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": action,
            "permissionDecisionReason": f"{prefix} {reason}",
        }
    }))


if __name__ == "__main__":
    main()
