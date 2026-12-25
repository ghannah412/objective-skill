---
name: objective
description: Hand Claude an objective, not a task (Rule 4 from "How Anthropic Engineers ACTUALLY Automate Their Work"). Asks the user questions in rounds until they confirm it has understood the outcome and goals they want, asks if they created a plan with Fable and if not suggests it (Opus plans it if they prefer), estimates how long it will take, then drafts the checklist of what done looks like, red-teams it, interviews the user to compile it into a specific testable punch list (the contract, frozen by hash after approval), executes the plan on Opus, has an independent objective-evaluator agent grade the result against the punch list with real tool access, and has an objective-proof agent drop verifiable proof (screenshots, command outputs) into C:/Automation/Claude/proof/. Supports --resume SLUG to continue an approved punch list, and unattended runs over several days within a time and spending limit. Use ONLY when the user explicitly types /objective, optionally followed by the objective text or --resume SLUG, or when runner.py starts it with --resume SLUG --auto.
---

# /objective: Contract, Evaluator, Proof

Implements the three-part scaffolding from the Anthropic engineers video
(vault: `wiki/analyses/How Anthropic Engineers ACTUALLY Automate Their Work 2026-07-16.md`):

1. **Contract**: agree on what "done" looks like BEFORE any work. Granular
   criteria mean the agent knows exactly which line to fix; vague criteria
   mean the generator shrugs. The contract is red-teamed before approval and
   frozen by hash after it.
2. **Evaluator**: a SEPARATE agent grades the work by actually running the
   checks. A model cannot honestly grade its own output (you do not let an
   employee write their own review).
3. **Proof**: a receipt with evidence. Explicit counts, screenshots, command
   outputs, filed under C:/Automation/Claude/proof/. Proof is collected
   on FAIL too, not just PASS.

```
  /objective <OBJECTIVE>                /objective --resume <slug>
        |                                     |
        v                                     |
  PHASE 1: CONTRACT                           |
  UNDERSTAND: questions in rounds, say it     |
    back, user confirms or corrects           |
  PLAN: made with Fable, or else with Opus    |
    --> plan.md, with a time estimate         |
  draft done-checklist --> RED-TEAM agent     |
    --> interview the user --> punchlist.md   |
    --> freeze: Contract-SHA256 stamped       |
        (human gate: the user approves;       |
         unattended: print receipt,           |
         stop; resume = the approval)         |
        |                                     |
        v                                     v
  PHASE 2: ACCESS AUDIT  <--------------------+
  for each punch item: can the evaluator actually
  run its verify step? fix or flag gaps
        |
        v
  PHASE 3: EXECUTE
  main session, on Opus, works through plan.md
  (minimum viable worker)
        |
        v
  PHASE 4: EVALUATE          <-- objective-evaluator agent
  hash check first, then runs every verify step,
  PASS/FAIL/NEEDS_HUMAN per item
        |
   FAIL | (fix the WORK, never the contract;
        |  re-evaluate, max 4 loops, then stop
        |  and report to the user)
   PASS v
  PHASE 5: PROOF             <-- objective-proof agent
  screenshots + outputs --> C:/Automation/Claude/proof/<slug>/
  (also runs after a final FAIL, as failure evidence)
        |
        v
  RECEIPT to the user: counts, NEEDS_HUMAN checklist, proof path
    --> print receipt in terminal (every run)
        |
        v
  PHASE 6: LESSONS (self-healing pass, same turn)
```

## GPT reviews along the way (added 2026-12-23)

GPT reviews every objective as it goes, in one conversation that remembers the earlier reviews. Claude asks; the user
carries nothing. Write the message to a scratch file, then in Bash with a 600000 ms timeout:

```
py -3.13 C:/Align/Organization/ask_gpt.py --folder <project root> --keep <objective dir>/gpt-review.md < message.txt
```

`gpt-review.md` sits beside punchlist.md. It holds the conversation id and every message and answer, so the same
command carries on after a `/clear` or a `--resume`. For a review that needs longer than 9 minutes, add
`--minutes 25` and run it in the background with a longer outer timeout. One GPT call at a time per objective: read
its answer and deal with it before the next review or any evaluation.

