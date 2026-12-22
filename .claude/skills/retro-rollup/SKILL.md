---
name: retro-rollup
description: Monthly review across all session retros and the charter gate's decision log. Aggregates failures and scores, proposes charter rules to add, tighten or prune, rotates the capped core-rules list, and writes the rollup document. Use on "monthly rollup", "monthly review" or "retro rollup", or in the first session of a month.
---

# Retro rollup

The charter holds the rules, the hook enforces them, and the retro and
rollup together improve them. A retro covers one session. The rollup reads
a month of retros plus the hook's log, and works out with the charter owner
what the rules should be next month. Nothing in the charter or the
instruction files changes until the charter owner agrees in Phase 5.

The charter owner is one named person (on a solo setup, you). On a team,
charter changes also go through a PR reviewed by someone other than the
person proposing them: `CODEOWNERS` in this repo enforces that on GitHub.

Each person's decision log is local (`.claude/logs/`, git-ignored). On a
team, collect everyone's `decisions.jsonl` for the month into one folder
and pass them all to `charter_review.py --log a.jsonl b.jsonl ...`.

Run it monthly. Mid-month (around the 15th), run only Phase 1 to fix
missing retro fields while the sessions are still fresh.

## Phase 1: Discovery and stats

```bash
python .claude/skills/retro-rollup/scripts/rollup_stats.py YYYY-MM
```

It reads `retros/YYYY-MM-*.md` and prints:

- a metadata audit (retros missing required fields)
- session count, hours, average efficiency and communication scores
- failed tool calls as a share of all tool calls (the waste rate)
- failure codes, intervention types and charter rules fired, by frequency
- low (<= 5) and high (>= 8) efficiency sessions
- every charter candidate written in the month's retros

If the audit shows gaps, infer the missing values from each retro's own
text, show all proposed fixes at once, and write them only after the human
signs off.

## Phase 2: Patterns

From the stats and the retros themselves:

1. **Top failure codes.** For the top three, say what they have in common.
   A code in three or more sessions needs a fix: a charter rule if a regex
   can catch it, an instruction change if it needs judgement.
2. **What made good sessions good.** From the high-efficiency list, name
   two or three conditions that repeat (skill loaded up front, tight scope,
   state checked first). These are the patterns to keep.
3. **Human-side patterns.** Recurring items from "Where the human could
   have helped". Before counting one, check it was not reachable by the AI
   (git, PRs, README, tracker). If it was, it is an AI failure.

## Phase 3: Charter review

```bash
python .claude/skills/retro-rollup/scripts/charter_review.py YYYY-MM
```

It reads `.claude/logs/decisions.jsonl` and prints, per rule: how often it
asked or denied, how often the call then ran (approved), and sample
excerpts. Use it to propose:

- **Prune:** an `ask` rule approved every single time may be friction
  rather than protection. Consider narrowing it, but first ask whether the
  approvals were real reviews or habit. Rules guarding irreversible actions
  (merges, deletes, DB writes) stay even if always approved: their value is
  the one time someone says no.
- **Tighten:** a rule firing on legitimate work (prose files, read-only
  searches, variable names). Propose a narrower pattern or a
  `path_exclude`/`cmd_exclude`, plus a `pass` test case for the false
  positive and an `ask`/`deny` case for the real risk it must still catch.
- **Add:** every charter candidate from Phase 1. Check each against the
  log: if a rule did fire and the human approved anyway, it is not a gap.
- **Never move a deny rule to ask.** The deny rules are the trust anchor.
- **Two-loop rules:** an always-approved ask on an irreversible action is
  the case [the two-loop](../../../docs/TWO_LOOP.md) exists for. Propose
  adding the rule to `two_loop.rules` rather than pruning it.
- **Reviewer verdicts:** read the month's `.claude/logs/verdicts.jsonl`.
  Count verdicts per reviewer and how often each passed. A reviewer that
  passed everything is a rubber-stamp candidate: pick two or three of its
  passes and check them yourself with the charter owner. Also look for
  approvals (escalations with `decided_by: reviewer-verdict`) that a later
  retro shows were wrong.

## Phase 4: Core rules rotation

If your instruction file keeps a capped list of core rules (we cap ours at
10; everything else lives in a longer pitfalls file loaded on demand):

- A core rule not hit in any retro this month is a demotion candidate.
- A pitfalls entry hit in two or more retros this month is a promotion
  candidate.

The cap keeps the always-loaded instructions short enough to be followed.

## Phase 5: Discuss with the charter owner (do not skip)

The document is the input; the conversation is where the decisions are
made. Present:

- two or three things the human could do differently (structural changes,
  not "try harder")
- two or three AI failure patterns with session counts
- every proposed charter change from Phase 3, each with its evidence
- core-rule promotions and demotions from Phase 4
- one or two questions where the data is open to more than one reading

Record what the charter owner agrees to and what they reject, and why.

## Phase 6: Apply agreed changes

1. Edit `.claude/charter/CHARTER.yaml`: add or change the agreed rules,
   each with `added`/`updated` and a `learned_from` pointing at the retro or
   rollup, and bump `version`.
2. Add test cases to `.claude/hooks/test_gate.py` for every changed rule.
3. Run `python .claude/hooks/test_gate.py`. It must stay green.
4. Apply agreed instruction-file changes (CLAUDE.md, skills).

## Phase 7: Write the rollup

Save to `retros/rollups/ROLLUP-YYYY-MM.md`:

1. Summary: volume, main themes, efficiency trend against last month
2. Failure codes table with status (open, partly fixed, resolved)
3. Low and high efficiency sessions and what explains each group
4. Charter changes: added, tightened, pruned, rejected, with evidence
5. Core rules rotation
6. Decisions from the discussion
7. Three recommendations for next month
8. Hypothesis for next month: what you expect to change and why, so next
   month's rollup can check it

## Phase 8: Mark retros processed

Only after everything else: set `processed: true` in each of the month's
retros.
