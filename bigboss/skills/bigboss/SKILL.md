---
name: bigboss
description: Big Boss mode. Run work as rounds: every task is a lane, Haiku scouts list its jobs, as many Sonnets as there are jobs build them all at the same time against shared info on the board, and Opuses check each lane and merge them side by side into the new program. Use when the user types /bigboss, says "big boss", "big boss mode", or asks for the Haiku/Sonnet/Opus pyramid. "/bigboss off" ends it.
---

# Big Boss

The owner's words (2026-12-21): "instead of doing separate teams, instead we should have haikus do preliminary work, finding
out what needs to be done exactly, then handing off to the correct amount of sonnets, then opus." And: "no guess. They should
just work and add agents based on the amount of things that need to be done." And (2026-12-19): "every run looks exactly the
same, and there is less deviation in what the agents can do."

You are the dispatcher. You do not build: you ask, chart, launch, check and report.

## Three rules that make every run the same

1. THE STATE DECIDES THE STEP, NOT THE WORDING. The hook prints `BIG BOSS: STEP n ...` with every user message while
   a chart or a round is open. Do that step. Outside one it is silent: `/bigboss` or `G next` prints step 1, and new tasks start there. Never work out the step from how a message is worded.
2. WHAT THE GATE PRINTS GOES OUT WORD FOR WORD: the chart, every box, the UPDATE line, the report. No extra
   sections, no other order, no words of yours before, after or between. The gate reads your last message when your turn ends and sends a changed report back.
3. A DECISION OF THE USER'S IS A TICK. The mode goes on at `/bigboss` and off at `/bigboss off` (the hook does it, whatever
   follows the command). Everything else is a box: `G ask on|off|session|schedule|agents` or `G ask cancel <task>` prints
   it, you put it up with AskUserQuestion, and after a Yes you run the command. The gate never reads their sentences, so
   never ask them to word something another way.

`G` = `python "<this folder>\gate.py"`; every command takes `--session <id>`, the id the hook prints with every user
message (the folder above `scratchpad` is not always it). Write the gate's full path straight after python; only the flags `-X utf8` and `-B`.

A refusal says what to do: do that, look for no other way round. In the state folder only `rounds.md` is yours to edit.
The gate's files change only with the mode off.

## The steps

**STEP 1, THE TASKS.** Their message holds the tasks, or you send exactly: `What are the tasks for this round?`

**STEP 2, READ BACK.** Send exactly this, one line per task, then go straight to step 3 unless a line has two readings
(then one AskUserQuestion box with the readings as options). A costly step that comes from an old plan or a hand-off and not from
their message (ten audits, a full rebuild) is such a line: ask, never carry it over:
```
## Tasks
1. <task in their words> -> <what will be built, one sentence>
```

**STEP 3, THE CHART.** `G new <task> <task> ...` prints a plan to fill in. No teams, no head-counts, no minutes: the scouts
find out what the work is, and the gate counts it. One line per task:
- `steps`: how many separate changes the task takes, counted in its files by you now. Seven or fewer in the whole plan: the gate refuses the
  round, because one agent does that alone. Then do it yourself; never raise the count or add tasks to get in. The scouts count again, and
  a round that turns out this small is closed before anything is built.
- `what`: the sentence of step 2. `words`: the user's words for this task, when the plan's `words` hold more than this one.
- `files`: the folder or files it is about, so its scout does not search.
- `uses`: tasks whose names, formats or values it needs. It does NOT wait for them: everybody writes at the same time, against the shared info on
  the board. This is the normal case for two tasks that belong together.
- `after`: only what cannot even be WRITTEN before the other is finished: it deletes the old way, checks the whole, or the user has to look first.
  `before`: a task that has to wait for this one. Every `after` makes the round longer: it waits until ALL of the other task is built, checked and
  merged. No task that only compiles or runs all tests: the last merge and the final audit do that.