**Keep `gpt-status.md` beside it**, one line per review point: what it covers, due / asked / answered / resolved / skipped (resolved = every point fixed or answered), how many
faults were real, what is still disagreed, why if skipped. Write the line when the review becomes due, not after.
Before every evaluation, and first thing on a `--resume`, read it with the end of gpt-review.md, and finish
anything not yet resolved or skipped. The receipt is built from it.

**When to ask** (each is one review point):
1. The draft checklist, before the user's interview (Phase 1 step 6).
2. Each finished piece of work in Phase 3: a group of punch items that stands on its own. Not every edit.
3. All of it, before the first evaluation.
4. The fix after a failed evaluation round, before the next round.
5. Any time you are stuck or choosing between two designs.

**What to send:** the objective, what the user confirmed in Phase 1 step 2, plan.md if there is one, and the draft checklist the first time. In the first message after the user approves, the
punchlist.md path, telling GPT to read it because the interview may have changed it. After that, the punch items this piece
covers, the files changed (or the git range), what was run and what it printed, and what you are unsure of. Ask for
faults that matter, each with an example that fails or a check that can be repeated, and for "no faults" if there
are none. GPT can read the project but not change it or see anything outside this conversation.

**What to do with the answer:** check each point yourself. Fix the real ones and say so in the next message; answer
the wrong ones with evidence. Ignore invented extremes that no real use would meet. At most 5 messages on one review
point; still disagreeing after that, note both sides in gpt-status.md for the receipt and carry on, unless it changes
the contract, which is always the user's.

**Limits:**
- GPT's answer is advice. It never approves the contract, never replaces the objective-evaluator, and never
  reaches the evaluator: not in its prompt, not in punchlist.md.
- Customer data: this sends project files to GPT. Use it only for folders the user has already cleared for
  GPT. For any other customer data, ask the user before the first GPT call and write the answer in gpt-status.md;
  without a yes, skip the GPT reviews and say so in the receipt.
- If GPT does not answer, try once more, then carry on without that review and say so in the receipt.

## Progress file (every run)

`progress.md` sits beside punchlist.md and is what a new session starts from, so keep it true at all times. Write it
at approval, then update it after each finished piece, before any long command or evaluation, and before ending a turn:

```markdown
State: working
Next: <the exact next action, with file paths>

## Done
- <piece> | <punch items> | <commit or files> | <check run and what it printed>

## Know before continuing
- <decision made and why, approach that failed, things half done or running>
```

`State:` is the first line and is one of `working`, `needs-user: <the question in one line>`, or
`finished: <the receipt's counts>`. Set `finished` only after the receipt and Phase 6, also when the run ends in FAIL.
Keep the file under 15 KB: shorten finished pieces, never the "Know" list.

**It does not replace the project's own records.** Every CLAUDE.md rule still applies during a run. progress.md covers
this one objective; keep the project's TODO, lessons or best-practices file, BUGLOG, DECISIONS, FEATURES, HOURS and the
handoff note as CLAUDE.md or the project says, and point to them instead of copying them. An open item that outlives
the objective goes in the project's TODO. If a criterion limits which files may change, list those records in it, so
that keeping them is not a violation.

## Running unattended

`runner.py` starts a worker session (`/objective --resume <slug> --auto`) for each run the user enabled, one at a time,
checked every 15 minutes by the Windows task "Objective runner". It checks the contract against the approved hash,
stops at the time or spending limit, stops after 3 sessions in a row that leave progress.md unchanged, waits out usage
limits, and shows a desktop alert when the run finishes or needs the user.

