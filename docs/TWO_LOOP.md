# The two-loop: letting agents approve each other

For a long time, every pull request merge and every database write stopped and asked me first. When I looked back at the logs, I'd said yes to nearly all of them, and after a while I was clicking yes without reading what I was approving.

So for those two actions I took myself out of the everyday loop and put two agents in it instead: one that reviews and one that acts. Neither can do the other's job, and the hook enforces that, so it doesn't depend on the agents behaving.

## How it works

```mermaid
sequenceDiagram
    participant A as Any agent
    participant S as Supervisor
    participant R as Reviewer
    participant G as Hook
    A->>G: gh pr merge 42
    G-->>A: refused: hand it to the supervisor
    A->>S: please merge PR 42
    S->>S: reads the PR itself
    S->>R: review PR 42 at commit abc123
    R->>R: reads the diff, the issue, recent work
    R->>G: writes a verdict file
    G->>G: records who wrote it
    S->>G: gh pr merge 42 --match-head-commit abc123
    G-->>S: allowed, on the reviewer's verdict
```

1. **Only the supervisor can merge or write to a database.** If any other agent tries, the hook refuses and tells it to hand the job over.
2. **The supervisor doesn't take anyone's word for it.** It reads the pull request (or the database command) itself, then starts a reviewer.
3. **The reviewer checks the work on its own evidence** and writes a short verdict: pass or fail, plus what it looked at. It checks three things:
   - **Scope:** is this roughly what was asked for, or much bigger?
   - **Consistency:** does it follow the way things are already done in the repo?
   - **History:** is it redesigning something that was already half built?
4. **The hook records who wrote the verdict.** It can tell, because Claude Code labels every tool call a subagent makes with that agent's name, and no agent can change that label.
5. **The supervisor's merge goes through only on a matching, passing verdict.** If there isn't one, the hook asks me, like it used to.

## What makes it hard to cheat

- **A verdict only counts from a reviewer.** One written by the supervisor, the main conversation or any other agent is refused. So is any edit to a verdict after it's written, and any write to the verdict log except by the hook itself.
- **A verdict is for one exact thing.** For a merge, that means the repo, the PR number and the exact commit the reviewer read. If someone pushes another commit after the review, the merge doesn't match any more. For a database write, it's a fingerprint of the exact command.
- **Each verdict works once, and only for an hour.**
- **One failing verdict blocks the action,** even if another reviewer passed it.
- **If the hook breaks, merges and database writes are refused.** Everything else carries on with the normal permission prompts.
- **The agent definitions are protected like the charter.** Editing the supervisor or the reviewer asks me first, so nobody can quietly rewrite what "review" means.

## What it doesn't protect against

- **A lazy review.** The reviewer is the same kind of model as the agent whose work it's checking, and it can be briefed badly. Its instructions tell it to gather its own evidence, but it might not. Keep an eye on how often it passes things, because if it never fails anything, something's off.
- **A determined workaround from the shell.** A command that builds the verdict log's path out of pieces could still write to it. That's the same gap the charter itself has. So it catches honest mistakes, but it won't stop someone who's set on getting round it.
- **SQL run from a file.** The file could change after the review, so these are never approved by a verdict. They go to the human.
- **Auto mode.** In auto mode, an ask can be approved by a classifier with no person looking. So when there's no verdict in auto mode, the hook refuses instead of asking.

## Keeping an eye on it

Every approval is recorded in `.claude/logs/escalations.jsonl` as an escalation that's already closed, with `decided_by: reviewer-verdict` and the name of the reviewer. Every verdict, pass or fail, is in `.claude/logs/verdicts.jsonl`. The monthly rollup is where you look at both: how many merges went through on a verdict, how often each reviewer passed things, and whether any of those passes turned out to be wrong.

## Making it yours

The settings are in the `two_loop` block of [CHARTER.yaml](../.claude/charter/CHARTER.yaml):

- **`rules`** lists which charter rules get this treatment. I use it for merges and database writes. Anything else stays an ordinary ask.
- **`approver`** is the one agent allowed to act. **`reviewers`** lists the agents whose verdicts count.
- **`window_minutes`** is how long a verdict stays valid.

The template ships one general [reviewer](../.claude/agents/reviewer.md). I use three: one for scope and history, one for R code and one for dbt. Add yours as agent files, list them under `reviewers`, and tell the [supervisor](../.claude/agents/supervisor.md) which one to call for what.

To try it, open Claude Code and ask it to merge a pull request. The main conversation should be refused and pointed at the supervisor.
