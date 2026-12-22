"""Two-loop approval for the charter gate.

Loop 1, review: a reviewer agent (listed in CHARTER.yaml two_loop.reviewers)
checks the change on its own evidence and Writes a verdict JSON into the
verdicts folder. The gate records it, with the harness-supplied agent_type and
agent_id of whoever wrote it, in a gate-owned log.

Loop 2, approval: for a rule listed in two_loop.rules, only the supervisor
agent may run the call. The gate allows it when the log holds a recent, unused,
passing verdict from a reviewer for that exact target. Without one, the call
goes to the human as an ask, except in auto mode, where an ask can be approved by
a classifier without a person seeing it: there it is refused.

Identity comes from the harness (agent_type and agent_id on hook input), which
an agent cannot set. What an agent CAN do is brief a reviewer badly; the
reviewer's instructions require it to gather its own evidence, and the monthly
rollup reads every verdict. Known gap: a shell command that builds the log
path from pieces can still write to it, the same gap as the charter itself.
"""

import hashlib
import json
import os
import re
import shlex
from datetime import datetime, timedelta, timezone
from pathlib import Path

VERDICT_FORMAT = (
    'A verdict is one JSON object: {"target": {"kind": "pr", "repo": "owner/name", "pr": 42, '
    '"head_sha": "<full sha reviewed>"} or {"kind": "sql", "sha256": "<sha256 of the command, '
    'whitespace collapsed>"}, "pass": true|false, "checks": {"scope": "...", "consistency": "...", '
    '"history": "..."}, "summary": "..."}'
)


SHELL_WRITE = re.compile(
    r"(\d?>>?(?!&)|\b(sed\s+-i|tee|mv|cp|rm|del)\s|\b(set|add|clear)-content\b|\bout-file\b|"
    r"\b(remove|move|copy|rename|new)-item\b|writealltext|appendalltext|write_text|write_bytes|"
    r"\bopen\([^)]*['\"][wax+])", re.I)


def _norm(p):
    return str(p).replace("\\", "/").lower()


def config(charter, root):
    """root: the project folder that relative verdict paths are resolved against."""
    cfg = charter.get("two_loop") or {}
    if not cfg:
        return None
    cfg = dict(cfg)
    for key in ("verdict_dir", "verdict_log"):
        p = Path(cfg[key])
        cfg[key] = str(p if p.is_absolute() else Path(root) / p)
    cfg["verdict_log"] = os.environ.get("CHARTER_GATE_VERDICTS") or cfg["verdict_log"]
    cfg["rules"] = set(cfg.get("rules", []))
    cfg["reviewers"] = set(cfg.get("reviewers", []))
    cfg["window"] = timedelta(minutes=int(cfg.get("window_minutes", 60)))
    return cfg


def sql_fingerprint(cmd):
    return hashlib.sha256(" ".join(cmd.split()).encode("utf-8")).hexdigest()


def _is_subagent(payload, agent_types):
    return payload.get("agent_type") in agent_types and bool(payload.get("agent_id"))


# --- loop 1: recording verdicts -------------------------------------------

def guard_verdict_files(cfg, payload, tool, ti, readonly):
    """Deny writes to the verdict log by anyone, Edits of verdicts, verdicts
    from non-reviewers, and malformed verdicts. Record valid ones. Returns a
    gate decision tuple or None."""
    vdir, vlog = _norm(cfg["verdict_dir"]), _norm(cfg["verdict_log"])
    if tool in ("Bash", "PowerShell"):
        cmd = _norm(ti.get("command", ""))
        mentions = "verdicts.jsonl" in cmd or ".claude/verdicts" in cmd
        if mentions and not readonly and SHELL_WRITE.search(cmd):
            return ("deny", "two-loop-verdict-shell",
                    "Verdicts are written only with the Write tool, by a reviewer agent, and the verdict "
                    "log only by the gate. Shell commands may read them, never write them.", False)
        return None
    if tool not in ("Write", "Edit"):
        return None
    path = _norm(ti.get("file_path", ""))
    if path == vlog or path.endswith("/verdicts.jsonl"):
        return ("deny", "two-loop-verdict-log", "The verdict log is written only by the gate.", False)
    if not path.startswith(vdir.rstrip("/") + "/"):
        return None
    if tool == "Edit":
        return ("deny", "two-loop-verdict-edit", "Verdicts are write-once. Write a new one instead.", False)
    if not _is_subagent(payload, cfg["reviewers"]):
        return ("deny", "two-loop-verdict-author",
                f"Only a reviewer agent ({', '.join(sorted(cfg['reviewers']))}) running as a subagent may "
                f"write a verdict. This call came from: {payload.get('agent_type') or 'the main thread'}.", False)
    try:
        v = json.loads(ti.get("content", ""))
        t = v["target"]
        assert isinstance(v["pass"], bool) and isinstance(v.get("summary", ""), str)
        if t["kind"] == "pr":
            assert re.fullmatch(r"[\w.-]+/[\w.-]+", t["repo"]) and int(t["pr"]) > 0
            assert re.fullmatch(r"[0-9a-f]{40}", t["head_sha"])
        elif t["kind"] == "sql":
            assert re.fullmatch(r"[0-9a-f]{64}", t["sha256"])
        else:
            raise ValueError("kind")
    except Exception:
        return ("deny", "two-loop-verdict-format", "Malformed verdict. " + VERDICT_FORMAT, False)
    record = {
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "verdict_file": ti.get("file_path", ""),
        "reviewer": payload.get("agent_type"),
        "reviewer_id": payload.get("agent_id"),
        "session": payload.get("session_id", ""),
        "target": t,
        "pass": v["pass"],
        "summary": v.get("summary", "")[:500],
        "used_at": None,
    }
    log_path = Path(cfg["verdict_log"])
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return None