**Handing over** (an attended session, after the user's approval and their two limits):

```
py "$HOME/.claude/skills/objective/runner.py" enable <punchlist.md> --project <root> --hours <N> --usd <N>
```

Check the task exists (`schtasks /query /tn "Objective runner"`); if not, `runner.py install-task` after the user's yes.
Tell the user what will need them: the worker has no connectors (Slack, mail, Notion), and anything the permission check
would ask about is refused. Then END the turn. From here the worker owns the files; this session does not touch them.

**A worker session (`--auto`)**
- `--auto` is never approval. If the contract is not approved or the hash differs, change nothing and end.
- Read progress.md first and continue from `Next:`. Check that the last piece is really there before building on it.
- Nobody can answer. If only the user can decide, set `State: needs-user: <question>`, put the options under "Know before
  continuing", and end. First finish any other punch items that do not depend on the answer. A refused permission is
  the same: never look for a way round it.
- Where CLAUDE.md says to ask for `/clear`, bring progress.md and the handoff note up to date and end the session
  instead; the runner starts a fresh one. Start no `/clear` timer.
- Ending the turn ends the session and anything it left in the background, so wait for commands and agents.
- The 4 evaluation loops are for the whole run, not per session. Count the rounds in the Evaluation log.
- Do not change the limits, the runner or the installed skill. In Phase 6, write lessons about the skill in
  `## Lessons` as proposals for the user.

**When the user comes back** (`/objective --resume <slug>` in their own session): run `runner.py status` first. If the run is
listed and not finished, `runner.py pause <slug>` before touching anything, which also stops its worker. Get their answer,
write it in progress.md, set `State: working`, then `runner.py continue <slug>` (add `--hours N` or `--usd N` only if
they give more) and end the turn. If the contract changed with their approval, use `enable` again instead: it starts
fresh limits, so ask for them.

## Phase 1: Contract (understand, plan, draft, red-team, then interview)

1. Take the objective from the arguments. If `/objective` was typed with no
   objective, ask the user for it in one message. If the argument is
   `--resume <slug>`, skip to **Resume** below.
2. UNDERSTAND the objective before drafting anything. The typed objective is where this starts, not what the user
   means in full. Never skip it because the objective looks clear: a clear one gets a short round.
   - **Look first.** Read the project's records and the files the objective names, so no question asks for something
     already written down.
   - **Ask about a plan in the first round:** "Did you create a plan with Fable?" Options: "Yes" (they give the file or
     paste it), "No, I'll make one with Fable first" (suggested: Fable on high effort is the better planner), and
     "No, carry on without Fable" (Opus plans it here). Fable is a suggestion, never a requirement: make it once, take
     any answer, and do not bring it up again. Leave the question out if they already answered it when they typed
     `/objective`. Having a plan does not replace the other questions.
   - **Always settle these two,** however clear the request looks: the outcome they want (what is different for them
     when this is finished) and their goals (what it has to achieve, most important first).
   - **Ask in rounds** with AskUserQuestion, 2-4 questions a round (in plain text if it isn't available). Each question
     says what you found or assume, and its options are different things the user could mean, your best guess first.
     Pick what is still unknown from: why they want it and what happens with the result; who uses it; what they would
     look at to call it a success; what would disappoint them even if everything worked; what is wrong today; what must
     stay as it is; which part matters most if not all of it fits. No questions about thresholds, proof or how to build
     it; those belong to step 7.
   - **Follow the answers.** Each round comes from what the last one said. An answer that is vague, surprising or
     contradicts the objective or the project gets a follow-up, not a guess.
   - **Say it back,** in plain words and in the pop-up itself: the outcome and why they want it, their goals in order,
     what success looks like to them, what is out, anything you are still assuming, and a first rough idea of how long it
     will take (step 4 says how). Ask "Is this what you want?", with "Yes" and "Not quite" as
     options. On a correction, ask about it and say it back again.
   - **Move on only when they confirm.** If they tell you to stop asking, stop, and list what you are assuming where
     they will see it at approval. After three rounds with something still open, say what it is and offer a default.
   - Nobody there to answer (`claude -p`, Task Scheduler): do not guess silently. Draft from your best reading, put each
     open question and the answer you assumed under `### What the user wants`, and stop at step 10.
     Plan it yourself and say so in plan.md.
3. Create a slug: lowercase, hyphens, no dates (e.g. `rebuild-landing-page`), and
   its objective directory (step 8 says where).
4. PLAN, once they have confirmed step 2, and keep it in `plan.md` beside punchlist.md.
   - **They have one,** from Fable or anywhere else: read all of it and check it against what they confirmed and
     against the project as it is now.
     Ask about anything missing, out of date or in conflict. Do not rewrite it or make a second one. Copy it to plan.md
     with the agreed changes marked.
   - **They will make one with Fable:** tell them to switch this session to Fable on high effort in the model picker
     and say "plan it". Everything they confirmed is already here. Then write the plan, and suggest switching back to
     Opus for the work. They can also make it in another session and bring it back. End your turn while they do.
   - **They don't want Fable:** plan it yourself, on Opus.
   - **What a plan holds:** the pieces in order, what each delivers, which files it touches, what depends on what, the
     risks, what needs the user, and how long each piece should take. A small objective gets a few lines.
   - **Say how long it will take:** a range for your working time, and separately what waits on
     them (sign-ins, approvals, data) or on something slow (long test runs, studies). Count the evaluation and fix rounds.
     It is your own time, not what a person would need. Base it on something you can name, such as a timed run of the
     slowest command or an earlier objective's receipt; if there is nothing to go on, say it is a guess. If it is too long for one
     sitting, say so here and suggest running unattended.
   - **Show the plan** in a few plain lines with that time, in the pop-up, and ask if it is right before drafting the
     checklist. The plan is not frozen: if a better way turns up, change plan.md and note why in progress.md. The
     contract decides what done means.
5. DRAFT the done-checklist yourself first, from what the user confirmed in step 2: 8-20 candidate
   criteria covering functionality, quality, edge cases, and delivery. Everything they said success looks like,
   and everything that would disappoint them, is covered by a criterion. Every criterion must be
   binary (pass or fail, no "mostly works") and testable by a concrete action
   (a command to run, a file to check, a page to load, a number to count).
   Structural requirements for the draft:
   - **At least one live end-to-end item, and it must be falsifiable.** One
     criterion must exercise the real system through the real consumer (a
     live Slack post arriving, a real inbox scan over real mail, the emitted
     file loading in the actual downstream tool), not a fixture or a parse
     check. Lab-notes canon: a test that only proves the artifact parses
     proves nothing about whether it is right, and load-bearing false
     positives surface only on live runs. The live item must ALSO state how
     the test is proven capable of failing, asserted in the same punch item:
     for a presence test, a paired CONTROL run with the artifact removed that
     fails the identical check; for a scanner, finding a deliberately planted
     instance first. A live test with no control is the worst item on a punch
     list, because it launders a green result. Caught in the wild: a criterion
     reading "a headless run invokes the skill and the reply contains the
     value equation terms" passes identically with the skill directory
     deleted, since any model recites that from training data.
   - **Freeze outcomes, not implementation constants.** When the red team
     proposes a numeric UI proxy (font size in px, a colour, a margin), write
     the criterion as the outcome it stands for (legible when projected at
     1440x900, judged by the evaluator from a screenshot) and keep the number
     as guidance in the verify text, not as the pass condition. A frozen CSS
     value forces a global change to satisfy the letter of the contract.
   - **Freeze selection rules, not guessed instances, when the data does not
     exist yet.** If a verify step's premise depends on numbers the work will
     produce, write the rule ("an element quoted in the doc that moves more
     than 5 points"), not a named instance with an asserted value. Caught in
     the wild (customer-qa-review, 2026-09-26): a control named one element
     and asserted a 5-point move; the measured move was 4.49, so a correct
     result failed on a contract defect only the user could amend.
   - **At least one negative criterion.** Something that must NOT happen
     (no token leaks in the proof package, no writes outside the target dir,
     second run creates 0 new rows).
   - **A path allowlist names the wiring, not just the feature files.** If a criterion limits
     which files a change may touch, list every file a feature of that kind must touch to work
     end to end (IPC handlers, preload bridges, type declarations, stylesheets), as hunks if shared.
     Caught in the wild (engineer-iq-beta S1, 2026-10-01): D1 omitted `ipc.cjs`, `preload.cjs` and
     `vite-env.d.ts`, so the first package needed the user to re-open the gate for a new channel.
   - **A hands-off criterion over files the builder doesn't own says who must not change them.**
     Write "the builder changes none of X (hash diff; any change attributed to someone else is
     listed with the evidence)", not "X is unchanged". Caught in the wild (ccn-backup-review P14,
     2026-10-20): 20 decks the builder never touched were deleted by someone else, so P14 failed
     both rounds on an action outside the builder's control and only the user could close it.
   - **Idempotency, when pipeline-shaped.** If the objective builds anything
     that ingests, syncs, or uploads: include "run twice, second run shows 0
     new" as a candidate criterion.
6. RED-TEAM the draft before showing it to the user. Spawn a fresh
   `general-purpose` agent (run_in_background false) whose prompt contains
   ONLY the objective text, what the user confirmed in step 2 and the draft checklist, with this task: "Write
   the most plausible scenario in which every one of these criteria passes
   and the user is still unhappy with the result. Then list which criteria are
   weak (passable without the objective being met, unverifiable as written,
   or measuring a proxy instead of the outcome) and propose a sharper verify
   step for each." Fold its findings into the draft: tighten weak verify
   steps, add missing criteria. Note in punchlist.md that the red-team pass
   ran and what it changed (one line). Send GPT the same task with the draft checklist in the message
   (review point 1 above; punchlist.md doesn't exist yet) and fold in what holds up.
7. INTERVIEW the user to compile it into the punch list. Step 2 settled what they want; this settles how it is
   measured, so do not ask step 2's questions again. If the red team shows the objective itself was misread, go back
   to step 2. Use AskUserQuestion in
   batches (max 4 questions per call, 1-3 calls). Ask only what changes the
   contract: scope boundaries, measurable thresholds, what proof they want,
   what is explicitly OUT of scope. Do not ask what you can decide yourself.
8. Write the contract to `objectives/<slug>/punchlist.md` under the current
   project root (create the dir). If cwd is not a project, use
   `C:/Automation/Claude/objectives/<slug>/`. Format:

   ```markdown
   # Punch List: <objective>
   Created: <date from datetime.now(), never the narrative date>
   Status: awaiting-approval | contract-approved | in-progress | evaluated-pass | evaluated-fail
   Contract-SHA256: <stamped at approval, see step 9>

   ## Contract
   ### What the user wants
   <what they confirmed in step 2: the outcome and why, their goals in order, what success looks like to them, what would disappoint them,
   any assumption or open question left. Frozen with the rest. It explains the items; it is not graded itself.>

   ### Punch items
   - [ ] P1. <criterion, binary> | verify: <exact command / check / URL> | proof: <artifact>
   - [ ] P2. ...

   ### Out of scope
   - <explicit exclusions from the interview>
   (level 3, inside `## Contract`: contract_sha.py hashes only up to the
   next `## ` heading, so a level-2 Out of scope would sit outside the
   freeze. Found by WP14 of everything-works-together, 2026-09-26.)

   ## Access audit
   (Phase 2 findings)

   ## Evaluation log
   (evaluator appends dated verdict tables here)

   ## Lessons
   (Phase 6 appends here)
   ```

9. **Approval and freeze.** Show the user the final punch list with the time estimate, updated if the
   checklist changed it, and get an explicit OK before executing. This is the one hard human gate. On OK:
   set Status to `contract-approved` and stamp the freeze hash:

   ```
   py "$HOME/.claude/skills/objective/contract_sha.py" <punchlist.md>
   ```

   Write the output into the `Contract-SHA256:` line. From this moment the
   `## Contract` and `## Out of scope` sections are FROZEN: if evaluation
   later reveals a criterion is genuinely wrong (not merely failing), stop
   and re-open the gate with the user; never edit the contract silently. The
   evaluator recomputes this hash and fails the whole run on drift.

10. **Unattended runs** (`claude -p`, Task Scheduler, Linear agent): stop after
   writing the punch list with Status `awaiting-approval`. Post the full
   punch list where the user will see it (terminal output here):

   (Slack push is not configured on this machine. Skip it and
   report in the terminal instead.)

   Report where the punch list is and how to resume. Never self-approve.

11. **Hand over to the runner, if the user wants it to run without them.** Ask in the interview: attended or
   unattended, and if unattended, how many hours and how many dollars at most. He names both numbers; offer a
   suggestion based on the time estimate but never fill them in. After approval and the Phase 2 access audit, follow "Running unattended".

### Resume (`/objective --resume <slug>`)

Locate `objectives/<slug>/punchlist.md` (project root first, then
`C:/Automation/Claude/objectives/<slug>/`). The user explicitly invoking
resume IS the human approval, unless `### What the user wants` still lists open questions: ask those first
(step 2), correct the punch list, and get the OK in step 9. Otherwise, if Status is `awaiting-approval`, set it to
`contract-approved` and stamp Contract-SHA256 now (step 9). An approved contract is not
re-interviewed. If the file has
a hash already, verify it with contract_sha.py before proceeding; on
mismatch, stop and show the user the drift. With `--auto`, or if `runner.py status` lists this run, follow "Running
unattended" first. Read progress.md and plan.md, then gpt-status.md and do any GPT
review not yet resolved. Then continue at Phase 2 (or Phase
4 if Status is already `in-progress` and the work looks complete).

Before building, and again before staging, check that no other session is editing the same tree:
`ListAgents` for a busy session on the same repo, and modification times on the package's files
against your own edits. Two builders on one package overwrite each other's files silently (caught
in engineer-iq-beta S1, 2026-10-01: a second session rewrote the grader's prompt and the access audit
mid-build). If one is found, stop and ask the user which session carries on.

