# Big Boss (Claude Code plugin)

Big Boss mode runs work as rounds. All jobs of a round are on one shared list. Haiku scouts find out what has to be done, as many
Sonnets as there are jobs build, test and join it. When everything is built, separate Opus auditors check it, and the main session does the final audit.

A gate (a hook) stands between the main session and its helpers. With the mode on it refuses any helper launch that is
not part of a round you ticked Start for, and it refuses the usual ways around the chart.

## Nobody waits, nobody guesses

**The number of helpers follows the work.** Before a scout has looked, nobody knows how much there is to do. So the plan holds
only your tasks: no teams, no head-counts, no minutes.

- A scout looks at a task and cuts it into jobs. A task that is already done is only proven at the end.
- The gate counts the jobs that wait and says how many builders to add, up to the number you ticked.
- Whoever finishes gets the next job at once. Nobody waits for a team, and no job waits for a certain helper.
- The critical path decides the order: the job that the longest chain of other jobs waits for is handed out first.
- Nobody copies your program. A job and the test copy hold only the files that change, the rest is read from the original. A job's copy is
  deleted once it is joined and checked, and a round can't end while copies are left.
- A builder tests its job and joins it into a test copy straight away, side by side with others unless they need the same file. There is no big merge at the end.
- Nothing is added to a working round. What a builder finds on the way is written down for the next round and shown in the report.
- A builder who is thirty minutes into a job is told to join what works. What is then missing shows as not done.
- Minutes are measured per job, never estimated by anyone. The time left is worked out from the measured ones.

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
2. It shows the chart: what gets built, and what waits for what.
3. A box comes up: start or change the chart, how much memory, how many helpers at once. Nothing starts before your tick.
4. Scouts cut the tasks into jobs. Builders are added while the scouts still look, and each joins its tested job into the test copy.
5. When all are in, separate Opus auditors check them side by side, one for every ten jobs of a task, and one more checks the whole.
   You have a final audit of your own? `audits off` turns these auditors off on your PC.
6. The main session audits, explains every time waster the gate measured, and sends the report.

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
| `round start --name <round>` | Locks the round. No new task goes in until it ends. |
| `crew` | Says who to launch or wake now, by the count of jobs that wait. |
| `watch` | The same, but it waits until somebody is needed. |
| `release <helper>` | Puts the job of a helper that is gone back on the list. |
| `amend <job> --note / --after / --covered-by` | Corrects a job nobody has begun. |
| `compare [<folder>]` | After the merge: every changed file the real program does not hold yet, and files that should be gone. |
| `report` | Takes the agent's own words for the report from one form and prints the report, the same shape every round. |
| `final --tests <log> --used "..." --built <file>` | The proof of the final audit. `round end` is refused without it. |
| `disk <GB>` | A round starts only with this much free disk space (10 GB until you set it). The report shows what the round's copies took and left. |
| `audits on` / `audits off` | Separate Opus auditors at the end of every round. On unless you turn them off. |
| `ask cancel <task>` / `cancel <task>` | Prints the box / cancels after your Yes. |
| `ask on`, `off`, `session`, `schedule`, `agents`, `protected` | Prints the box for that decision. |
| `waste <W1> --cause ... --why "..." --now "..."` | Explains one time waster the gate measured. |
| `lesson --round <name> --wrong "..." --now "..."` | Writes down what went wrong and what changes. |
| `round end` | Ends the round, once its time wasters are explained and its lessons written, and prints the report. |
| `take`, `join`, `done` | What the helpers run: get a job, their turn at files of the test copy, hand the job on. |
| `heavy`, `claim` | What the helpers run: wait for free memory before something big, reserve a shared number. |
| `python test_gate.py` | Proves the gate's rules in a temp folder. |

## Model versions

A plan names only the level (haiku, sonnet, opus). Claude Code picks the version. To choose it yourself, put this in the
`env` part of `~/.claude/settings.json` and start a new session. The chart shows what each level is set to.

```json
"ANTHROPIC_DEFAULT_OPUS_MODEL": "claude-opus-5-6",
"ANTHROPIC_DEFAULT_SONNET_MODEL": "claude-sonnet-5-6"
```

The token estimates were measured on 5.5 models.

## Speed

- Helpers are added by count: one Sonnet per waiting job, one Haiku per four tasks. At most 18 at once.
- A round takes as long as its longest chain of jobs, however many helpers there are. So jobs have no audit of their own, and nothing
  is added on the way.
- Each level runs at an effort: scouts low, builders medium, auditors high. A plan can set another. These defaults are a guess;
  `round end` prints a row per helper for the ledger, so you can judge them.
- A fixed sleep of 30 seconds or more is refused in a round. Every helper is told to make slow commands finish sooner, and told
  again after a command over a minute (once a minute at most). This starts the gate once more per shell command: about 0.1 s
  on the author's PC.

## Where the time went

The report at the end of a round shows:

- a table of the minutes that held up the end: scouting, building, the audits at the end, waiting for a helper, waiting for a turn at the test
  copy, the final audit. The rows add up to the whole round.
- the longest chain of jobs, and the minutes per level.
- the time wasters: long waits, a job that took more than twice as long as the others, commands over 15 seconds, work that was
  cancelled or already done. The gate measures them, and the round cannot end until the agent has explained the six biggest.
- your prompts: the words of yours that cost time, and how to say it better. The gate checks that you really wrote them.

Commands that run in the background are not timed. For this the gate keeps your messages of the round in its state folder on
your PC, until the next round starts.

## Token use

Every helper costs 110-260k tokens before it works, so it takes job after job, one that rests is woken before a new one is launched,
shared rules live in one RULES.md per round, and only the lessons that match the plan's `lesson_tags` are printed (rules only).
More helpers at once finish sooner and cost more: the number you tick is that choice.

## Tested on

- Windows 11 with Python 3.12: 308 test cases pass (2026-12-21).
- Linux (WSL2) with Python 3.13: 253 test cases passed on the 2026-12-04 version; not re-run since.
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
- The app allows about 20 helpers at once (an older note, not measured again). The gate stops at 18.

## Support

If the plugin saves you time: [ko-fi.com/slappysilver](https://ko-fi.com/slappysilver).

## Licence

All rights reserved. You may install and use it. Ask before you copy or change the code.

By SlappySilver.
