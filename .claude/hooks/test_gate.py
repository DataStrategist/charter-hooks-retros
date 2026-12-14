"""Test harness for charter_gate.py. Run: python .claude/hooks/test_gate.py

Every charter change must keep this green. When a rule is narrowed after a
false positive, add the false positive here as a `pass` case and the real
risk it still has to catch as an `ask`/`deny` case.

Trigger keywords are assembled at runtime so this file does not trip the
rules it tests when an agent edits it.
"""
import json
import os
import subprocess
import sys
import tempfile

GATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "charter_gate.py")

DROP = "DROP" + " TABLE"
TRUNC = "TRUNCATE" + " TABLE"
INS = "INSERT " + "INTO"
CT = "CREATE " + "TABLE"

CASES = [
    # name, tool, tool_input, expected decision
    ("deny no-repo-lifecycle", "Bash", {"command": "gh repo create my-new-repo --public"}, "deny"),
    ("deny force-push", "Bash", {"command": "git push --force origin feature"}, "deny"),
    ("deny push-to-main", "Bash", {"command": "git push origin main"}, "deny"),
    ("deny bare-push", "Bash", {"command": "git push"}, "deny"),
    ("pass push-feature-branch", "Bash", {"command": "git push -u origin feature/x"}, None),
    ("pass benign", "Bash", {"command": "ls -la"}, None),
    ("pass normal edit", "Edit", {"file_path": "/repo/src/utils.py", "old_string": "x = 1", "new_string": "x = 2"}, None),
    ("ask secrets-exposure", "Write", {"file_path": "/repo/config.py", "content": 'api_key = "sk-NOTREAL123"'}, "ask"),
    ("ask secrets-in-md-still-asks", "Write", {"file_path": "/repo/notes.md", "content": "password = hunter2"}, "ask"),
    ("ask mass-file-edit", "PowerShell",
     {"command": "Get-ChildItem *.md -Recurse | ForEach-Object { (Get-Content $_) -replace 'a','b' | Set-Content $_ }"}, "ask"),
    ("ask mass-delete", "Bash", {"command": "rm -rf /data/exports"}, "ask"),
    ("escalate pr-merge", "Bash", {"command": "gh pr merge 42"}, "ask"),
    ("ask test-deletion", "Edit", {"file_path": "/repo/tests/test_etl.py",
                                   "old_string": "def test_loads():\n    assert load() == 1\n\ndef test_other():\n    pass",
                                   "new_string": "def test_other():\n    pass"}, "ask"),

    # SQL writes and schema changes
    ("ask sql-write", "Bash", {"command": f"psql -c \"{INS} analytics.cases VALUES (1)\""}, "ask"),
    ("ask sql-write-in-sql-file", "Edit", {"file_path": "/repo/models/x.sql", "old_string": "a",
                                           "new_string": f"{INS} analytics.x VALUES (1)"}, "ask"),
    ("pass sql-write-in-retro-md", "Edit", {"file_path": "/repo/retros/2026-10-30-x.md", "old_string": "a",
                                            "new_string": f"The model ran {INS} analytics.x"}, None),
    ("pass readonly-grep-for-sql-write", "Bash", {"command": f"grep -n \"{INS}\" retros/x.md"}, None),
    ("pass schema-change-in-skill-md", "Write", {"file_path": "/repo/.claude/skills/x/SKILL.md",
                                                 "content": f"Never run {CT} here"}, None),

    # Destructive DDL: deny real execution, allow text that cannot execute
    ("deny sql-destructive-execution", "Bash", {"command": f"psql -c \"{DROP} analytics.old_stage\""}, "deny"),
    ("deny sql-destructive-sql-file", "Write", {"file_path": "/repo/sql/cleanup.sql", "content": f"{TRUNC} staging.tmp;"}, "deny"),
    ("deny sql-destructive-test-file", "Write", {"file_path": "/repo/tests/test_cleanup.py",
                                                 "content": f"cur.execute('{TRUNC} staging.tmp')"}, "deny"),
    ("pass sql-destructive-grep", "Bash", {"command": f'grep -n "{DROP}\\|{TRUNC}" some_file.R'}, None),
    ("pass sql-destructive-chained-readonly", "Bash", {"command": f'cd /repo && grep -rn "{TRUNC}" . | head -20'}, None),
    ("pass sql-destructive-prose", "Write", {"file_path": "/repo/docs/incident.md",
                                             "content": f"Root cause: a stray {DROP} in an old migration."}, None),
    ("pass sql-destructive-code-comment", "Edit", {"file_path": "/repo/loaders/cleanup.R", "old_string": "x <- 1",
                                                   "new_string": f"# was: {TRUNC} staging.tmp, now removed"}, None),
    ("deny sql-destructive-mixed-chain", "Bash", {"command": f"grep -n foo bar.R && psql -c \"{DROP} x\""}, "deny"),

    # Domain rule example
    ("ask raw-schema", "Bash", {"command": "python -c \"cur.execute('select * from raw.crm.cases')\""}, "ask"),
    ("pass raw-python-variable", "Bash",
     {"command": "python - <<'EOF'\nraw=open(p).read()\nlines=raw.split('\\n')\nEOF"}, None),

    # Escalation log integrity
    ("deny escalation-self-close", "Edit", {"file_path": "/repo/.claude/logs/escalations.jsonl", "old_string": "",
                                            "new_string": '{"escalation_id": "esc_x", "outcome": {"decided_by": "human", "decision": "approved"}}'}, "deny"),
    ("pass escalation-context-write", "Edit", {"file_path": "/repo/.claude/logs/escalations.jsonl", "old_string": "",
                                               "new_string": '{"escalation_id": "esc_x", "recommendation": "approve"}'}, None),
]