# --- loop 2: approving the gated call ----------------------------------------

def pr_target(cmd):
    """(repo, pr, head_sha) from a gh pr merge command, or None."""
    try:
        parts = shlex.split(cmd, posix=True)
    except ValueError:
        return None
    if "&&" in cmd or ";" in cmd or "|" in cmd or "\n" in cmd.strip():
        return None  # one merge, nothing chained
    try:
        i = next(k for k in range(len(parts) - 2) if parts[k] == "gh" and parts[k + 1:k + 3] == ["pr", "merge"])
    except StopIteration:
        return None
    args = parts[i + 3:]
    pr = repo = sha = None
    k = 0
    while k < len(args):
        a = args[k]
        if a in ("--repo", "-R") and k + 1 < len(args):
            repo, k = args[k + 1], k + 2
            continue
        if a.startswith("--repo="):
            repo = a.split("=", 1)[1]
        elif a == "--match-head-commit" and k + 1 < len(args):
            sha, k = args[k + 1], k + 2
            continue
        elif a.startswith("--match-head-commit="):
            sha = a.split("=", 1)[1]
        elif re.fullmatch(r"\d+", a) and pr is None:
            pr = int(a)
        k += 1
    if not (pr and repo and sha and re.fullmatch(r"[0-9a-f]{40}", sha)):
        return None
    return repo.lower(), pr, sha


def _matches(rule_id, cmd, target):
    if rule_id == "pr-merge":
        got = pr_target(cmd)
        return bool(got) and target.get("kind") == "pr" and got == (
            str(target.get("repo", "")).lower(), int(target.get("pr", 0)), target.get("head_sha"))
    if rule_id == "sql-write":
        if re.search(r"(\s-f\s|\.sql\b|\bsource\s*\(|\bsource\s)", cmd, re.I):
            return False  # SQL from a file can change after review: never auto-approved
        return target.get("kind") == "sql" and target.get("sha256") == sql_fingerprint(cmd)
    return False


def take_verdict(cfg, rule_id, cmd, payload):
    """Find and consume a matching verdict. Returns the record or None."""
    log_path = Path(cfg["verdict_log"])
    if not log_path.exists():
        return None
    now = datetime.now(timezone.utc)
    lines = log_path.read_text(encoding="utf-8").splitlines()
    for line in lines:  # any failing verdict on this target in the window blocks approval
        try:
            rec = json.loads(line)
            fresh = now - datetime.fromisoformat(rec["ts"]) <= cfg["window"]
        except Exception:
            continue
        if fresh and rec.get("pass") is False and _matches(rule_id, cmd, rec.get("target") or {}):
            return None
    for idx in range(len(lines) - 1, -1, -1):
        try:
            rec = json.loads(lines[idx])
        except Exception:
            continue
        if rec.get("used_at") or not rec.get("pass") or rec.get("reviewer") not in cfg["reviewers"]:
            continue
        if rec.get("reviewer_id") == payload.get("agent_id"):
            continue  # the approver can never be its own reviewer
        try:
            if now - datetime.fromisoformat(rec["ts"]) > cfg["window"]:
                continue
        except Exception:
            continue
        if _matches(rule_id, cmd, rec.get("target") or {}):
            rec["used_at"] = now.isoformat(timespec="seconds")
            rec["used_by"] = payload.get("agent_id")
            lines[idx] = json.dumps(rec, ensure_ascii=False)
            log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            return rec
    return None


def decide(cfg, decision, payload, tool, ti):
    """Rewrite a pr-merge / sql-write decision under the two-loop rules.
    Returns (action, rule_id, reason, escalate, verdict_or_None)."""
    action, rule_id, reason, escalate = decision
    if rule_id not in cfg["rules"] or tool not in ("Bash", "PowerShell"):
        return action, rule_id, reason, escalate, None
    cmd = ti.get("command", "")
    approver = cfg.get("approver", "supervisor")
    if not _is_subagent(payload, {approver}):
        return ("deny", rule_id,
                f"Two-loop rule: only the {approver} agent runs this. Hand it to the {approver}: it gets a "
                "reviewer's verdict first, then runs the command itself. For a merge, the command must "
                "name --repo and --match-head-commit with the reviewed head SHA. A human can also run it themselves.",
                False, None)
    verdict = take_verdict(cfg, rule_id, cmd, payload)
    if verdict:
        return ("allow", rule_id,
                f"Two-loop: approved on a passing verdict from {verdict['reviewer']} "
                f"({verdict['verdict_file']}).", False, verdict)
    if "auto" not in str(payload.get("permission_mode", "default")).lower():
        return ("ask", rule_id,
                reason + " No matching reviewer verdict, so the human decides.", escalate, None)
    return ("deny", rule_id,
            "Two-loop: no recent, unused, passing reviewer verdict matches this exact command, and in "
            "auto mode an ask could be approved without a person seeing it. Get a verdict (for a merge: same "
            "repo, PR and head SHA) or ask the human.", False, None)
