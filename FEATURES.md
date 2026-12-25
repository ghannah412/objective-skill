# Feature map

Edit on `main`. Opened by typing `/objective` in Claude Code.

| Feature | File | Grep for |
|---|---|---|
| Whole flow, phases 1-6, resume | `skills/objective/SKILL.md` | `## Phase`, `### Resume` |
| Questions until the objective is understood | `skills/objective/SKILL.md` | `UNDERSTAND`, `### What the user wants` |
| Plan (Fable suggested, or Opus), time estimate, work on Opus | `skills/objective/SKILL.md`, `skills/objective/runner.py` | `4. PLAN`, `Opus is suggested for the work`, `worker_command` |
| GPT reviews | `skills/objective/SKILL.md` | `## GPT reviews along the way` |
| Contract freeze hash | `skills/objective/contract_sha.py` | `contract_sha` |
| Independent grading | `agents/objective-evaluator.md` | `Step 0`, `## Method` |
| Proof package | `agents/objective-proof.md` | `INDEX.md` |
| Progress file | `skills/objective/SKILL.md` | `## Progress file` |
| Unattended runs: rules | `skills/objective/SKILL.md` | `## Running unattended` |
| Unattended runs: resume, limits, no second copy | `skills/objective/runner.py` | `tick`, `reason_to_stop`, `work`, `only_one`, `worker_alive` |
| Alerts | `skills/objective/runner.py` | `alert`, `TOAST` |
| Scheduled task | `skills/objective/runner.py` | `install_task` |
| Runner tests | `tests/test_runner.py` | `RunnerTest` |
| Global instructions starter | `setup/CLAUDE.template.md` | `## Records every project keeps` |
