# Big Boss (Claude Code plugin)

Big Boss mode runs work as rounds. Every task is a lane, and everybody stays in theirs. Haikus list the jobs, as many Sonnets as there are
jobs build them, all at the same time, and Opuses check the lanes and merge them side by side into the new program. The main session is the manager: it launches who is needed and reports.

A gate (a hook) stands between the main session and its helpers. With the mode on it refuses any helper launch that is
not part of a round you ticked Start for, and it refuses the usual ways around the chart.

## Nobody waits, nobody guesses

**The number of helpers follows the work.** Before a scout has looked, nobody knows how much there is to do. So the plan holds
only your tasks: no teams, no head-counts, no minutes.

- A scout (one for three tasks) cuts each task into jobs, quickly. A task that is already done is only checked.
- The scouts also write down what the jobs share: names, formats, units, values. One Opus reads all of it in a few minutes and makes both sides fit,
  with an example that both sides test. The gate lists what is needed and not made, or made and not used, and that has to be settled before anybody builds on it.
- Then everybody writes at the same time, against that shared info and not against finished code, with a stand-in for what is not there yet. When what a job gives
  changes, the gate tells whoever builds on it. Only a job that can't be written before another is finished waits (deleting an old version, for example).
- The gate counts the jobs that are free and says how many builders to add. The only limits are the app's own, your PC's memory, and the number you ticked.
- Every builder works in a copy of its own and joins its tested job into the copy of its lane. Whoever finishes gets the next job of the lane at once.
- A builder that truly can't go on without an unfinished job doesn't wait either: it joins what works, puts the rest back on the list and ends. Whoever finishes the other job goes on with it.
- When a lane is built, an Opus puts its parts together and checks it, light and quick.
- Checked lanes are merged in groups of two or three, side by side, each with the tests it touches. Then all groups go straight
  into the new program, with the whole build. All tests run once after that, while the main session tries the program; after a fix only what failed and the tests of the changed files run again.
  A lane that breaks its group goes back alone to be repaired; the others go on.
- A merge is refused without a finished test log, and when lines of any lane got lost.
- A task that comes after another starts when all of that one is in the new program. The job most others wait for goes first.
- Nobody copies your program. The copies hold only the files that change, the rest is read from the original. They are deleted as soon as they are in,
  and a round can't end while one is left.
- Nothing is added to a working round. What a builder finds on the way is written down for the next round and shown in the report.
- A builder who is thirty minutes into a job is told to join what works; a check is told to finish after fifteen.
- Minutes are measured per job, never estimated by anyone. The time left is worked out from the measured ones.

## Three structures

The start box also asks which structure the helpers work in. Lanes run when you tick nothing else. The gate always recommends lanes. Molecules and cells are experiments: in the biggest real test they were slower and dearer than a plain team, the nearest thing to lanes that was tested. It never switches by itself.

| Structure | How it works |
|---|---|
| Lanes | As above: every task is a lane, an Opus checks it, lanes are merged. |
| Molecules | One Opus writes what everything stands on and lists the pieces. All are built at once, and join as soon as they fit. A joint that doesn't fit is repaired by both sides. |
| Cells | One cell holds the whole job. A part over 300 lines divides, a smaller one is built, only inside its own files. |

The box shows the measured time and cost, and the chart says what the advice rests on.
Both stand in one block at the top of `gate.py` (THE STRUCTURES). Tasks that have to wait for another one only work in lanes.

In molecules and cells no boss decides what gets in. Checks do:

- Before anybody starts, the main session writes up to ten laws for this job (names, units, what must stay as it is), tests them on your program and shows them to you. The helpers start after your Yes.
- Every piece has a check, a command that passes only when the piece works. The gate runs it, with the laws and the checks of the pieces around it. A check that also passes without the piece doesn't count.
- What fails goes to a stronger model with the reason, never back to the same helper. A helper that says its check is wrong doesn't decide that: another one does.
- Helpers hear only from the pieces they are connected to.
- At the end all tests run. What fails is shared out by test file among up to four helpers, and one last merge builds and tests the whole.

## Known weaknesses

**The agent may still deviate slightly.** The gate reads words and file paths. It is a guard against drift, not a lock.

It cannot see:

- a script or a wildcard that hides a folder's name,
- clicks on the screen,
- which chart the agent actually showed you,
- whether a helper's notes are true (the next level proves them), or whether it really joined its job,
- whether the lessons and the reasons for lost time it wrote down are true (the minutes are measured, the reasons are not).