## Phase 2: Access audit

Before executing, audit that the EVALUATOR will be able to run every verify
step (the video: "audit my system... to make sure the agent has all the
necessary access to evaluate final products"):

- File checks: paths readable from this machine?
- CLI checks: `gws auth status`, `mgc` reachable, git remotes, etc. as needed
  by the verify steps. Follow lab-notes canon (interpreter pinning, OAuth rot).
- Browser/screenshot checks: Playwright available for web UIs
  (`npx playwright --version`); a PowerShell screen capture for desktop windows. Note that
  the evaluator can judge visuals itself (it screenshots and Reads the image),
  so a visual criterion IS evaluator-checkable when Playwright works.
- Run every verify COMMAND once under the shell the evaluator will actually use
  (the Bash tool here is Git Bash, not zsh; the example below is from another machine) and confirm it produces a non-vacuous
  result on a planted positive. Caught in the wild: `grep --include=*.ts`
  unquoted aborts under zsh with "no matches found" and a trailing `| wc -l`
  prints 0, a clean-looking scan that never ran. Quote the globs or prefix
  `bash -c`. Do this BEFORE the freeze; a verify step fixed after the freeze
  re-opens the gate.
- Every verify command that writes artifacts (recordings, screenshots, result
  files) needs an output-directory option, or each evaluator round overwrites
  the builder's proof with its own run. Caught in the wild:
  front-door-merge-and-narration, 2026-09-26, three evaluator rounds of
  back-up-and-restore around `check_voice_live` and `check_flythrough`.
- A criterion graded on the person's REAL data ("one real example of each", "the real store")
  needs that data to exist before the first evaluation. Check it in the audit, and if it is missing,
  ask the person to create it while you build, not after a FAIL. Caught in the wild
  (engineer-iq-beta S2, 2026-10-01): the user's record had no notebook card; round 1 failed on data alone.
- A "nothing changed vs a baseline" criterion must be checked against the live tree BEFORE the freeze.
  If the baseline was taken earlier (by another session, an hour ago), files may already be gone or
  changed by someone else; then re-baseline at freeze time or ask the user, so the item grades this run's
  work and not someone else's tidy. Caught in the wild (ccn-finish-overnight, 2026-10-19): 20 root decks
  deleted 25 minutes before the session started failed P15 in all four rounds.
- A criterion that fixes a method (a pricing basis, a count rule) must be checked against the
  project's decisions on file before the freeze; one written from a reviewer's finding contradicted a
  recorded decision and cost a round (ccn-finish-overnight P8, priced per circuit-mile vs Eithar's
  line-mile rule; fixed by reporting both).
- Anything the evaluator cannot reach: fix it now if cheap, otherwise rewrite
  that punch item's verify step to something checkable, or flag it to the user.
  A punch item with an unrunnable verify step is not a contract item.
  Rewriting a verify step after the freeze requires re-opening the gate
  (show the user, re-stamp the hash); prefer fixing access over rewriting.

Record the audit result in the `## Access audit` section of punchlist.md.

## Phase 3: Execute

**Opus is suggested for the work.** If this session runs on another model, say so once and that they can switch in the
model picker, then carry on with whatever they choose. The runner starts its workers on Opus by itself.

Follow plan.md piece by piece. Write the start and finish time of each piece in progress.md. As soon as the work looks
like taking clearly longer than you said, tell the user the new figure and the reason; when unattended, write it under
"Know before continuing".

Do the work in the main session, at whatever scale it needs (direct edits,
subagents, task file). Update punchlist.md Status to `in-progress`. Follow all
global rules (simplicity first, surgical changes, no em-dashes). Update progress.md after each finished piece.

When the builder is a subagent, check its brief against the contract's own
git and process rules before sending it. A brief that asked for checkpoint
commits under a contract saying "commits land only after PASS" cost a round
and a ruling from the user (everything-works-together WP9, 2026-09-25). Write
commit rules as "nothing lands on main before PASS; checkpoint commits on the
package branch are allowed".

Ask GPT for a review each time a piece is finished, and once more on the whole before the first evaluation
(see "GPT reviews along the way").

Before the FIRST evaluation, have the builder do a strict self-read: every
criterion's exact words against its own evidence, clause by clause ("each",
"every", "afterwards"), fixing anything that passes only on a generous
reading, and every doc claim re-checked against the tree. Fresh evaluators
grade afresh and read more strictly each round, so items passed in round 1
fail in round 3. WP14 of everything-works-together (2026-09-26) spent all 4
rounds this way and blocked at 26/28 on a harness cleanup clause and a bug
entry claiming a fix the code did not have. Also: a harness's own "nothing
left behind" line must re-check the world (list the folder), never its own
bookkeeping list of what it made. A doc claim about code *outside* the
package ("WP2's harness still does X", "readers default Y") is the easiest to
write from memory and the hardest to see as wrong: open that file before
writing the sentence. WP7 (2026-09-28) spent rounds 3 and 4 on exactly two
such sentences after everything else passed.
A criterion graded by a seeded sample the evaluator names ("10 models by a random draw") is
graded on a new sample every round, so the builder's own passing draw proves little: sweep the
whole population with a check independent of the code under test (raw source, not the parser's
own normalisation) before the first evaluation. dynamic-model-tuner P4 (2026-10-08) failed rounds
2 and 3 on two different parser faults that each round's fresh draw happened to hit. Likewise a
harness's own clip, clamp or "events present" check passing must be shown to fail on the defect
it guards (a mutant or a planted case), or it may be passing for the wrong reason.

