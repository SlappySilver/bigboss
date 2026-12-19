# Big Boss (Claude Code plugin)

Big Boss mode runs work as rounds of small teams. One team per group of related tasks: Haiku scouts, Sonnet builds, Opus audits. Team
sizes come from the critical path. One merge team brings everything in, and the main session does one final audit.

A gate (a hook) stands between the main session and its helpers. With the mode on it refuses any helper launch that is
not a piece of a chart you ticked Start for, and it refuses the usual ways around the chart.

## Critical path

**Every round is sized by the critical path, and no helper starts before the chart exists.**

What that is, in plain words: write down every piece of work, how long it takes, and which pieces must wait for
which. Follow each chain of waiting from start to finish and add up the minutes. The longest chain is the critical
path. The round can never finish sooner than that chain, however many helpers you add.

So the chart answers two questions before anything launches:

- **How long will the round take?** As long as the longest chain.
- **Where does another helper help?** Only on that chain. Splitting a piece on it shortens the round. A helper added
  anywhere else costs tokens and saves no time.

Example: a scout takes 2 minutes, two builders take 10 and 6 side by side, and an auditor takes 8 after both. The
longest chain is 2 + 10 + 8 = 20 minutes. Speeding up the 6-minute builder changes nothing. Splitting the 10-minute
job in two does.

After each group reports, the chart is redone with the real times, so the plan follows what was learned and not the
first guess.

## Known weaknesses

**The agent may still deviate slightly.** The gate reads words and file paths. It is a guard against drift, not a lock.

It cannot see:

- a script or a wildcard that hides a folder's name,
- clicks on the screen,
- which chart the agent actually showed you,
- whether what the agent wrote in a helper's brief is right (it checks the shape and adds the rules itself),
- whether the lessons it wrote down are true.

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
- Every helper's brief has the same four parts, and the gate adds the same rules and report shape to each.

## What a round looks like

1. The agent takes your tasks and reads each one back in one line.
2. It shows the chart: teams, what each builds, helpers, minutes.
3. A box comes up: start or change the chart, how much memory, how many helpers. Nothing starts before your tick.
4. Scouts, then builders, then auditors, in that order. After each group the chart is redone from what was learned.
5. One merge team brings all the work in at once and tests the whole.
6. The main session audits, writes down what went wrong as lessons, and sends the report.

## Commands

You type `/bigboss` and `/bigboss off`. Everything else that is yours to decide (a cancel, a separate session, a
scheduled job) is a Yes/No box.

What the agent runs for you (`python gate.py <command>`):

| Command | What it does |
|---|---|
| `next` | Prints the step that comes now. |
| `seven <team>` | Prints a starting plan to edit. |
| `check plan.json --target <minutes>` | Checks the plan, prints the chart and the box. |
| `go plan.json` | Reads your ticks and opens that chart. |
| `round start --name <round>` | Locks the round. No new task goes in until it ends. |
| `rechart plan.json --after <pieces> --why "..."` | Redoes the chart after a group reports. |
| `add plan.json --why "..."` | Adds a helper when something unexpected comes up. |
| `ask cancel <team>` / `cancel <team>` | Prints the box / cancels after your Yes. |
| `ask on`, `off`, `session`, `schedule`, `agents` | Prints the box for that decision. |
| `lesson --round <name> --wrong "..." --now "..."` | Writes down what went wrong and what changes. |
| `round end` | Ends the round, once its lessons are written, and prints the report. |
| `python test_gate.py` | Proves the gate's rules in a temp folder. |

## Token use

Every helper costs 110-260k tokens before it works, so rounds group related tasks into one team, send follow-ups to
the same helper, keep shared rules in one RULES.md per round, and print only the lessons that match the plan's
`lesson_tags` (rules only). `check` prints the round's token estimate.

## Tested on

- Windows 11 with Python 3.12: 268 test cases pass (2026-12-19).
- Linux (WSL2) with Python 3.13: 253 test cases passed on the 2026-12-04 version; not re-run since.
- Mac: never run. The memory read for Mac is untried.

The plugin install itself (the two `claude plugin` commands) has not been tried on a clean machine.

## Known limits

- Everything under "Known weaknesses" above.
- The gate guards the programs other hooks usually start (`node`, `bash`, `sh`, `bun` and a few more). If one of your
  hooks starts something else, add its name to `HOOK_PROGS` in `gate.py`.
- Outside Windows, only Python's library folder is guarded, not the whole Python install.
- A helper's own tool calls are not charted. The gate watches the session that launches helpers.
- A helper may message the main session only to add or remove men (a first line with "split: yes", `ADD:` or
  `REMOVE:`). The gate reads the words: it cannot tell whether the split is real.
- The memory limit is checked when a helper starts, not while it runs. It counts all memory that went since the
  round started, so another program you open counts too, and memory you free by closing one lets the helpers take that much more.
  If the memory cannot be read, the limit is shown but not
  enforced.
- A re-chart may grow a round to 18 helpers and add two Opus. More needs a new chart and your go.

## Support

If the plugin saves you time: [ko-fi.com/slappysilver](https://ko-fi.com/slappysilver).

## Licence

All rights reserved. You may install and use it. Ask before you copy or change the code.

By SlappySilver.