It can also refuse an honest command now and then, because a word in it looked like a way around. When that happens
the agent should tell you and word the command another way.

So read the chart before you tick Start, and read the report at the end. The gate makes the method hard to skip by
accident. It does not make the agent trustworthy.

## Needs

- Claude Code with plugin support.
- Python 3.10 or newer, as `python3`, `python` or `py`. No packages.
- A `sh` on the search path. Mac and Linux have one. On Windows, Git for Windows brings it.

If no Python is found, every watched tool call is refused with a message that says so.

## Install

```
claude plugin marketplace add SlappySilver/bigboss
claude plugin install bigboss@bigboss-local
```

Start a new session and type `/bigboss`. If another command has that name, type `/bigboss:bigboss`.

- A message that starts with `/bigboss` switches the mode on for that session, whatever follows it.
- A message that starts with `/bigboss off` switches it off, whatever follows it.

Do not install it twice (as a plugin and by hand in `~/.claude/settings.json`): the gate would run twice on every call.

## Every run looks the same

The gate does not read your sentences. It knows the two commands above, and ticks in boxes. So your wording cannot break
it, and it cannot change the steps:

- With each message of yours the gate tells the agent which step comes now, from the state of the round.
- The chart, every box and the report are printed by the gate and go out word for word.
- The gate writes every helper's brief, the same for each of its level.

## What a round looks like

1. The agent takes your tasks and reads each one back in one line.
2. It shows the chart, five lines: the tasks and what waits, the helpers, the recommended structure, the measured times.
3. A box comes up: start or change the chart, how much memory, how many helpers at once, which structure. Nothing starts before your tick.
4. Scouts cut the tasks into jobs. Builders are added while the scouts still look.
5. Each lane is checked by an Opus as soon as it is built; checked lanes are merged side by side.
6. The main session tries the new program, puts it into the real one, explains every time waster the gate measured, and sends the report.

## Commands

You type `/bigboss` and `/bigboss off`. Everything else that is yours to decide (a cancel, a separate session, a
scheduled job) is a Yes/No box.

What the agent runs for you (`python gate.py <command>`):

| Command | What it does |
|---|---|
| `next` | Prints the step that comes now. |
| `new <task> <task> ...` | Prints a plan to fill in. |
| `check plan.json` | Checks the plan, prints the chart and the box. Seven changes or fewer in all: refused, one agent does that alone. |
| `go plan.json` | Reads your ticks and opens that round. |
| `laws` | Molecules and cells: tests the laws of the round on the real program and prints them with their box. |
| `round start --name <round>` | Locks the round. No new task goes in until it ends. |
| `crew` | Says who to launch or wake now, by the count of jobs that wait. |
| `watch` | The same, but it waits until somebody is needed or the next line to you is due. |
| `release <helper>` | Puts the job of a helper that is gone back on the list. `--unknown-type`: the app does not know the light helper yet, use full ones. |
| `amend <job> --note / --after / --covered-by / --settled` | Corrects a job nobody has begun, or takes an open point off the report that a later job settled. |
| `compare [<folder>]` | After the merge: every changed file the real program does not hold yet, and files that should be gone. |
| `report` | Takes the agent's own words for the report from one form and prints the report, the same shape every round. |
| `final --tests <log> [--again <log>] --used "..." --built <file>` | The proof of the final audit: one run of all tests, and after a fix a second log of what failed and the tests of the changed files. The report names those files. `round end` is refused without it. |
| `disk <GB>` | A round starts only with this much free disk space (10 GB until you set it). The report shows what the round's copies took and left. |
| `ask cancel <task>` / `cancel <task>` | Prints the box / cancels after your Yes. What was built of that task is not merged; is it in the new program already, the gate says so. |
| `ask on`, `off`, `session`, `schedule`, `agents`, `protected` | Prints the box for that decision. |
| `waste <W1> --cause ... --why "..." --now "..."` | Explains one time waster the gate measured. |
| `lesson --round <name> --wrong "..." --now "..."` | Writes down what went wrong and what changes. |
| `round end` | Ends the round, once its time wasters are explained and its lessons written, and prints the report. |
| `take`, `join`, `done`, `bring` | What the helpers run: get a job, their turn at files of the lane copy, hand the job on, put checked lanes into their group or the new program. |
| `share`, `wait`, `heavy`, `claim`, `pin` | What the helpers run: say what a job gives to others, wait for a test log to end, wait for free memory before something big, reserve a shared number, leave a note for the lane. |
| `recheck` | Molecules and cells, by a helper: asks for another check of its piece. |
| `python test_gate.py`, `python test_modes.py` | Prove the gate's rules in a temp folder; the second one those of molecules and cells. |

