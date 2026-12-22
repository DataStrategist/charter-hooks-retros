# The fine print

The [README](../README.md) says what this is and why. This page is the detail you'll want once you're using it.

## What it won't catch

- **Anything that doesn't look like the rule.** Rules match on text. Running a script file that contains a dangerous command looks harmless from outside. The [tests](../.claude/hooks/test_gate.py) cover the workarounds found so far, so add yours when you find one.
- **Changes to main that never go through `git push`.** The pre-push hook sees every push, but not the GitHub website or `gh api` calls that update a branch or a file. Those `gh api` calls ask first. The hook also won't run in a repo that sets its own `core.hooksPath` (some pre-commit tools do), and the session check only looks at the repo you're in.
- **MCP tools and notebook edits.** Only Bash, PowerShell, Edit and Write are checked. If your agent can write to a database through MCP, add that tool to the matcher in [settings.json](../.claude/settings.json) with rules of its own, or switch its write access off.
- **Asks that nobody reads.** In my setup, the hook's asks still reach me in bypass mode. In auto mode, an `ask` can be approved by a classifier with nobody looking. If something must never happen, make it a `deny`.
- **A lazy reviewer.** Merges and database writes can go through on a reviewer agent's verdict instead of yours. [The two-loop page](TWO_LOOP.md) covers what that does and doesn't protect against.
- **Rules that need judgement.** The `semantic_rules` at the bottom of the charter can't be checked by a script. Copy them into your `CLAUDE.md` so the agent at least reads them.

## What happens when the hook breaks

It lets calls through to Claude Code's normal permission prompts and shows a "not enforcing" warning. I'd rather lose the hook for an afternoon than have a typo in the charter lock up every tool.

The same check runs whenever a session starts. To run it yourself:

```
python .claude/hooks/self_check.py
```

No output means it's fine.

## Logs

They go in `.claude/logs/`, which git ignores.

- `decisions.jsonl` has a line for each call the hook checked. Calls that pass are counted without their content. Calls that get stopped keep an excerpt.
- `escalations.jsonl` tracks the bigger asks, where the agent has to give you a recommendation before you decide. If you approve, the record closes when the call runs.

- `verdicts.jsonl` has every reviewer verdict, pass or fail, with which agent wrote it. The verdict files themselves go in `.claude/verdicts/`, which git also ignores.

If you say no to one of those bigger asks, close the record yourself:

```
python .claude/hooks/close_escalation.py
python .claude/hooks/close_escalation.py <id> rejected "why"
```

The first command lists what's open. Agents aren't allowed to close their own, for obvious reasons.

Passwords and tokens are blanked out where the hook recognises them, which won't be every time, so treat the logs as sensitive. If several flagged calls run at the same moment, an escalation record can get lost.

Retros do get committed, so keep personal data out of them.

## Changing a rule

The fields are explained at the top of [CHARTER.yaml](../.claude/charter/CHARTER.yaml). When you change a rule, add two tests: one for the thing it must still stop, and one for the harmless thing it was wrongly stopping. Then run:

```
python .claude/hooks/test_gate.py
```

Never soften a `deny` to an `ask`. Edits to the charter, the hooks, the agent definitions and the settings also trigger an `ask`, so an agent can't quietly weaken its own rules.

`raw-data-scope` is an example from my world. Point it at your most sensitive data, or delete it.

To see which rules fired in a month, and how often you approved them:

```
python .claude/skills/retro-rollup/scripts/charter_review.py 2026-11
```

## Using it with a team

I built this for one person, so treat this part as a starting point.

- Pick one person to own the charter. They run the rollup and have the final say.
- Put their name in [CODEOWNERS](../.github/CODEOWNERS), uncomment the lines, and require code owner reviews on your main branch.
- Retros carry the author's name, so they won't overwrite each other.
- Logs stay on each person's machine. Collect them before the rollup and pass them in together:

```
python .claude/skills/retro-rollup/scripts/charter_review.py 2026-11 --log alice.jsonl bob.jsonl
```
