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
    ("ask sql-destructive-in-code", "Edit", {"file_path": "/repo/loaders/cleanup.R", "old_string": "x <- 1",
                                             "new_string": f"# was: {TRUNC} staging.tmp, now removed"}, "ask"),
    ("ask sql-destructive-in-python", "Write", {"file_path": "/repo/etl/migrate.py",
                                                "content": f"cur.execute('{DROP} prod.cases')"}, "ask"),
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

# 2026-12-14 review: bypasses and false positives found by probing the gate.
PUSH = "pu" + "sh"
CASES += [
    # push-to-main: holes
    ("deny push-head-to-main", "Bash", {"command": f"git {PUSH} origin HEAD:main"}, "deny"),
    ("deny push-branch-to-main", "Bash", {"command": f"git {PUSH} origin feature:refs/heads/main"}, "deny"),
    ("deny push-remote-only", "Bash", {"command": f"git {PUSH} origin"}, "deny"),
    ("deny push-chained", "Bash", {"command": f"git {PUSH} && echo done"}, "deny"),
    ("deny push-with-C", "Bash", {"command": f"git -C /repo {PUSH} origin main"}, "deny"),
    ("deny force-push-plus-refspec", "Bash", {"command": f"git {PUSH} origin +feature"}, "deny"),
    # push-to-main: false positives
    ("pass commit-message-mentions-main", "Bash", {"command": f'git commit -m "prep before {PUSH} to main"'}, None),
    ("pass push-main-prefixed-branch", "Bash", {"command": f"git {PUSH} origin main-hotfix"}, None),
    ("pass push-set-upstream", "Bash", {"command": f"git {PUSH} --set-upstream origin feature/x"}, None),

    # read-only exception: newlines and substitution
    ("ask newline-hides-merge", "Bash", {"command": "cd /repo\ngh pr merge 5"}, "ask"),
    ("ask newline-hides-delete", "Bash", {"command": "grep x f\nrm -rf /data"}, "ask"),
    ("deny substitution-hides-ddl", "Bash", {"command": f"cat <(psql -c \"{DROP} x\")"}, "deny"),
    ("ask dollar-substitution-hides-delete", "Bash", {"command": "cat $(rm -rf /data)"}, "ask"),

    # wider delete and GitHub API forms
    ("ask rm-fr", "Bash", {"command": "rm -fr /data/exports"}, "ask"),
    ("ask rm-long-flags", "Bash", {"command": "rm --recursive --force /data"}, "ask"),
    ("ask remove-item-short", "PowerShell", {"command": "Remove-Item -r -fo C:\\data"}, "ask"),
    ("ask rd-s", "PowerShell", {"command": "cmd /c rd /s /q C:\\data"}, "ask"),
    ("pass rm-single-file", "Bash", {"command": "rm -f build.log"}, None),
    ("deny gh-api-visibility", "Bash", {"command": "gh api -X PATCH repos/o/r -f private=false"}, "deny"),
    ("deny gh-api-delete-repo", "Bash", {"command": "gh api -X DELETE repos/o/r"}, "deny"),
    ("ask gh-api-merge", "Bash", {"command": "gh api -X PUT repos/o/r/pulls/1/merge"}, "ask"),
    ("pass gh-api-read", "Bash", {"command": "gh api repos/o/r/pulls"}, None),

    # found while porting these fixes to a live gate
    ("deny push-bare-redirect", "Bash", {"command": f"git {PUSH} 2>&1 | tail -3"}, "deny"),
    ("ask rm-split-flags", "Bash", {"command": "rm -f -r /data"}, "ask"),
    ("pass ps-rm-force-file", "PowerShell", {"command": "rm -Force build.log"}, None),
    ("ask cat-redirect-over-charter", "Bash", {"command": "cat x > .claude/charter/CHARTER.yaml"}, "ask"),
    ("deny cat-append-escalations", "Bash", {"command": "cat x >> .claude/logs/escalations.jsonl"}, "deny"),
    ("pass readonly-with-devnull", "Bash", {"command": f"grep -rn \"{INS}\" . 2>/dev/null | head"}, None),

    # the gate protects itself
    ("ask edit-charter", "Edit", {"file_path": "/repo/.claude/charter/CHARTER.yaml", "old_string": "deny", "new_string": "ask"}, "ask"),
    ("ask edit-settings", "Write", {"file_path": "/repo/.claude/settings.json", "content": "{}"}, "ask"),
    ("ask shell-write-gate", "Bash", {"command": "sed -i 's/deny/ask/' .claude/charter/CHARTER.yaml"}, "ask"),
    ("pass run-gate-tests", "Bash", {"command": "python .claude/hooks/test_gate.py"}, None),
    ("pass readme-mentions-hooks", "Edit", {"file_path": "/repo/README.md", "old_string": "a",
                                            "new_string": "Run python .claude/hooks/test_gate.py"}, None),
    ("deny shell-append-escalations", "Bash", {"command": "echo '{}' >> .claude/logs/escalations.jsonl"}, "deny"),
    ("pass shell-read-escalations", "Bash", {"command": "cat .claude/logs/escalations.jsonl"}, None),
    ("deny edit-sets-outcome", "Edit", {"file_path": "/repo/.claude/logs/escalations.jsonl", "old_string": "",
                                        "new_string": '{"escalation_id": "esc_x", "outcome": {"decision": "approved"}}'}, "deny"),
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

# Common secret shapes are redacted in the decision log (flagged calls keep an excerpt).
env = make_env()
secrets = {
    "token = abc123secret": "abc123secret",
    "AWS_SECRET_ACCESS_KEY=wJalrXUtnFEMIK7MDENG": "wJalrXUtnFEMIK7MDENG",
    '{"password": "hunter two"} password = 1': "hunter two",
    'api_key = "spaced secret value"': "spaced secret",
    "curl -H 'Authorization: Bearer eyJhbGciOiJIUzI1NiJ9xyz' api_key=x": "eyJhbGciOiJIUzI1NiJ9xyz",
    "DB = 'postgresql://user:s3cretpw@db.example.com/x' # api_key": "s3cretpw",
    "GITHUB = 'ghp_abcdefghijklmnop1234' # token": "ghp_abcdefghijklmnop1234",
    "client_secret=topsecretvalue": "topsecretvalue",
}
for content in secrets:
    run_gate(env, "s4", "Write", {"file_path": "/repo/config.py", "content": content})
with open(env["CHARTER_GATE_LOG"], encoding="utf-8") as f:
    logged = f.read()
leaked = [v for v in secrets.values() if v in logged]
results.append((not leaked, f"secret values are redacted in the log (leaked: {leaked or 'none'})"))

# Passing calls are counted without their content.
env = make_env()
run_gate(env, "s5", "Write", {"file_path": "/repo/notes.txt", "content": "client name Jane Example"})
with open(env["CHARTER_GATE_LOG"], encoding="utf-8") as f:
    logged = f.read()
results.append(("Jane Example" not in logged and '"pass"' in logged, "pass decisions are logged without content"))

# A broken gate fails open but says so.
env = {**make_env(), "CHARTER_PATH": os.path.join(tempfile.mkdtemp(), "missing.yaml")}
out = run_gate(env, "s6", "Bash", {"command": "gh repo delete o/r --yes"})
results.append(("NOT ENFORCING" in out.stdout and "permissionDecision" not in out.stdout,
                "a broken charter fails open with a visible warning"))

# The SessionStart self-check passes on a healthy install and fails on a broken one.
SELF_CHECK = os.path.join(os.path.dirname(GATE), "self_check.py")
ok_run = subprocess.run([sys.executable, SELF_CHECK], input="", capture_output=True, text=True, env=make_env())
bad_run = subprocess.run([sys.executable, SELF_CHECK], input="", capture_output=True, text=True, env=env)
results.append((ok_run.stdout.strip() == "" and "NOT ENFORCING" in bad_run.stdout,
                "self-check is silent when healthy and warns when the charter is broken"))

# CHARTER.md is generated from CHARTER.yaml and must not drift.
render = subprocess.run([sys.executable, os.path.join(os.path.dirname(GATE), "render_charter.py"), "--check"],
                        capture_output=True, text=True)
results.append((render.returncode == 0, "CHARTER.md matches CHARTER.yaml"))

for ok, line in results:
    print(f"{'PASS' if ok else 'FAIL'}  {line}")
fails = sum(not ok for ok, _ in results)
print(f"\n{len(results) - fails}/{len(results)} passed")
sys.exit(1 if fails else 0)
