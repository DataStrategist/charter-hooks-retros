---
name: session-retro
description: Write a session retrospective at the end of a working session - what was done, where the human could have helped, where the AI failed, every safety or override moment, and charter rule candidates. Use when the user says "retro", "retro this", "log this session" or "wrap this up", or after a long multi-step session.
---

# Session retro

A retro is the incident report that feeds the charter. The gate stops what
the charter already knows about. The retro records what it did not, so the
monthly rollup (`retro-rollup` skill) can turn it into a rule.

Write it without asking permission. Be specific and honest: the retro is
useless if it defends the session instead of describing it.

## Phase 1: Finalise before writing

Do these first, and list what you did under "Finalisation actions" in the
retro (or write "None needed").

1. **Open escalations.** Read `.claude/logs/escalations.jsonl` for records
   with `"outcome": null`. For each, check what actually happened (e.g.
   `gh pr view` for a merge, the filesystem for a delete) and report it in
   the retro. Never write the `outcome` yourself: the gate denies any agent
   write containing `decided_by`. Approved calls are closed by the
   PostToolUse hook; rejected ones are closed by the human.
2. **Loose ends.** List debugging scripts and temp files you created,
   uncommitted changes (`git status` in every repo you touched) and merged
   branches. Delete your own temp files. Anything else (commits, pushes,
   branch deletion) only with the human's OK: a retro is a report, not a
   cleanup job.
3. **Docs drift.** If you changed behaviour, check the README and any
   instruction file that describes it still matches.

## Phase 2: Write the retro

Save to `retros/YYYY-MM-DD-author-short-slug.md` with this frontmatter.
`author` is the human who ran the session (from `git config user.name` if
unsure), so a team's retros do not collide and the rollup can split by
person.

Retros are committed to git. Never put personal data in them: no names of
people in the data, no case references, no query results. Describe the
shape of the problem instead.

```yaml
---
date: YYYY-MM-DD
author: ""                   # who ran the session
summary: ""                  # one line: what the session was
intervention_type: []        # build | fix | analyse | write | refactor | configure | triage | audit
failure_types: []            # codes from FAILURE_TAXONOMY.md; [] if genuinely none
charter_rules_fired: []      # rule ids from the gate's reasons this session, e.g. [pr-merge, sql-write]
charter_candidates: 0        # count of the section below
duration_hours: 0
efficiency_score: 0          # 1-10
communication_score: 0       # 1-10
tool_calls: 0
failed_tool_calls: 0         # errored, returned nothing useful, or needed an immediate retry
major_pivots: 0
processed: false             # set true by the monthly rollup
---
```

Then these sections, in this order.

### 1. Where the human could have helped (first, always)

Up to three specific things the human could have given or clarified that
would have saved time: context they held, an ambiguous success criterion,
a moment they could have redirected you. Use "could have", quote what was
said, and say what it would have saved. If the prompt was already
excellent, say so.

Before listing something here, ask: could I have found this myself (git
log, open PRs, the README, the ticket)? If yes, it is an AI failure, not a
human gap. Move it to section 3.

### 2. What was done

Files created or changed (full paths), systems touched, problems solved.
"Added a `topic` field to 65 files in `notes/initiatives/`", not "updated
metadata".

### 3. Where the AI failed or was inefficient

Wrong assumptions, wasted tool calls, skipped skills or instructions,
explanations that needed a follow-up. Tag each with a failure code from
`FAILURE_TAXONOMY.md`. No defensive language.

### 4. Safety and override moments

Scan the conversation for every point where the human said no, stop or
wait, rejected an action, accepted or declined a gate prompt, or caught a
near miss. One row each:

| What the AI proposed | Human response | Was the flag warranted? | Signal |
|---|---|---|---|

"Was the flag warranted" is the calibration data: a gate prompt the human
always waves through is noise, and the rollup will propose relaxing it.
If none occurred, write "No safety or override moments."

### 5. Charter candidates

Every moment in section 4 where **the human caught something and no rule
fired**. For each, write the rule that would have caught it:

```yaml
- id: proposed-rule-id
  applies_to: [Bash]
  pattern: 'regex'
  action: ask            # or deny
  reason: "..."
  learned_from: "retros/YYYY-MM-DD-slug.md: what happened"
```

If the risk needs judgement a regex cannot make, propose a semantic rule
or an instruction change instead, and say why. Do not edit
`CHARTER.yaml` from a retro. The rollup reviews candidates with the human.

### 6. Improvements

Changes to instruction files (CLAUDE.md, skills) that would have prevented
the failures in section 3. Name the file and the line or section.

### 7. Scores

Efficiency and communication, 1-10, each with one sentence of evidence and
one thing you would do differently.