## Phase 4: Evaluate (independent agent)

Spawn the `objective-evaluator` agent (Agent tool, subagent_type
`objective-evaluator`, run_in_background false) with a prompt containing ONLY:

- the absolute path to punchlist.md
- the project root path
- any run instructions it needs (e.g. dev server URL, test command)
- the line "Do not open plan.md, gpt-review.md, gpt-status.md or progress.md"
- its own named scratch subfolder (builder, each evaluator round and the
  proof agent each get a different one; a shared scratchpad let an evaluator
  overwrite a builder file, everything-works-together WP9, 2026-09-25)

Do NOT include a summary of the work you did or any claim that items pass;
the evaluator must grade from evidence, not from your word. It verifies the
contract hash first, then returns a per-item verdict table (PASS / FAIL /
NEEDS_HUMAN) and appends it to the Evaluation log.

- **HASH_MISMATCH**: the contract changed after approval. Stop immediately
  and report to the user; this is never fixed by re-stamping.
- **Any FAIL**: fix the failed WORK items (never the contract), have GPT
  review the fix, re-spawn the evaluator. Max 4 loops (mirrors MAX_ITERATIONS in Workspace .env; keep in lockstep), then stop and report the failing items to the user
  with the evaluator's evidence. Run Phase 5 anyway so the failure report
  carries evidence.
  Fix each FAIL as a defect CLASS, not a site: brief the fixer to sweep every
  sibling (all tools, all docs) for the same defect and list extra instances.
  The evaluator probes deeper each round, so site-only fixes just move the
  failure to the next round (WP1 of everything-works-together, 2026-09-24:
  SSPP's partial-PASS and silent-refusal fixed in round 1 resurfaced in IDV,
  SAPP and PSAS in round 2, spending a loop).
  An intermittent FAIL is not fixed because the next few runs pass: prove the
  mechanism with a throwaway spike that makes it happen on demand, then fix
  that, and only then write "fixed" in a bug log. Evaluators run a check
  several times on a shared, loaded machine; WP7's T18 passed the builder's
  runs twice after a guessed fix and failed the evaluator's in two rounds.
