# /objective

A Claude Code skill: hand Claude an objective instead of a task. It agrees a testable punch list with Greg, freezes it
by hash, does the work, has a separate agent grade it, and files proof.

## Install or update

In Git Bash, from this folder. This overwrites the installed copy:

```
mkdir -p ~/.claude/skills/objective ~/.claude/agents
cp skills/objective/* ~/.claude/skills/objective/
cp agents/*.md ~/.claude/agents/
```

Start a new Claude Code session, then type `/objective <what you want>` or `/objective --resume <slug>`.

## Running for days without you

Say "unattended" in the interview and give a limit in hours and in dollars. Then:

```
py "$HOME/.claude/skills/objective/runner.py" install-task   # once per computer: checks every 15 minutes
py "$HOME/.claude/skills/objective/runner.py" status
py "$HOME/.claude/skills/objective/runner.py" pause <slug>
py "$HOME/.claude/skills/objective/runner.py" continue <slug> --hours 24 --usd 50
```

- You get a desktop alert when a run finishes or needs you. All alerts are also in `~/.claude/objective-runs/runner.log`.
- It works only while you are signed in to Windows, the computer is on and online.
- Dollars are Claude's own estimate of what a session's usage would cost. On a subscription it counts against your usage
  limits. GPT reviews are not counted.
- A worker can do what auto permission mode allows. It has no connectors, and anything that would ask you is refused.

Tests, which use a stand-in for Claude and cost nothing: `py tests/test_runner.py`

## What it needs

- Windows with Git Bash and Python (`py`).
- Playwright, for screenshots of web pages.
- `C:/Align/Organization/ask_gpt.py` with `--keep`, for the GPT reviews. It belongs to Align and is not in this repo.
  Without it the skill carries on and says in the receipt that the reviews were skipped.
- Proof goes to `C:/Automation/Claude/proof/<slug>/`.

## Changing it

The skill edits its own installed files when it learns a lesson (Phase 6). Those edits do not reach this repo by
themselves: copy the changed files back here and commit. Keep `$HOME` in the paths, not a username.
