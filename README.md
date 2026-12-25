# /objective

A Claude Code skill: hand Claude an objective instead of a task. It asks you questions until it can
say back the outcome and goals you want and you agree. It asks if you
created a plan with Fable, suggests one if not (it can plan with Opus instead), and tells you how long the work
should take. It turns that into a testable punch list, freezes it by hash, does the work on Opus, has a separate agent
grade it, and files proof.

## What it needs

- Windows with Git Bash and Python (`py`).
- Claude Code with Opus. Fable is suggested for the plan, not required.
- Playwright, for screenshots of web pages.
- Two fixed folders, which it creates: `C:/Automation/Claude/objectives/<slug>/` for the punch list and progress, and
  `C:/Automation/Claude/proof/<slug>/` for proof.
- Optional, for the GPT reviews: [Align](https://github.com/ghannah412/align) cloned to `C:\Align`, which provides
  `C:/Align/Organization/ask_gpt.py`. Without it the skill carries on and says in the receipt that the reviews were
  skipped.

## Install or update

In Git Bash. This overwrites the installed copy:

```
git clone https://github.com/ghannah412/objective-skill
cd objective-skill
mkdir -p ~/.claude/skills/objective ~/.claude/agents
cp skills/objective/* ~/.claude/skills/objective/
cp agents/*.md ~/.claude/agents/
```

To update, run `git pull` in that folder and repeat the last three lines.

Start a new Claude Code session, then type `/objective <what you want>` or `/objective --resume <slug>`.

## Set up your global instructions first

The skill follows the rules in your global `~/.claude/CLAUDE.md`, and works best when that file covers:

- done means verified, with evidence
- what to ask you about first, and staying in scope
- the records each project keeps: TODO, lessons, bug log, decisions, feature map
- handoff notes between sessions

`progress.md` covers one objective only; it does not replace those records. To set this up, open Claude Code in this
folder and paste:

> Compare my ~/.claude/CLAUDE.md with setup/CLAUDE.template.md. Tell me what is missing or conflicts, ask me what you
> need to fill in the parts in angle brackets, and show me the exact changes. Keep everything I already have. Change
> nothing until I say yes.

A handoff note is only read by the next session if something loads it, such as a SessionStart hook. Ask Claude to set
one up if you don't have it.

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

## Changing it

The skill edits its own installed files when it learns a lesson (Phase 6). Those edits do not reach this repo by
themselves: copy the changed files back here and commit. Keep `$HOME` in the paths, not a username.

The skill text carries lessons from the author's own runs, with their project names and dates. They are examples of
what went wrong, not things you need.

## Problems and ideas

Open an issue at https://github.com/ghannah412/objective-skill/issues. Say what you asked for and what came back.

## License

MIT. See `LICENSE`.
