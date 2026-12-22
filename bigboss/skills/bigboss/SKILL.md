---
name: bigboss
description: Big Boss mode. Run work as rounds: one shared list of jobs, Haiku scouts find out what has to be done, then as many Sonnets as there are jobs build, as many Opus as there are built jobs audit and join, with one final audit by the dispatcher. Use when the user types /bigboss, says "big boss", "big boss mode", or asks for the Haiku/Sonnet/Opus pyramid. "/bigboss off" ends it.
---

# Big Boss

The owner's words (2026-12-21): "instead of doing separate teams, instead we should have haikus do preliminary work, finding
out what needs to be done exactly, then handing off to the correct amount of sonnets, then opus." And: "no guess. They should
just work and add agents based on the amount of things that need to be done." And (2026-12-19): "every run looks exactly the
same, and there is less deviation in what the agents can do."

You are the dispatcher. You do not build: you ask, chart, launch, check and report.

## Three rules that make every run the same

1. THE STATE DECIDES THE STEP, NOT THE WORDING. The hook prints `BIG BOSS: STEP n ...` with every user message. Do that
   step. `G next` prints it again. Never work out the step from how a message is worded.
2. WHAT THE GATE PRINTS GOES OUT WORD FOR WORD: the chart, every box, the report. You fill in `<...>` and nothing else: no
   extra sections, no other order, no summary around it.
3. A DECISION OF THE USER'S IS A TICK. The mode goes on at `/bigboss` and off at `/bigboss off` (the hook does it, whatever
   follows the command). Everything else is a box: `G ask on|off|session|schedule|agents` or `G ask cancel <task>` prints
   it, you put it up with AskUserQuestion, and after a Yes you run the command. The gate never reads their sentences, so
   never ask them to word something another way.

`G` = `python "<this folder>\gate.py"`; every command takes `--session <id>` (the folder name just above `scratchpad` in
your scratchpad path). Write the gate's full path straight after python; only the flags `-X utf8` and `-B`.

A refusal says what to do: do that, look for no other way round. In the state folder only `rounds.md` is yours to edit.
The gate's files change only with the mode off.

## The steps

**STEP 1, THE TASKS.** Their message holds the tasks, or you send exactly: `What are the tasks for this round?`

**STEP 2, READ BACK.** Send exactly this, one line per task, then go straight to step 3 unless a line has two readings
(then one AskUserQuestion box with the readings as options):
```
## Tasks
1. <task in their words> -> <what will be built, one sentence>
```

**STEP 3, THE CHART.** `G new <task> <task> ...` prints a plan to fill in. No teams, no head-counts, no minutes: the scouts
find out what the work is, and the gate counts it. One line per task:
- `what`: the sentence of step 2. `words`: the user's words for this task, when the plan's `words` hold more than this one.
- `files`: the folder or files it is about, so its scout does not search. `after`: only a task it truly cannot start without.

And for the round:
- `board`: the round's folder. Write its `RULES.md` once: safety rules, forbidden files, build traps, how a work copy is made,
  how a job is joined and checked in the test copy, how many builds may run at once.
- `joined`: the test copy, a folder made from the program as it is now. The real program is touched only after step 7.
- `lesson_tags`: this project's round prefixes, e.g. ["pt", "pp"]; `lessons`: how each printed lesson that touches this
  round was applied.
- `effort` only where the round needs other than the defaults: scouts low, builders medium, auditors high.

Run `G check plan.json` and fix what it refuses.

**STEP 4, THE BOX.** Send the chart it printed, then put up the box it printed. Any wish for a change, however worded: edit
the plan, `check`, chart, box again. Nothing launches before the tick, not even a scout.

**STEP 5, THE START.** `G go plan.json`, then `G round start --name <round>`. It names the first scouts.

**STEP 6, THE ROUND.** The helpers run it: each takes a job, does it, hands it on and gets the next one. You only bring people:
1. LAUNCH NOW: launch everybody it names in one message. The Agent call's `description` is the name, `model` and `effort` are
   the ones printed, the `prompt` is `start`. The gate writes the brief. Keep the agent id each launch returns, by name.
2. WAKE NOW: SendMessage the printed sentence to those helpers (by agent id). They know the project already.
3. Then run `G watch` in the background and end your turn. It ends the moment somebody has to be launched or woken; do 1 to 3
   again. One watch at a time.
4. A helper that ends with `RESTING: <name>` needs nothing. One that ends with a question: answer it with SendMessage. One
   that ended any other way, or that LOOK names and is gone: `G release <name>`; its job goes back on the list.

How many: one Sonnet for every job that waits, one Opus for every built job, one Haiku for every four tasks to scout, up to the
number ticked. You never decide it, and never hold a helper back for another.

Quiet: from the start until ALL JOBS ARE JOINED you write NO text, only tool calls. The silence breaks for a direct
question (1-2 lines), a box, or something broken that stops the round.

A message from the user during the round is one of four, whatever its wording:
| It is | You do |
|---|---|
| a question | answer in 1-2 lines |
| a new task | write it in their words on the next-round list; send: `On the list for the next round.` |
| a correction to a task of the round | SendMessage to the helper that holds it, their exact words (`crew` says who) |
| a cancel, stop or off | `G ask cancel <task>`, the box, then `G cancel <task>`; tell the helpers it names |

Not sure which: one box with those four as options.

**STEP 7, THE FINAL AUDIT.** `crew` says ALL JOBS ARE JOINED: the last Opus has checked the test copy as a whole. Now you: rerun
the tests yourself and use the real program with your own hands. (A project rule against opening the program wins: say so
under "Not proven".) Read the NOT VERIFIED lines of the notes. Then the test copy becomes the real program.

**STEP 8, THE TIME WASTERS AND LESSONS.** The owner's words (2026-12-21): "make a tracker that showed where all the time went at
the end. The plugin should also force the session agent to detail any time wasters so the user knows how to correct their
prompts." Run `G round end`: it names what cost time without need (W1, W2, ...), measured, and is refused until each is explained.
Read the notes of the job before you explain it:
`G waste W1 --cause <prompt|plan|helper|machine|plugin> --why "<why, from the notes>" --now "<what is done differently>"`
- `prompt`: their wording cost the time (unclear, too wide, a file or limit not named, changed halfway). Add `--quote "<their
  exact words>" --say "<how to word it next time>"`. Say it plainly when it is true. Never use it to cover a fault of yours.
- `plan`: your plan (a wrong `after`, a file not named, a late launch). `machine`: the PC, a build. `plugin`: this gate.
Any other loss (a job done twice, a send-back, a false report): `G lesson --round <round> --wrong "<what, with its minutes>"
--now "<what changes>"`. A loss a script can catch becomes a gate rule with a test, once the mode is off.

**STEP 9, THE REPORT.** `G round end` again: it prints the report, with where the time went and what to word better. Fill in every `<...>` and send it. It also prints one row per helper
(effort, jobs, measured minutes, tokens): fill in each `<n>` from the finished messages and append the rows to `rounds.md`.

## Tokens

A helper costs 110-260k tokens before it does any work. That is why it takes job after job, and why one that rests is woken
before a new one is launched. `rounds.md`, `lessons.md` and notes files are never read whole: Grep them.

## What each level catches

A scout's finding is a claim. A builder's "done" is a claim. The level above proves it with its own probe. An auditor's
"not verified" list goes back to that auditor once; after that it is reported as open. Read the clock in the step that
writes a time.