- **NEEDS_HUMAN items do not block.** They are excluded from the PASS/FAIL
  gate and surfaced in the receipt as an explicit checklist for the user, with
  the exact manual check each one needs.
- **All gradeable items PASS**: proceed to Phase 5.

## Phase 5: Proof (independent agent)

Spawn the `objective-proof` agent with: punchlist.md path, project root, and
the slug. It collects evidence per punch item (screenshots via Playwright or
PowerShell screen capture, command outputs, file listings) into `C:/Automation/Claude/proof/<slug>/`
with an `INDEX.md` mapping each punch item to its proof file.

Run this phase after a final FAIL too (4 loops exhausted): the same evidence
that would prove success is what the user needs to judge the failure. INDEX.md
marks the run outcome either way.

## Receipt

Final message to the user, explicit counts always:

- "X of Y punch items PASS" (and which failed, if any)
- NEEDS_HUMAN checklist: each item with the exact manual check the user must do
- Path to punchlist.md and to `C:/Automation/Claude/proof/<slug>/`
- Time: what you estimated, what it took, and why if they differ much
- Evaluation loop count (e.g. "passed on evaluation round 2")
- GPT reviews: how many, how many faults were real, anything still disagreed, any review skipped and why

If any Phase was skipped or degraded, say so explicitly. Never claim done
without an evaluator PASS on record.

**Print this receipt in the terminal** in every run (attended or unattended).

(Slack push is not configured on this machine. Skip it and
report in the terminal instead.)

## Phase 6: Lessons (self-healing, same turn)

After the receipt, one quick pass, then stop:

1. Any punch item that failed on round 1 for a SYSTEMIC reason (wrong
   interpreter, OAuth rot, TCC, a verify step that passed for the wrong
   reason, a red-team miss) gets recorded per the Self-Healing rule: extend
   the matching canonical lab-notes rule, or fix the script/skill directly.
   A failure specific to this objective's code is not a lesson; a failure
   the NEXT /objective run would also hit is.
2. If the lesson is about THIS skill (a phase that misfired, a gap in the
   red-team prompt, an access-audit blind spot), edit this SKILL.md or the
   agent files now.
3. Append one line per lesson to the punch list's `## Lessons` section
   (even if the lesson also went to lab-notes), so the objective dir is
   self-contained.
4. Set progress.md to `State: finished: <counts>`. Nothing may be left to do after this line is written.
