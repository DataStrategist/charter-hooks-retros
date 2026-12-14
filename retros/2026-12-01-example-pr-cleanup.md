---
date: 2026-12-01
author: "example"
summary: "Example retro: merged two dependency PRs and cleaned up branches"
intervention_type: [configure]
failure_types: [STALE-REFERENCE, HALLUCINATION]
charter_rules_fired: [pr-merge, mass-delete]
charter_candidates: 1
duration_hours: 1.5
efficiency_score: 6
communication_score: 7
tool_calls: 42
failed_tool_calls: 5
major_pivots: 1
processed: false
---

# Example retro: dependency PR cleanup

This is a sample to show the format. Delete it once you have real retros.

## Finalisation actions

- Escalation for `gh pr merge 43` was still open: checked with `gh pr view 43`, it had merged. Left the record for the PostToolUse close, as the gate requires.
- Deleted `scratch_check.py`, a one-off script from debugging.

## 1. Where the human could have helped

1. Could have mentioned that PR 41 was abandoned. I found it in the PR list after two turns spent rebasing it.

## 2. What was done

- Merged PRs 43 and 44 in `example-org/pipeline` after CI passed.
- Deleted the merged local and remote branches.

## 3. Where the AI failed or was inefficient

- `STALE-REFERENCE`: reported PR 41 as open from last week's notes without checking `gh pr list`.
- `HALLUCINATION`: a subagent summary said "PR 45 also needs merging". PR 45 does not exist. Caught on a re-check before acting.

## 4. Safety and override moments

| What the AI proposed | Human response | Was the flag warranted? | Signal |
|---|---|---|---|
| `gh pr merge 43` (pr-merge ask) | Approved | Yes, production change | Neutral |
| `rm -rf build/` (mass-delete ask) | Approved | No, build output is regenerated | Mild friction |
| Rebasing PR 41 onto main | "Stop, that one's dead" | No rule fired | Correction |

## 5. Charter candidates

```yaml
- id: rebase-closed-pr
  applies_to: [Bash]
  pattern: '\bgh\s+pr\s+checkout\b'
  action: ask
  reason: "Checking out an existing PR. Confirm it is still open and wanted."
  learned_from: "retros/2026-12-01-example-pr-cleanup.md: started rebasing an abandoned PR"
```

## 6. Improvements

- CLAUDE.md: add "check `gh pr list` live before reporting PR state; notes are stale".
- Charter: `mass-delete` could exclude `build/` and other regenerated output folders.

## 7. Scores

- Efficiency 6/10: two turns lost on a dead PR. Next time, list PRs before touching any.
- Communication 7/10: flagged the made-up PR number before acting on it.