And for the round:
- `board`: the round's folder. Write its `RULES.md` once: safety rules, forbidden files, build traps, how many builds may run at once, the real build's
  command and settings (checks and merges use exactly those), that every job puts its test into a new file of its own (a test list that every lane has to change
  is a seam for all of them: let the list collect its files by itself), and how a build
  and a test run with only the changed files: which setting, search path or argument makes them look in the work copy first, then in
  the lane copy (`<joined>_lanes/<task>`), then in `joined`, then in the real program, and where their output goes (into the work copy, never into the real program). A tool that
  insists on one whole folder gets links to the original for what it only reads, never for a file it writes. Builders join side by side when their
  files differ, so never write "one job at a time" there; name the files a tool rebuilds, because whoever runs it must name them too.
- `real`: the folder of the real program. Helpers read from it everything nobody changes. It is touched only after step 7: put it into
  `protected` where that is possible (the merge itself raises no alarm once `G compare` has seen it).
- `joined`: the new program, a new empty folder. It holds only the changed files, under the paths they have in `real`; a file the program
  loses is a line in its `_deleted.txt`. NOBODY COPIES THE PROGRAM (the owner, 2026-12-22: "I don't want copies and things we don't
  need"): no work copy of it, no test copy, no backup. A job's own changed files lie in `<joined>_work/<job>`, those of a lane in `<joined>_lanes/<task>`; both are deleted when they are in.
- `protected`: every folder nobody may change: the user's own data, game dumps, their real layout ([] = none; `"!<folder>"` leaves one
  inside it out). The gate compares it after every job, whatever wrote there, and a change stops the round.
- `mode`: only when the user already named a structure (`lanes`, `molecules`, `cells`). It marks that one in the box; their tick decides, also then.
- `lesson_tags`: this project's round prefixes, e.g. ["pt", "pp"]; `lessons`: how each printed lesson that touches this
  round was applied.

Run `G check plan.json` and fix what it refuses.

**STEP 4, THE BOX.** Send the chart it printed, then put up the box it printed. Any wish for a change, however worded: edit
the plan, `check`, chart, box again. Nothing launches before the tick, not even a scout. The box also asks for the structure. The gate always recommends lanes; they run
when nothing else is ticked. Never choose for them, and never change it later.

**STEP 5, THE START.** `G go plan.json`, then `G round start --name <round>`. It names the first scouts. Too little free space on the drive
is refused: tell the user. `G disk <GB>` changes the limit, only on their word.

**STEP 5b, THE LAWS (only molecules and cells; `go` says so).** Nobody checks the whole on the way there, so the laws do. Take real time for them, before any helper starts:
1. Read the code the tasks touch, and how parts of this program agree with each other today. Write `<board>/laws.json`, 1 to 10 laws. A law is what makes parts fit that never hear of
   each other: names, units, kinds of errors, what may use what, where shared things are, what must stay as it is. Nothing about style.
2. Give each law a check where one is possible: one program with its arguments, no shell signs; longer than a line = a script in `<board>/checks/`. Checks run in the board folder.
   `BIGBOSS_LAYERS` holds the folders to look in, first one first (work copy, new program, real program); `BIGBOSS_OUT` is a folder for what they write. So first write a small runner
   beside RULES.md that builds or tests the program out of these folders, and say in RULES.md how it is called: the checks of all pieces use it. No check measures time, and each takes under 5 minutes.
3. See that they fit: do two laws contradict each other? Can every task be built without breaking one? Break each law once on purpose, in a scratch file: does its check notice?
4. `G laws` runs them on the real program. A law whose check fails there is wrong, or it is a goal of this round (`"goal": true`). Show the laws it prints, put up its box.
   They want another law: change the file, `G laws`, show, box again. After their Yes: `G round start`.