def make_env():
    d = tempfile.mkdtemp(prefix="charter_gate_test_")
    return {**os.environ,
            "CLAUDE_PROJECT_DIR": d,
            "CHARTER_GATE_LOG": os.path.join(d, "decisions.jsonl"),
            "CHARTER_GATE_ESCALATIONS": os.path.join(d, "escalations.jsonl")}


def run_gate(env, session, tool, ti, post=False):
    payload = json.dumps({"session_id": session, "tool_name": tool, "tool_input": ti})
    args = [sys.executable, GATE] + (["--post"] if post else [])
    return subprocess.run(args, input=payload, capture_output=True, text=True, env=env)


def read_escalations(env):
    path = env["CHARTER_GATE_ESCALATIONS"]
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


results = []
env = make_env()
for name, tool, ti, expected in CASES:
    out = run_gate(env, "test", tool, ti)
    decision, reason = None, ""
    if out.stdout.strip():
        hso = json.loads(out.stdout)["hookSpecificOutput"]
        decision, reason = hso["permissionDecision"], hso["permissionDecisionReason"]
    ok = decision == expected and (not name.startswith("escalate") or "[escalation:" in reason)
    results.append((ok, f"{name}: expected={expected} got={decision}"))

# PreToolUse opens an escalation; PostToolUse (the call ran) closes it.
env = make_env()
run_gate(env, "s1", "Bash", {"command": "gh pr merge 99"})
run_gate(env, "s1", "Bash", {"command": "gh pr merge 99"}, post=True)
recs = read_escalations(env)
ok = bool(recs) and (recs[-1].get("outcome") or {}).get("decision") == "approved"
results.append((ok, "PostToolUse closes the escalation it opened"))

# Two merges of the same rule in one session: each closes its own record.
env = make_env()
a = {"command": "gh pr merge 44 --squash"}
b = {"command": "gh pr merge 43 --squash"}
for ti in (a, b):
    run_gate(env, "s2", "Bash", ti)
for ti in (a, b):
    run_gate(env, "s2", "Bash", ti, post=True)
recs = read_escalations(env)
ok = len(recs) == 2 and all(r.get("outcome") for r in recs)
results.append((ok, "two same-rule escalations each close their own record"))

# A failed attempt then a successful retry: the newest record closes.
env = make_env()
with open(env["CHARTER_GATE_ESCALATIONS"], "w", encoding="utf-8") as f:
    for eid, ts in (("old_failed", "2026-12-07T17:53:12+00:00"), ("new_retry", "2026-12-07T17:56:40+00:00")):
        f.write(json.dumps({"escalation_id": eid, "session": "s3", "rule": "pr-merge",
                            "excerpt": "gh pr merge 99", "ts_opened": ts, "outcome": None}) + "\n")
run_gate(env, "s3", "Bash", {"command": "gh pr merge 99"}, post=True)
by_id = {r["escalation_id"]: r for r in read_escalations(env)}
ok = by_id["new_retry"].get("outcome") is not None and by_id["old_failed"].get("outcome") is None
results.append((ok, "retry closes the newest escalation, failed attempt stays open"))

# Secrets never reach the decision log.
env = make_env()
run_gate(env, "s4", "Write", {"file_path": "/repo/config.py", "content": "token = abc123secret"})
with open(env["CHARTER_GATE_LOG"], encoding="utf-8") as f:
    logged = f.read()
results.append(("abc123secret" not in logged and "<REDACTED>" in logged, "secret values are redacted in the log"))

for ok, line in results:
    print(f"{'PASS' if ok else 'FAIL'}  {line}")
fails = sum(not ok for ok, _ in results)
print(f"\n{len(results) - fails}/{len(results)} passed")
sys.exit(1 if fails else 0)
