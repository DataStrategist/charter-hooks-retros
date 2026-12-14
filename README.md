# charter-hooks-retros

Hierarchical governance for Claude Code agents. Three layers, each slower
and more considered than the one below:

| Layer | Runs | What it does | Files |
|---|---|---|---|
| **Charter + hooks** | Every tool call, in milliseconds | A deterministic hook checks each Bash, PowerShell, Edit and Write call against a YAML charter. It denies, asks a human, or lets the call through, and logs the decision. | `.claude/charter/CHARTER.yaml`, `.claude/hooks/` |
| **Session retro** | End of each session | The agent writes up what happened, every moment a human overrode it, and a draft rule for anything a human caught that no rule did. | `.claude/skills/session-retro/` |
| **Retro rollup** | Monthly | Reads a month of retros and the decision log, and proposes rules to add, tighten or prune. The charter owner decides; the tests must stay green. | `.claude/skills/retro-rollup/` |

The loop: an incident shows up in a retro, becomes a charter candidate, is
agreed in the rollup, lands in `CHARTER.yaml` with a test, and from then on
the hook catches it on every call.

## In production

This was extracted from a setup where one person runs a data team's work
on sensitive data through about 30 agents and 95 skills. From June to
December 2026 the gate checked about 50,000 tool calls: about 1,500 were
paused for a human and 237 were refused. In November 2026: 7,856 calls,
3.6% asked, 0.1% denied. The most common refusals were pushes to main,
force pushes and destructive DDL, about 45 to 65 each. Some of the DDL
refusals were false positives on text that could not execute (a grep, a
comment, a retro), which is why that rule was later narrowed.

## Install

Requires Python 3.10+ and PyYAML.

1. Copy `.claude/` into your project, or merge `.claude/settings.json` into
   your existing settings.
2. Install PyYAML for the interpreter the hooks will use:
   `python -m pip install pyyaml`. The hooks call `python`. If that is not
   the right command on your machine (often `python3` on macOS and Linux),
   change it in `.claude/settings.json`.
3. Check it: `python .claude/hooks/self_check.py` prints nothing when the
   gate can enforce, and a warning when it cannot.
4. Run the tests: `python .claude/hooks/test_gate.py`
5. Start Claude Code in the project and ask it to push to main. It is
   refused with `[charter-gate:push-to-main]`.

The self-check also runs at every session start, so a missing PyYAML or a
broken charter is shown to you rather than quietly switching the gate off.

Logs are written to `.claude/logs/` (git-ignored): `decisions.jsonl` for
every gated call, `escalations.jsonl` for asks that need a recommendation.

## Using it

- Say `retro` at the end of a session: the agent follows
  `.claude/skills/session-retro/SKILL.md` and writes to `retros/`.
- Say `monthly rollup` at the start of a month: the agent follows
  `.claude/skills/retro-rollup/SKILL.md`, runs the two scripts, and walks
  the charter owner through proposed changes.
- `python .claude/skills/retro-rollup/scripts/charter_review.py 2026-11`
  shows which rules are earning their keep.
- `python .claude/hooks/close_escalation.py` lists open escalations; a
  human closes a rejected one with
  `python .claude/hooks/close_escalation.py <id> rejected "why"`.

`retros/2026-12-01-example-pr-cleanup.md` is a sample retro. Delete it once
you have real ones.

## Design rules

- **Fail open, loudly.** If the gate errors, it lets Claude Code's normal
  permission prompts take over and shows a "not enforcing" warning. A gate
  bug must never brick the harness, and must never go unnoticed.
- **Deny rules only tighten.** Repo lifecycle, publishing, force push, push
  to main and destructive DDL are never moved to `ask`.
- **Only a call running proves approval.** The PostToolUse hook closes an
  escalation when the gated call actually runs. An agent writing an outcome
  into the escalation log is denied.
- **The gate guards its own files.** Changes to the charter, the hooks or
  the hook settings need a human's OK.
- **Every rule says where it came from.** `learned_from` on each rule names
  the incident or review that produced it.
- **Logs keep what is needed, not everything.** Passing calls are counted
  without their content. Flagged calls keep an excerpt with common secret
  shapes redacted.

## Teams

The loop works for one person and for a team. For a team:

- Name one **charter owner**. They run the monthly rollup and agree changes.
- Turn on `.github/CODEOWNERS` so charter and hook changes need a review
  from the charter owner, not just the person proposing them.
- Retros carry an `author` field and the author in the file name, so
  people's retros do not collide and the rollup can split by person.
- Decision logs are per machine. For the monthly review, collect everyone's
  `decisions.jsonl` and run
  `charter_review.py 2026-11 --log alice.jsonl bob.jsonl`.

## What this does not protect against

This is a tripwire for a cooperative agent: it catches risky actions taken
by habit or mistake. It is not a sandbox.

- **Regex rules can be got around.** A command can do the same thing in a
  form no rule matches (a script file that runs SQL, `psql -f file.sql`, an
  alias). The tests list every bypass found so far; add yours when you find
  one.
- **Only Bash, PowerShell, Edit and Write are gated.** MCP tools (including
  database MCP servers with write tools) and NotebookEdit are not. If your
  agent can write to a database through MCP, add a matcher and rules for
  those tools, or keep write tools disabled.
- **`ask` is only as strong as the person answering.** In auto-approve or
  bypass permission modes, ask rules may be approved without a human.
  Anything that must never happen belongs in a `deny` rule.
- **Redaction is best effort.** It catches common shapes (key=value, JSON
  keys, bearer tokens, URL passwords, well-known token prefixes), not every
  secret. Treat `.claude/logs/` as sensitive and do not share it.
- **Retros are committed.** Do not put personal data in them (the retro
  skill says so; check it is followed).
- **The escalation log is rewritten in place** when a call is approved. If
  several flagged calls run in parallel, a record can be lost.
- **Semantic rules are documentation.** The `semantic_rules` in the charter
  need judgement; copy them into your CLAUDE.md so the agent follows them.

## Adapting the charter

The shipped rules suit a data team working on GitHub with SQL databases.
`raw-data-scope` is a domain example: point it at your most sensitive
schema, or delete it. For every rule you change, add a `pass` test for the
false positive that prompted it and an `ask` or `deny` test for the risk it
must still catch.

## Licence

MIT. See `LICENSE`.