## Model versions

A plan names only the level (haiku, sonnet, opus). Claude Code picks the version. To choose it yourself, put this in the
`env` part of `~/.claude/settings.json` and start a new session.

```json
"ANTHROPIC_DEFAULT_OPUS_MODEL": "claude-opus-5-6",
"ANTHROPIC_DEFAULT_SONNET_MODEL": "claude-sonnet-5-6"
```

## Speed

- Helpers are added by count, per lane: one Sonnet per free job, one Haiku per three tasks, one Opus per lane. The app itself runs 64 at once unless
  `CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS` says otherwise.
- A round takes as long as its longest chain of jobs, however many helpers there are.
- Every helper runs at medium effort. `round end` prints a row per helper for the ledger, so you can judge them.
- A fixed sleep of 30 seconds or more is refused in a round. Every helper is told to make slow commands finish sooner, and told
  again after a command over a minute (once a minute at most). This starts the gate once more per shell command: about 0.1 s
  on the author's PC.

## See the structure

`python viewer/viewer.py` opens a page in your browser that shows the round as a 3D structure while it runs: jobs around their lane, lanes around the program, the files and the work that tie lanes
together, and the merges. Drag to turn, click a thing to read about it, `Play` to see the round grow from its start. It only reads, and it runs on your computer only.

## Where the time went

The report at the end of a round shows:

- a table of the minutes that held up the end: scouting, agreeing on the shared info, building, checking the lanes, merging, waiting for a helper, waiting for a turn at a shared
  file, the final audit. The rows add up to the whole round.
- the longest chain of jobs, and the minutes per level.
- the time wasters: long waits, a job that took more than twice as long as the others, commands over 15 seconds, work that was
  cancelled or already done. The gate measures them, and the round cannot end until the agent has explained the six biggest.
- the seams: how many tasks were sent back, how many things did not fit together and when that was found, loose ends, and files that too many tasks share.
- your prompts: the words of yours that cost time, and how to say it better. The gate checks that you really wrote them.

Commands that run in the background are not timed. For this the gate keeps your messages of the round in its state folder on
your PC, until the next round starts.

## Token use

Helpers start as `bigboss-helper`, a light kind without the app's add-on tools: 16k tokens at the start instead of 57k (one start of each measured, with a Haiku). A job that needs an
add-on tool gets a full helper. Each takes job after job of its lane, one that rests is woken before a new one is launched, shared rules live in one RULES.md per
round, and only the lessons that match the plan's `lesson_tags` are printed (rules only).
More helpers at once finish sooner and cost more: the number you tick is that choice.

`round end` counts the tokens itself, from the transcripts Claude Code keeps on your PC: every message once, between your go and the end, the main session and re-reading
included. The report shows the total and its list price in one line. The rows for `rounds.md` split it by model, by scouting, building, checking, merging and leading, and
show the price per finished job next to earlier rounds. The prices stand in `PRICES` in `gate.py` (price page of 2026-12-26); a model that is not there is named and left out of the $.

## Tested on

- Windows 11 with Python 3.12: 555 test cases pass (2026-12-26).
- Linux (WSL2) with Python 3.13: 540 test cases pass (2026-12-23).
- Mac: never run. The memory read for Mac is untried.

The plugin install itself (the two `claude plugin` commands) has not been tried on a clean machine.

## Known limits

- Everything under "Known weaknesses" above.
- The gate guards the programs other hooks usually start (`node`, `bash`, `sh`, `bun` and a few more). If one of your
  hooks starts something else, add its name to `HOOK_PROGS` in `gate.py`.
- Outside Windows, only Python's library folder is guarded, not the whole Python install.
- A helper's own tool calls are not charted. The gate watches the session that launches helpers.
- A helper sends the main session no messages. Its results are in its notes; a question ends its turn.
- The memory limit is checked when a helper starts, not while it runs. It counts all memory that went since the
  round started, so another program you open counts too, and memory you free by closing one lets the helpers take that much more.
  If the memory cannot be read, the limit is shown but not
  enforced.
- A session that was open before the plugin was installed may not know the light helper; full ones are used then.

## Support

If the plugin saves you time: [ko-fi.com/slappysilver](https://ko-fi.com/slappysilver).

## Licence

All rights reserved. You may install and use it. Ask before you copy or change the code.

By SlappySilver.