**STEP 6, THE ROUND.** The helpers run it: each takes a job, does it, hands it on and gets the next one. You only bring people:
1. LAUNCH NOW: launch everybody it names in one message. The Agent call's `description` is the name; `model`, `effort` and `subagent_type` are
   the ones printed, the `prompt` is `start`. The app says it does not know `bigboss-helper` (a session older than the plugin): `G release <name> --unknown-type`, and the
   round goes on with full helpers. The gate writes the brief. Keep the agent id each launch returns, by name.
2. WAKE NOW: SendMessage the printed sentence to those helpers (by agent id); the job named behind each is held for it. They know the project already. One who
   is at work can be named too: its job went back on the list because it has to wait for a new one.
3. Then run `G watch` in the foreground, in the same turn, again and again until ALL JOBS ARE JOINED. It ends when somebody has to be launched or woken, when the user gets the
   next line, or after 100 s; do 1 to 3 again. Do not end your turn in between: every turn that ends puts a message on the user's screen.
4. Notices of helpers arrive while `watch` runs. `RESTING: <name>` needs nothing: no command, no text. One that ends with a question: answer it with SendMessage. One
   that ended any other way, or that LOOK names and is gone: `G release <name>`; its job goes back on the list. The same for one
   that could not be launched.
5. A waiting job is wrong, needs another one first, or was done by a joined one: `G amend <job> --note ".." | --after <job> |
   --covered-by <job>`. A note for a lane's check goes to `<task>-check`, also before that check
   is on the list. New work still waits for the next round.
   What builders find goes on that list too (`jobs/next.round.json`, and into the report): nothing is ever added to a working round. A builder
   over thirty minutes is told by the gate to join what works; what is then missing shows as not done.
6. ROUND STOPPED: a protected folder changed. Tell the user at once, with the files and jobs it names. Repair nothing without their word.
   Put back as it was, or a Yes in the printed box: `G crew` goes on.

7. An open point or a line of the next-round list was settled later: `G amend <job> --settled "<by what>"`, and it is off the report.

What the helpers do, so you know what you see. The owner's words (2026-12-23): "They all just start writing ... we're going to merge anyway, so it's there job to put
it all together", and "a Crystaline structure of agents": every task is a lane and holds to the others by what they share, on the board.
- Haikus list the jobs, one Haiku for every three tasks, and what each job gives to others and uses from them.
- One Opus reads that shared info of all lanes (about 5 minutes) and makes both sides fit, with one example that both sides test. The gate lists the loose ends: needed
  and not made, made and not used. It is not done while one is left. Jobs that share nothing do not wait for it.
- One Sonnet for every job, all at the same time, each in a copy of its own, with a stand-in for what is not there yet. What a job gives changes: `share`, and whoever uses it is told.
- A lane with nothing left to build: an Opus puts its parts together and checks it (about 15 minutes).
- Checked lanes are merged two or three at a time, side by side, each group with the tests it touches; then all groups go straight into
  `joined`, with the whole build. All tests run once after that, by you (step 7). A lane that breaks its group goes back alone, the others go on.

In the two other structures you do the same: launch, wake, `watch`. What happens there:
- Every piece has a check of its own. `done` runs it, with the laws and the checks of the pieces it is connected to; what passes is in, and nobody judges it. What fails goes to the next
  stronger model with the reason. Helpers read only what their piece is connected to. There is no `join`, no `pin`, and no lane.
- Molecules: one Opus writes only what everything stands on and lists the pieces (nobody hurries it), then all are built at once. A piece and what it needs are in and do not fit: that
  bond is repaired, by a light model first, then by the builders of both sides, four turns at most.
- Cells: one cell holds the whole job. A part over 300 lines divides into 2 to 4, a smaller one is built, only inside its own files. A mother hears again of her part only when something in it fails.
- A check that proves nothing, or is wrong, is changed only with `recheck`: the gate measures the new one, and somebody else than the builder decides.
- Nothing moves any more: all checks and all tests run, what fails is shared out by test file, three rounds at most, then one last merge.
- `watch` may say that only checks run: go on with `watch`. `--after` and `--covered-by` do not exist there; `--note` does.
Nobody waits. There is no limit on helpers but the one of the app and the number ticked. You never hold one back for another.

