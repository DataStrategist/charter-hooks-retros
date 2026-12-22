# Charter, hooks and retros

Hi, I'm Amit. I'm the whole data team at a small charity, so at some point I started handing work to AI agents. Then I handed over more work, to more agents, and realised I was now the only person checking what all of them were up to, on data I really don't want to get wrong.

And they do get things wrong! One told me all about some files it had never opened. Another wrote me a perfectly good report with a pull request in it that doesn't exist. My favourite (it was not my favourite at the time) was tidying up an old folder, followed a link out of it, and deleted real data on the other side.

I could have gone back to approving every little thing, but then what's the point of having agents? So after each mess I wrote down a rule, and got a script to enforce it so I didn't have to rely on anybody remembering, me included. This repo is what that grew into, with my own work stripped out so you can use it for yours. It's built for [Claude Code](https://claude.com/claude-code).

## The three layers

| Layer | What it's for | Where it lives |
|---|---|---|
| **1. Charter** | The rules, written down: what an agent must never do, and what it has to ask me about first. | [CHARTER.md](.claude/charter/CHARTER.md) (plain words, generated from [CHARTER.yaml](.claude/charter/CHARTER.yaml)) |
| **2. Hook** | A small script reads the charter before an agent runs a command or edits a file, then lets it through, stops to ask, or refuses. | [.claude/hooks/](.claude/hooks/) |
| **3. Retro + rollup** | A retro at the end of a session says what went wrong. Once a month the rollup reads all the retros together and suggests changes to the charter. | [session-retro](.claude/skills/session-retro/SKILL.md), [retro-rollup](.claude/skills/retro-rollup/SKILL.md) |

They feed each other:

```mermaid
flowchart LR
    C[Charter] -->|is enforced by| H[Hook]
    H -->|what it stopped, and what it missed| R[Retro + rollup]
    R -->|better rules, once I agree| C
```

The third layer matters most to me, because a lot of my first rules were wrong. Some blocked me for *writing about* a dangerous command, and others missed things they should have caught. I only know that because something made me go back and look. The agents can suggest new rules, and nothing changes until I agree.

## Letting agents approve each other

Merges and database writes used to stop and ask me every time, and I said yes to nearly all of them. So now two agents handle those instead. A reviewer checks the change on its own evidence and writes a verdict, and only a supervisor agent can act, only on a passing verdict for that exact change. The hook checks who wrote what, so neither agent can do the other's job. When there's no verdict, it still comes to me.

[How the two-loop works, and what it won't protect against.](docs/TWO_LOOP.md)

## Try it

You need Python 3.10 or newer, git, and a project you use Claude Code in.

1. Copy the `.claude` folder into your project. If you already have one, merge the hooks from [settings.json](.claude/settings.json) into yours.
2. Install the one dependency: `python -m pip install pyyaml`
3. Turn on the git hook that stops pushes to main: `git config core.hooksPath .claude/githooks`
4. Check that it works: `python .claude/hooks/test_gate.py`
5. Open Claude Code there and ask it to push to main. It should get told no.

If your machine says `python3` instead of `python`, change that in `settings.json` too, or the hooks won't start.

Step 3 covers one repo. To cover every repo on your machine, point the global setting at the folder instead: `git config --global core.hooksPath /full/path/to/.claude/githooks`. Either way, the check that runs at the start of each session will tell you if it's missing.

## Day to day

Most of the time you won't notice it. When a rule does fire, you (and the agent) see which one and why.

When you finish a piece of work, say **"retro"**. You'll get a write-up of what happened, including where *you* could have helped, which stings a bit but is usually fair. There's [an example](retros/2026-12-01-example-pr-cleanup.md) so you can see what you're in for.

At the start of the month, say **"monthly rollup"** and set aside some proper time for it. It suggests rules to add, and points out any that are too jumpy or never fire. You don't have to agree with it. Whatever you do agree on goes into the charter, with a test so it stays fixed.

## What it won't stop

It's good at catching a well-meaning agent about to do something daft, but it won't stop somebody who is trying to get past it. It also can't see everything: tools that reach your systems through MCP go straight past it unless you add them.

So please keep your backups and your permissions in order, and read [the fine print](docs/FINE_PRINT.md) before you point this at anything that matters.

## Changing the rules

The rules in here are the ones *I* needed, for GitHub and databases mostly. Some will be useless to you, so delete them, and add your own as things go wrong. Each rule has a `learned_from` line where you can note what happened.

If you find a way around it (you will), I'd love to hear about it.

MIT licence, so help yourself.
