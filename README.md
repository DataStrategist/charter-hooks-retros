# charter-hooks-retros

Hierarchical governance for Claude Code agents, built and run by one person
on sensitive data. Three layers, each slower and more considered than the
one below:

| Layer | Runs | What it does | Files |
|---|---|---|---|
| **Charter + hooks** | Every tool call, in milliseconds | A deterministic hook checks each Bash, PowerShell, Edit and Write call against a YAML charter. It denies, asks the human, or lets the call through, and logs the decision. | `.claude/charter/CHARTER.yaml`, `.claude/hooks/` |
| **Session retro** | End of each session | The agent writes up what happened, every moment the human overrode it, and a draft rule for anything the human caught that no rule did. | `.claude/skills/session-retro/` |
| **Retro rollup** | Monthly | Reads a month of retros and the gate's decision log, and proposes rules to add, tighten or prune. The human decides; the tests must stay green. | `.claude/skills/retro-rollup/` |

The loop: an incident shows up in a retro, becomes a charter candidate, is
agreed in the rollup, lands in `CHARTER.yaml` with a test, and from then on
the hook catches it on every call.

## In production

The original runs a data team's work (Snowflake, dbt, case data, a public
chatbot) through about 30 agents and 95 skills. From June to December 2026
the gate checked about 51,000 tool calls: about 1,500 were paused for the
human and 234 were refused. In November 2026 alone: 7,856 calls, 3.6%
asked, 0.1% denied.

## Install

Requires Python 3.10+ and PyYAML (`pip install pyyaml`).

1. Copy `.claude/` into your project, or merge `.claude/settings.json` into
   your existing settings.
2. Run the tests: `python .claude/hooks/test_gate.py`
3. Start Claude Code in the project. Try `git push origin main` and watch
   it get refused with `[charter-gate:push-to-main]`.

Logs are written to `.claude/logs/` (git-ignored): `decisions.jsonl` for
every gated call, `escalations.jsonl` for asks that need a recommendation.

## Design rules

- **Fail open.** Any error in the gate logs and lets Claude Code's normal
  permission prompts take over. A gate bug must never brick the harness.
- **Deny rules never soften.** Repo lifecycle, publishing, force push, push
  to main and destructive DDL stay `deny` however good the track record.
- **Only a call running proves approval.** The PostToolUse hook closes an
  escalation; an agent writing "the human approved" is denied.
- **Secrets never reach the log.** Secret-shaped values are redacted before
  any excerpt is written.
- **Every rule says where it came from.** `learned_from` on each rule names
  the incident or review that produced it.
- **Rules match text, so tune for what can execute.** Prose files and
  read-only searches are excluded from most rules; commands are always
  scanned in full.

## Using it

- `retro` at the end of a session: the agent follows
  `.claude/skills/session-retro/SKILL.md` and writes to `retros/`.
- `monthly rollup` at the start of a month: the agent follows
  `.claude/skills/retro-rollup/SKILL.md`, runs the two scripts, and walks
  you through proposed changes.
- `python .claude/skills/retro-rollup/scripts/charter_review.py 2026-11`
  on its own shows which rules are earning their keep.

`retros/2026-12-01-example-pr-cleanup.md` is a sample retro. Delete it once
you have real ones.

## Adapting the charter

The shipped rules suit a data team working on GitHub with SQL databases.
`raw-data-scope` is a domain example: point it at your most sensitive
schema, or delete it. For every rule you change, add a `pass` test for the
false positive that prompted it and an `ask`/`deny` test for the risk it
must still catch.
