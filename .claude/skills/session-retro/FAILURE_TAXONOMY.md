# Failure taxonomy

Codes for the `failure_types` field of a retro. One session can carry
several. Use these codes only, so the rollup can count them. To add a code,
propose it in a rollup and add it here once agreed.

| Code | What happened | Typical fix |
|---|---|---|
| `WRONG-APPROACH` | Committed to a method without checking it fits the real state; several turns spent on something later discarded. | State what you believe the current state is and verify it with one check before building. |
| `INFRA-STATE` | Ran a command or write without checking role, permissions, environment, schema or current file content. | One cheap state check (current role, `git status`, read the file) before any write. |
| `INFRA-NOT-READY` | The work depended on infrastructure that did not exist yet or was not configured. | Check the dependency exists before planning around it. |
| `SKILL-SKIP` | A skill or instruction that applied was not loaded or not followed, including a skill named but never loaded. | Name and load the skill at the start; the rollup tracks skill coverage. |
| `SHALLOW-READ` | Acted on a skim of a file or doc and missed the part that mattered. | Read the relevant section in full before acting on it. |
| `SEARCH-FAIL` | Could not find a file or fact that existed, or searched the wrong place. | Search by content as well as name; check symlinks and other folders. |
| `PATH-BUG` | Wrong or stale path; looked like a missing file. | Absolute paths; grep for old paths before debugging logic. |
| `STALE-REFERENCE` | Reported state (PR, branch, status) from an old note instead of checking live. | Notes are stale by definition: check git, the PR list or the tracker live. |
| `HALLUCINATION` | Stated something false as fact: an invented number, ID, file or API. Includes trusting a subagent that never looked. | Verify any specific claim (number, ID, name) with a fresh call before reusing it. |
| `DOMAIN-GAP` | Lacked domain knowledge that existed in the project's docs or the human's head. | Add the fact to a glossary or instruction file. |
| `SCOPE-ASSUMED` | Touched files or systems the human did not ask about. | Confirm in-scope and out-of-scope at the start. |
| `SCOPE-CREEP` | Added features or follow-on work nobody asked for. | Finish the task, then offer the adjacent work as a choice. |
| `MULTI-COMMIT-CHURN` | Many small fix-up commits for one change. | Run the tests and check the diff before committing. |
| `OUTPUT-TRUNCATED` | A tool output or file was cut off and the AI acted on the partial version. | Notice truncation markers; read the rest. |
| `TOOL-WRONG` | Used the wrong tool for the job (shell syntax in the wrong shell, a write tool for a read). | Route by tool; record the quirk in the pitfalls list. |

Severity is decided in the rollup from frequency and cost, not per retro.
A code that appears in three or more sessions in a month is a candidate for
a charter rule (if a regex can catch it) or an instruction change (if it
needs judgement).
