# Global working rules

A starting point for `~/.claude/CLAUDE.md`. Replace the parts in <angle brackets> and drop what does not fit.
A project's own CLAUDE.md, file names and conventions come first where they differ.

## Done means verified
- Bug fix: show the failure, then the pass. New behaviour: show it working. Refactor: show nothing changed.
- Evidence is the exact command or action and the relevant output.
- If something can't be run, say what was not verified and why, and give a short manual check.
- Never weaken or skip a test to get a pass. Never present output that wasn't produced.

## Scope and permission
- Change only what the task needs. Report other problems instead of silently fixing them.
- Ask before anything irreversible, anything others will see, or a guess that would be costly if wrong.

## Records every project keeps
- `TODO.md`: open items only, accurate whenever a session could end. A closed item comes out.
- `BEST_PRACTICES.md`: lessons, written when learned: what happened, the general lesson, how to spot it next time.
- `BUGLOG.md`: confirmed bugs with symptom, root cause, fix and whether the fix was verified.
- `DECISIONS.md`: settled design decisions with the options and the reasoning.
- `FEATURES.md`: each feature, its files and the function names to search for. Updated in the same commit.
- Update these at natural checkpoints, not on every edit. TODO.md is the exception.

## Handoff notes
- Before a session ends or is cleared, write `<~/.claude/handoffs/<project folder name>.md>`: what is done, what is
  open, the exact next step, and anything to leave alone. Keep it under 15 KB.
- Check the code before redoing something a note calls unfinished; notes lag behind.

## Long work
- Prefer a fresh session with a good handoff note over one very long session.
- Try new scripts on a small sample or with a short timeout first.
- Stop background work once its result is no longer needed.

## About me
- <name, role, how much technical detail to use>
- <where projects live, which tools and accounts matter>