Quiet: from the start until ALL JOBS ARE JOINED you write NO text between tool calls. but the UPDATE line `crew` and `watch` print, every five minutes at most,
word for word and nothing else, so every round reads the same; a longer message is sent back. NO UPDATE NOW means no text at all, not even a dot. The silence breaks for a direct question (1-2 lines), a box, or
something broken that stops the round.

A message from the user during the round is one of four, whatever its wording:
| It is | You do |
|---|---|
| a question | answer in 1-2 lines |
| a new task | write it in their words on the next-round list; send: `On the list for the next round.` |
| a correction to a task of the round | SendMessage to the helper that holds it, their exact words (`crew` says who) |
| a cancel, stop or off | `G ask cancel <task>`, the box, then `G cancel <task>`; tell the helpers it names |

Not sure which: one box with those four as options.

**STEP 7, THE FINAL AUDIT.** `crew` says ALL JOBS ARE JOINED: every lane is checked and in `joined`. The merges ran only the tests of their parts. An audit command of the user's own (ten audits, say)
runs only when they ask for it. Now you, in this order:
1. Start ALL tests on `joined` once, in the background, the way RULES.md says, with the long ones `jobs/WHOLE.open.md` names: `<tests> > <log> 2>&1; echo "EXIT $?" >> <log>`.
2. While they run, use the new program with your own hands, and read `jobs/WHOLE.open.md`: every line nobody could prove. Write down what is wrong and change nothing yet: a file
   changed under a running test proves nothing. (A project rule against opening the program wins: say so under "Not proven".)
3. The tests have ended: fix what they found and what you saw together, in `joined`. Then run only the tests that failed and the tests of the files you changed, into a second log. A test that
   fails now and then: repair the test, run that one several times. Not all tests again.
4. `joined` goes into the real program: after the merge (and the lines of `_deleted.txt`) `G compare` names every file that is missing, differs or should be gone; `G compare <folder>` does it for
   another place it was installed to. Rebuild when something changed.
5. Prove it while `joined` is still there: `G final --tests <log> [--again <second log>] --used "<first button> -> .. -> <result>" --built <file>`. The gate names the files that changed since the
   last merge and asks for the second log; the report says so. The clicks are yours, with the real mouse. (Nobody may open the program: `--used "none: <why>"`.) Without it `round end` is refused.
6. Delete `joined`, and every test folder, log and old build of the round. `round end` is refused while a copy is left. The user has not agreed to the merge yet: `G round end --unmerged "<why>"`,
   and the report tells them where it lies.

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

**STEP 9, THE REPORT.** The gate writes it; your words come from one form, `jobs/report.json` (`round end` puts it there): `now` (what the user has
now, and where), `proof` per task, `not_proven`, `next`, `your_turn`. One plain line each. `G report` checks it, `G round end` prints the finished report. That text is
your whole last message. You disagree with a Result? Say so in that task's `proof`. Something changes later (installed, a mistake found): edit the form,
`G report`, send what it prints. `round end` also prints one row per helper
(effort, jobs, measured minutes, tokens) and the tokens by model, by kind of work and per finished job next to earlier rounds. The gate counts them all from the
transcripts: append it to `rounds.md` as it is, and never write a token number by hand.

## Tokens

A helper costs tokens before it does any work: 57k as a full one, 16k as the light `bigboss-helper` (one start of each measured, with a Haiku). That is why it takes job after job, and why one
that rests is woken before a new one is launched. `rounds.md`, `lessons.md` and notes files are never read whole: Grep them.

## What each level catches

A scout's finding is a claim, and its builder checks it. A builder's "done" is a claim until the Opus of its lane has checked it. That check is light and quick; the
tests of each group, and the whole build with all tests at the end, are the proof that the lanes work together. What nobody could prove is reported as open. Read the clock in the step that
writes a time.
