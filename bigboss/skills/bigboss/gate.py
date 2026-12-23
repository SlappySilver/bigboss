"""Big Boss gate: one shared list of jobs, worked by as many helpers as there are jobs, and no way around it. The
PreToolUse hook runs this file with no arguments (JSON on stdin). The dispatcher runs (every command takes --session <id>):

    on / off                    say whether this session is under the gate. The switch itself is the user's message:
                                the hook turns the mode on at `/bigboss` and off at `/bigboss off`
    next                        print the one step that comes now (the hook prints it at every user message too)
    ask <on|off|session|schedule|agents|cancel <task>>
                                print the fixed Yes/No box for a decision that is the user's. The gate never reads
                                their sentences: a tick in this box, or one of the two commands, is the only word
    new <task> [<task> ...]     print a starting plan to fill in
    check plan.json             judge the plan, print the chart and the box to put up. Nothing may launch yet.
    go plan.json                the user ticked the after-chart box (Start, memory, helpers at once): its answers, which
                                only the app can write (PostToolUse on AskUserQuestion), set the round's limits
    disk [<GB>]                 a round starts only with this much free space on the drive of its test copy (DISK_GB until set)
    round start --name <r> / round end   lock the round (no new task until `round end`) / open it again
    report                      take the dispatcher's words from <board>/jobs/report.json; after `round end` print the report again
    crew                        who to launch or wake now, by the count of jobs that wait
    watch                       the same, but it waits up to 100 s for somebody new or for the next line to the user (run it in the foreground, again and again)
    amend <job> --settled "<by what>"
                                a later job settled its open point, or did this job of the next-round list: off the report
    release <helper> [--unknown-type]
                                that helper is gone, or was never launched: its job goes back on the list. --unknown-type: the app does not know the
                                light helper yet (a session older than the plugin), so this round launches general-purpose ones
    amend <job> [--note "<text>"] [--after <job>,<job>] [--covered-by <job>]
                                correct a waiting job: tell whoever gets it something, make it wait, or close it as done by another
    cancel <task>               after a Yes in the `ask cancel <task>` box (the plan's own name cancels everything)
    waste <W1> --cause <prompt|plan|helper|machine|plugin> --why ".." --now ".." [--quote "<the user's words>" --say "<better words>"]
                                explain one time waster that `round end` measured; it is refused until each is explained
    lesson --round <name> --wrong "<what went wrong>" --now "<what is done differently from now on>"

and every helper runs, with its own name (its brief holds the full commands):

    take <helper>               its next job, or REST
    join <helper> <job> <file> [<file> ...]
                                a turn to put a proven job into the copy of its lane: it names every file it will change there.
                                Jobs with different files join side by side; for the same file there is a line: jobs that others
                                wait for go first, then whoever asked first
    heavy <helper> <job> <GB> "<what>" | off
                                before a page server, a browser, an export or a full test run: waits until the PC has that much memory to spare
    pin <helper> <job> "<text>"   something every later job of this lane shows
    bring <helper> <merge>      put the files of the checked lanes into their group or the new program; it names the ones to merge by hand
    share <helper> <its job> <job> "<text>" | --free | --uses <job>,<job>
                                what a job makes for others (names, formats, units, values); whoever builds on it is told ("none": nothing). --free: it need not wait. --uses: what it builds on
    wait <log>                  ends when a test log ends with EXIT <code>
    claim <helper> <job> <what> <number>
                                reserve a shared number (a switch bit, a table slot) for this job
    done <helper> <job>         hand the job on; the answer is its next job, or REST. With it, when true:
        --nothing "<why>"       a job that ends without a change in the lane copy: no join needed
        --not "<what>"          something the user asked for is missing: the job is not done
        --open "<what>"         it is done; this is left to look at
        --covered-by <job>      that joined job did all of it: nothing to join
        --count <n>             how many of the job's things are done and checked (asked for when it covers more than one)
        --later "<command>"     a test too long for a turn at the lane copy: the merge runs it once
        --owner "<what>"        only the user can go on with it: nobody else gets it
        --after <job>,<job>     it needs these first: what is joined stays, the rest goes back on the list and waits for them
        --closes <job>,<job>    it also settled these jobs' open points, or did these waiting jobs' whole work
        --dropped "<why>"       lines another job or lane had put in were taken out on purpose
        --tests <log> [--despite "<why>"] [--back <lane>]
                                a merge: the saved output of the tests; a lane that broke it goes back to be repaired

    compare [<folder>]          after the merge: every file of the test copy that the real program (or the folder named) does not hold yet
    final [--tests <log>] --used "<first button> -> .. -> <result>" --built <file> | --no-build "<why>" [--despite "<which tests fail, and why>"]
                                the proof of the final audit; `round end` asks for it. The log's last line is EXIT <code>:
                                <tests> > log 2>&1; echo "EXIT $?" >> log

A plan: {"task": "<the round's name>", "words": "<the user's own words>", "board": "<folder of the round's notes, with RULES.md>",
"real": "<folder of the real program>", "joined": "<folder of the test copy: only the changed files, under the paths they have in real>", "protected": [folders nobody may change; [] = none; "!<folder>" leaves one inside out], "lesson_tags": [optional words: check prints only the lessons whose round name starts with
one or whose text holds one], "lessons": "<how each earlier lesson that touches this round was applied>",
"tasks": [{"id", "what": "<what gets built>", "words": optional, "files": optional, "uses": optional [ids], "after": optional [ids]}]}.
No teams, no head-counts and no minutes: nobody knows them before a scout has looked.

How a round runs. Every task is a lane; everybody stays in theirs, nobody waits, and the list of jobs is the board all of them work from:
  - a Haiku lists the jobs of three tasks, quickly (board/jobs/<task>.jobs.json), and what each job gives to others and uses from them: the shared info;
  - one Opus reads the shared info of all lanes and makes it fit. Jobs that share nothing do not wait for that;
  - then everybody writes at the same time, against the shared info and not against finished code. Only a job that cannot be written before another is finished waits ("after");
  - nobody copies the program: a job's work copy (<joined>_work/<job>), the copy of a lane or a group (<joined>_lanes/<task or merge>) and the new program (joined) hold only
    changed files, the rest is read from "real". A copy is deleted when its work is in, and `round end` is refused while one is left;
  - a Sonnet builds one job in its work copy, tests it and joins it into the copy of its lane, then takes the next free job of that lane. Nothing free: it ends its turn;
  - when a lane has nothing left to build, an Opus puts its parts together and checks it, light and quick, in the copy of the lane;
  - checked lanes are merged in groups of up to GROUP that share files, side by side, each with the tests it touches; groups become bigger groups the same way. The last few go
    into the new program, with the whole build and all tests. Whoever checked or merged a part puts it together with the next;
  - more work found on the way is written down for the next round, never added to this one; after JOB_MAX minutes a builder is told to join what works;
  - helpers are added by COUNT, per lane: one per SHARE jobs that are ready or in hand, up to the number the user ticked. One of the lane that ended its turn is woken,
    with what it already knows, before a new one is launched;
  - minutes are measured, never guessed: `done` records them, and the time left is worked out from those.

Lessons are carried forward by the gate, not by memory: `check` prints them and refuses a plan whose "lessons" field does not say
how they were applied; `round end` is refused until this round's lessons are written (or --nothing-lost "<why>") and while a job
is unfinished; `go` is refused until the user has answered the after-chart box put up AFTER the chart was made.

hook: a session listed in sessions.txt may launch only a helper that `crew` named (the name at the start of the Agent call's
description, with its model and effort), once, in a locked round the user said go to. The gate writes the whole brief. Other
sessions are not touched. Exit 2 + a sentence on stderr blocks the call. The same hook also refuses, in such a session:
workflows, hand-offs and (without a tick in its box) new sessions; a command-line Claude; a message to a helper when no round
is working; a blind sleep in a round; and changes to the gate's own files. A fixed box goes up word for word. After a shell
command over a minute in a round the helper gets the slow-command rule again (PostToolUse, once a minute at most).
A broken gate is a closed gate: an error refuses.
"""
import functools
import json
import os
import re
import sys
import time

try:
    import msvcrt
except ImportError:   # not Windows
    msvcrt = None
    try:
        import fcntl
    except ImportError:   # no lock at all: _flock fails, and a failing gate refuses
        fcntl = None

HERE = os.path.dirname(os.path.abspath(__file__))
# State (which sessions are in the mode, the confirmed plans, the round lock, the rounds ledger) lives outside the code
# folder, so an update of the plugin never wipes it. BIGBOSS_STATE overrides the place (the self-test uses it).
STATE = os.environ.get('BIGBOSS_STATE') or os.path.join(os.path.expanduser('~'), '.claude', 'bigboss-state')
os.makedirs(STATE, exist_ok=True)
SESSIONS = os.path.join(STATE, 'sessions.txt')
LESSONS = os.path.join(STATE, 'lessons.md')
MAX_AGE = 6 * 3600   # a confirmed plan may be worked through for this long
# the after-chart box: its three questions are found by these words; the answers come only from the app
BOX_Q = {'start': r'\bstart\b', 'memory': r'\bmemory\b', 'helpers': r'\bhelpers?\b'}
EFFORT = 'medium'   # every helper, whatever the model; no plan sets another (the owner, 2026-12-22)
WASTE_MIN, WASTE_TOP = 1, 6   # a time waster is this many minutes or more; the biggest ones have to be explained
CAUSES = ('prompt', 'plan', 'helper', 'machine', 'plugin')   # who can change it: the user's wording, the dispatcher's plan, a helper, the PC and its builds, this gate
SLOW_MS, REMIND_MS, SLOW_GAP = 15000, 60000, 60   # a command this long is written down for the report; one this long earns the reminder too
SLOW = ("Make slow commands finish sooner. Still run every test and check. Split slow commands into parts that don't depend on "
        "each other and run them at the same time, within the round's memory and core limits. A check script you write should "
        'finish in about a minute unless a reliable answer needs longer.')
PATH_KEYS = ('file_path', 'notebook_path', 'path', 'source', 'destination', 'out_dir')   # where a tool names the file it writes
SHELL_KEYS = ('command', 'input', 'code')                                         # where a tool carries a shell command
# the one way a shell command may name the gate's folder: python <the full path of one of its scripts> ...
# gate.py needs a command word after it: without one it reads a hook call from its input, and a piped line would be
# taken for the user's own message. Only the flags -X utf8 and -B: -i would run piped code inside the gate.
RUN_GATE = (r'python[\d.]*(\.exe)?["\']?[ \t]+(-x[ \t]+utf8[ \t]+|-b[ \t]+)*["\']?[^\s"\'<>|;&]*skills/bigboss/'
            r'(gate\.py["\']?[ \t]+(on|off|next|ask|new|check|go|round|crew|watch|release|amend|claim|share|wait|heavy|final|report|disk|compare|bring|pin|take|join|done|cancel|lesson|waste|--help)\b|test_gate\.py)')
HOME_SETTINGS = r'(~|\$home|\$env:userprofile|%userprofile%|users/[^/\s"\']+)/(\.claude|claude~\d)/settings'
SETTINGS = ('settings.json', 'settings.local.json')   # in ANY .claude folder: a project's own file can carry hook switches
# shortcut: reads words, so `grep claude -r .` is refused too; narrow it when that costs real work
CLI = (r'(^|[\s/"\'&;|(=])claude(\.exe|\.cmd)["\']?(\s|$)'
       r'|(^|[\s/"\'&;|(=])claude\s+(--?[a-z]|["\'])'
       r'|/claude["\']\s'
       r'|(start-process|start|/c|npx|bunx|dlx|wsl|-filepath)\s+["\']?[^\s"\']*claude(\.exe|\.cmd)?["\']?(\s|$)'
       r'|anthropic-ai/claude-code|claude://|claude[_-](agent|code)[_-]sdk')
SCHEDULERS = ('CronCreate', 'RemoteTrigger', 'ScheduleWakeup')
SCHED_SHELL = r'schtasks|register-scheduledtask|new-scheduledtask|crontab'
LEAVES = r'mcp__.*__(start|run|spawn|launch|create)_\w*(agents?|autopilot)\w*$|mcp__ccd_session__move_to_cloud$'
# The two commands. The message STARTS with one; whatever follows it does not matter. Nothing else the user writes is read.
CMD_ON = re.compile(r'\s*(/(bigboss:)?bigboss\b|big\s*boss(\s+mode)?(\s+on)?\s*[.!]*\s*$)', re.I)
CMD_OFF = re.compile(r'\s*/?(bigboss:)?big\s*boss(\s+mode)?\s+off\b', re.I)
# every other decision of the user's: one fixed Yes/No box each, ticked by them, recorded by the app, used once
ASKS = {'on': ('Turn Big Boss mode on?', 'Every helper then runs only inside a chart you ticked.'),
        'off': ('Turn Big Boss mode off?', 'The gate stops checking this session.'),
        'session': ('Start a separate session outside the round?', 'One session, now.'),
        'schedule': ('Set up a scheduled job?', 'One scheduled job, now.'),
        'agents': ('Let a tool start its own helpers, or move this session to the cloud?', 'One such call, now.'),
        'protected': ('Files in a protected folder changed. Keep the change?', 'They stay as they are now, and the round goes on.'),
        'cancel': ('Cancel {} in this round?', 'It is taken off the list; the rest goes on.')}
# one helper for every so many jobs of its level and lane that are ready or in hand (haiku 3: the owner, 2026-12-22)
SHARE = {'haiku': 3, 'sonnet': 1, 'opus': 1}
LONG, SILENT = 45 * 60, 5 * 60   # seconds on one job, or without taking one, before the dispatcher is told to look
STUCK = 10 * 60    # a holder of files others wait for, without a change in them for so long: the dispatcher is told
TURN_MS = 300000   # a command longer than this is not run while others may wait for the same file
SPARE, WARM = 10, 90   # GB that stay free when heavy things are started (at most 15 % of the PC); seconds until a started one shows in the PC's own number
JOIN_WAIT, WATCH_WAIT = 540, 100   # seconds one `join` / `watch` call waits before it says so (a shell command may take 600 at most, 120 when nobody says more; and the user's own words wait for the end of a `watch`)
SEEN = 60          # one in line who has not asked for this many seconds was cut off: it keeps its place, but holds nobody up
DOES = {'scout': 'haiku', 'tie': 'opus', 'build': 'sonnet', 'audit': 'opus', 'merge': 'opus'}   # who does a job in which stage
OVER = ('done', 'cancelled', 'split', 'owner')   # stages with nothing left to do here (split: its jobs took over; owner: only the user can go on)
ON = ('open', 'working', 'woken')         # states of a helper that takes a place; the others: resting, gone
NAMES = {'haiku': 'Haiku', 'sonnet': 'Sonnet', 'opus': 'Opus'}
GROUP = 3          # lanes or groups that one merge puts together (a guess, not measured)
GIVES_MAX = 600    # characters of shared info one job may give
AGAIN = 'Then run `watch` again in the foreground, in this same turn and without a word: every turn that ends puts a message on the user\'s screen.'
UPDATE_GAP = 300   # seconds between two lines to the user in a round (round pt19 sent 70 in half an hour)
WHOLE = 'WHOLE'    # no job has this name: <board>/jobs/WHOLE.open.md lists what nobody could prove
WIDE = re.compile(r'\bfind\s+(-[LHP]\s+)?["\']?(/([a-z]|mnt/[a-z])?/?|[a-z]:[/\\]*|~/?|\$HOME/?)["\']?(\s|$)'
                  r'|\b(get-childitem|gci|dir|ls)\b(?=[^|;&\n]*\s-r(ecurse)?\b)[^|;&\n]*\s["\']?([a-z]:[/\\]*|~|\$HOME)["\']?(\s|$)', re.I)
BLIND = 30         # seconds of fixed sleep in one command that count as a blind wait
YES_AGE = 3600   # a Yes is good for this long
SHAPE = '[{"id": "<short name>", "what": "<one sentence>", "files": ["<file>"], "uses": ["<job or task whose names, formats or values it needs>"], "gives": "<what others need from this job, exact: names, formats, units, values, and one example: <input> -> <result>; empty when nothing>", "after": ["<job that must be FINISHED first>"], "steps": <number of separate changes>, "items": <how many things it has to cover: maps, models, pages; counted, 1 when it is one thing>, "screen": <true when the user sees or clicks it, else false>, "addon": "<only when it cannot be built without an add-on tool of the app, such as Blender or Ghidra: its name>"}]'
BEFORE = 'A job already on the list that has to wait for a new one (a build that must hold it): add "before": ["<that job>"] to the new one.'
LEVEL_JOB = {
    'haiku': 'You SCOUT, and you are QUICK: a list, not a study. Read only, change nothing in the project. Per task: what is already done, which parts are left, which files each part '
             'touches, what truly has to come first. Leave the how to the builders. Cut it into jobs that can be built at the same time, each by one builder: every separate part is a job, also when all of them are in ONE FILE. '
             'The same file is never a reason to wait or to lump parts together: every builder works on its own copy, and the changes are put together after. "after" is '
             'only for a job that cannot even be WRITTEN before another is finished: it deletes the old way, checks the whole thing, or the user has to look first. All others are written AT THE SAME TIME, against shared info: '
             '"uses" names the jobs or tasks (of another lane: its task) whose names, formats or values a job needs, and "gives" says exactly what a job makes for others: function and file names, formats, units, value ranges, who calls it, and one example: <input> -> <result>. '
             'Whatever is made has a job that calls it: say which. A test, a check or a note belongs into the job it is about. '
             'No job that only compiles or runs all the tests: whoever merges does that. The number of builders follows from your list, so cut wherever it can be cut. '
             f'The list: {SHAPE}. {BEFORE} All of it already done: [].',
    'sonnet': 'You BUILD, in one lane: one task, nobody else\'s. The scout\'s list is a claim: check it first. Do the job in your own work copy, which holds only the files you change, with its check. More work found than '
              f'the job says: what your job cannot work without is part of it: do it. Everything else you find is only written down, for the next round. The list: {SHAPE}. '
              'An unknown format or rule of a game: read the game\'s own code for it first. Found out something the others of your lane need too: pin it, two lines at most. '
              'A new test is a new file of your own job, not a line in a list that every lane has to change, unless RULES.md says otherwise. '
              'Others build on your job: a check you did not run, or that fails, is --not or --open, never plain done. '
              'Then you put it into the lane copy yourself. Others of your lane joined before you: merge the changes, never copy a whole file over theirs. Everything that can be proven in your '
              'work copy is proven before `join`: whoever needs the same file waits until your `done`. You need something that is not finished: never wait. Write against the shared info your job shows, with a stand-in in your check. Only what cannot be written at all '
              'without the finished thing goes back with --after: join the part that works, and write in your notes what is left. A test that takes minutes: add --later "<command>" to `done`, and the merge runs it once.',
    'opus': 'You AGREE the shared info before anybody builds, or you CHECK a finished lane, light and quick, or you MERGE: a few lanes into a group, side by side with others, and at the end the groups into the new program. Your job says which. A builder\'s "done" is a claim: see that the task does what the user asked, '
            'run its tests, fix what is wrong yourself, go on. No study of code that works.'}
HELPER = """You are {id} in a Big Boss round. {job}
START: run this, it prints your job:
{take}
Every `done` prints your next job: do it, and the next, until it says REST. Never wait for anybody.
FIRST READ: {rules}{ram}
RULES
1. THE USER'S WORDS are the whole spec. Nothing beyond them. Two readings: take the plain one and write the other in your notes.
2. No subagents and no messages. Blocked: end your turn with the question as your report; the answer reaches you.
   Only the user can go on with it (a login, a folder outside the round, a choice of taste): `done` with --owner "<what is needed>".
3. Keep line endings. Never remove a failing test to pass. Label guesses.
4. Grep first, read only the line ranges you need, trim command output.
5. {slow}
   No copies: only the files you change are copied, never a project or game folder, and no backups. What you made for a test is deleted when the test ends, also when it fails.
6. A long command runs in the background while you do another part of the job. Nothing else to do: run it in the foreground with
   timeout 600000. No loop that watches its output file, no sleep: {wait} ends when the log ends with a line EXIT <code>
   (<tests> > <log> 2>&1; echo "EXIT $?" >> <log>).
7. Search only in the folders of the round, never a whole drive. Delete only what you made yourself: another helper's folder or output is not yours.
   Test output goes into a folder of your own job, never one the lane or the project shares. Stop only a program you started: by its number, or by your job's folder in its command line, never by the name of the program or test.
NOTES (the file your job names, under 300 words, these lines in this order; a builder and a checker add STAND-INS: <what stands in for which job's part, or none>; a merger adds SEAM FAULTS: <how many things did not fit between the parts, 0 when all did>)
RESULT: <done, not done, why>
EVIDENCE: <the command or probe and what it printed>
FILES: <changed files>
NOT VERIFIED: <list, or none>
THEN hand it on:
{done}
(something the user asked for is missing: add --not "<what>"; it is done and something is left to look at: --open "<what>")
Before a page server, a browser, an export or a full test run (RULES.md names the project's own line for memory: stand only in that one, two lines block each other): {heavy}
   It waits for free memory. Stop the thing when you are through, then the same with off instead of the number.
A number others could pick too (a switch bit, a table slot): reserve it first: {claim}
Something the others of your lane must know: {pin}
"""
# programs the OTHER hooks start: a file of that name earlier on the search path would run outside the gate
# shortcut: a fixed list of the usual ones; whoever has a hook that starts another program adds its name here
HOOK_PROGS = 'claude-mem|node|bash|sh|zsh|bun|deno|npx|uvx?|jq'
# the folders the hooks' programs are looked up in (the gate runs with the same search path as the other hooks)
PATH_DIRS = {os.path.normcase(os.path.realpath(d)) for d in os.environ.get('PATH', '').split(os.pathsep) if d.strip()}
RUNNABLE = ('', '.exe', '.cmd', '.bat', '.com', '.ps1')   # not .js or .sh: node.js and bash.sh are ordinary project files
# the Python that runs the gate: its own files are part of the gate (add-on packages and scripts are not)
# On Windows Python has a folder of its own. Elsewhere its prefix is shared with the system (/usr), so only its
# library folder is guarded there.
WIN = os.name == 'nt'
PY = os.path.normcase(os.path.realpath(sys.base_prefix if WIN else os.path.dirname(os.__file__)))
PY_OPEN = [os.path.join(PY, *p) for p in (('lib', 'site-packages'), ('scripts',), ('site-packages',), ('dist-packages',))]
# shortcut: the shell rule knows a Python inside the user's folder by its last two folder names; one elsewhere needs admin rights
PY_TEXT = ('/'.join(PY.replace(chr(92), '/').split('/')[-2:])
           if PY.startswith(os.path.normcase(os.path.realpath(os.path.expanduser('~'))) + os.sep) else '')
# the two folders above it: renamed, the hook cannot start, and a hook that cannot start refuses nothing
PY_UP = '|'.join(re.escape('/'.join(PY.replace(chr(92), '/').split('/')[i:i + 2])) for i in (-3, -4)) if PY_TEXT and WIN else ''


def _load(name):
    for _ in range(40):
        try:
            with open(os.path.join(STATE, name), encoding='utf8') as f:
                return json.load(f)
        except PermissionError:   # Windows, while another process swaps it: not the same as empty
            time.sleep(0.025)
        except (OSError, ValueError):
            break
    return {}


def _swap(p):
    """p.tmp becomes p in one step, so no reader ever sees a file half written or empty."""
    for _ in range(40):   # Windows refuses the swap while another process reads the file
        try:
            return os.replace(p + '.tmp', p)
        except PermissionError:
            time.sleep(0.05)
    os.replace(p + '.tmp', p)


def _dump(name, obj):
    p = os.path.join(STATE, name)
    with open(p + '.tmp', 'w', encoding='utf8') as f:
        json.dump(obj, f, indent=1)
    _swap(p)


def _save_stamp(st):
    _dump('stamp.json', st)


def _flock(f, on):
    if msvcrt:
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK if on else msvcrt.LK_UNLCK, 1)
    else:
        fcntl.flock(f, (fcntl.LOCK_EX | fcntl.LOCK_NB) if on else fcntl.LOCK_UN)


class _lock:
    """One process at a time reads, changes and writes the state (two launches in one message must both count).
    The operating system holds the lock on the file and frees it when the process ends, however it ends."""

    def __init__(self, limit=8):   # the app stops a hook after 10 s
        self.limit = limit

    def __enter__(self):
        self.f, t = open(os.path.join(STATE, 'lock'), 'a+'), time.time()
        while True:
            try:
                self.f.seek(0)
                return _flock(self.f, True)
            except OSError:
                if time.time() - t > self.limit:
                    self.f.close()
                    raise TimeoutError(f'the gate state stayed locked for {self.limit} s')
                time.sleep(0.05)

    def __exit__(self, *a):
        self.f.seek(0)
        _flock(self.f, False)
        self.f.close()


def _sessions():
    for _ in range(40):
        try:
            with open(SESSIONS, encoding='utf8') as f:
                return [l.strip() for l in f if l.strip()]
        except FileNotFoundError:   # the mode was never switched on
            return []
        except OSError:
            time.sleep(0.025)
    raise OSError('the list of sessions in Big Boss mode could not be read')


def _ask_spec(kind, what=''):
    q, yes = ASKS[kind]
    return {'questions': [{'question': q.format(what), 'header': 'Big Boss', 'multiSelect': False, 'options': [
        {'label': 'Yes', 'description': yes}, {'label': 'No', 'description': 'Nothing changes.'}]}]}


def _how(kind, what=''):
    return (f"Put up this box with AskUserQuestion, word for word, and run this again after a Yes: "
            + json.dumps(_ask_spec(kind, what), ensure_ascii=False))


def _yes(session, kind, what=''):
    """The user's newest answer to this fixed box is an unused Yes. It is used up here (call it under the lock)."""
    q, all_ = ASKS[kind][0].format(what), _load('box.json')
    for b in reversed(all_.get(session, [])):
        if q in b.get('answers', {}):
            if b['answers'][q] != 'Yes' or q in b.get('used', []) or time.time() - b.get('t', 0) > YES_AGE:
                return False
            b.setdefault('used', []).append(q)
            _dump('box.json', all_)
            return True
    return False


def _same(a, b):
    """Two lists of box questions show the user the same thing."""
    def key(qs):
        return [(q.get('question'), q.get('header'), bool(q.get('multiSelect')),
                 [(o.get('label'), o.get('description')) for o in q.get('options') or []]) for q in qs or []]
    return key(a) == key(b)


def _box_bad(sid, questions):
    """Why a box is not put up ('' = it may): a fixed box goes up word for word, so every round asks the same thing."""
    for q in questions or []:
        t = str(q.get('question') or '')
        if t == 'Start this round?':
            mine = [x for x in _load('stamp.json').get('plans', []) if x.get('session') == sid and x.get('box') and not x.get('go')]
            if mine and not _same(questions, mine[-1]['box']['questions']):
                return 'the after-chart box goes up word for word: ' + json.dumps(mine[-1]['box'], ensure_ascii=False)
        for kind, (text, _) in ASKS.items():
            m = re.fullmatch(re.escape(text).replace(re.escape('{}'), '(.+)'), t)
            if m and not _same([q], _ask_spec(kind, *m.groups())['questions']):
                return 'this box goes up word for word: ' + json.dumps(_ask_spec(kind, *m.groups()), ensure_ascii=False)
    return ''


def _next(sid, asked=False):
    """The one step that comes now, read from the round's state and never from the user's words. No round and no chart: only when asked for."""
    if sid not in _sessions():
        return 'BIG BOSS is off for this session.'
    r = _load('round.json')
    mine = [x for x in _load('stamp.json').get('plans', []) if x.get('session') == sid]
    x = mine[-1] if mine else {}
    if sid in r.get('working', []):
        x = _live({'plans': mine}, sid) or {'items': {}, 'men': {}, 'cap': 1}
        return (f"BIG BOSS, round {r.get('names', {}).get(sid, '')}: STEP 6, the round. {_state(x)} `crew` says who to launch; after ALL JOBS ARE JOINED: "
                'STEP 7 final audit, STEP 8 `round end`, explain each time waster it names, lessons, STEP 9 report. A message from the user is one of four, whatever '
                'its wording: a question (answer in 1-2 lines); a new task (next-round list, say it waits); a correction to a '
                'task of the round (to the helper that holds it); a cancel, stop or off (`ask cancel <task>` box). Not sure which: a box with those four.')
    if x and time.time() - x.get('time', 0) < MAX_AGE:
        if not x.get('go'):
            return ('BIG BOSS: STEP 4, the box. The chart is shown and the after-chart box is up or comes next; after Start run `go`. '
                    'If the user wants a change, whatever the wording: edit the plan, `check`, show the chart, box again.')
        if x.get('items') and not all(it['stage'] in OVER for it in x['items'].values()):
            return 'BIG BOSS: STEP 5, the start: `round start --name <round>`, then launch who it names.'
    return '' if not asked else ('BIG BOSS: no round is working. STEP 1, the tasks: their message holds the tasks or you ask for them. Then STEP 2 '
            'read back, STEP 3 chart, STEP 4 box. Nothing launches before the box.')


def _mem():
    """(total, free) of the PC's memory in GB, or None when it cannot be read (then the limit is shown, not enforced)."""
    try:
        fake = os.path.join(STATE, 'mem-test.json')   # the tests' stand-in for the PC; the state folder is guarded
        if os.environ.get('BIGBOSS_STATE') and os.path.exists(fake):   # never in the real state folder: a planted file is not believed
            d = json.load(open(fake, encoding='utf8'))
            return float(d['total']), float(d['free'])
        if WIN:
            import ctypes

            class M(ctypes.Structure):
                _fields_ = [('len', ctypes.c_uint32), ('load', ctypes.c_uint32)] + [(n, ctypes.c_uint64) for n in 'tp ap tf af tv av ex'.split()]
            m = M(len=ctypes.sizeof(M))
            if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
                return None
            return m.tp / 2**30, m.ap / 2**30
        if os.path.exists('/proc/meminfo'):
            kb = {l.split(':')[0]: int(l.split()[1]) for l in open('/proc/meminfo') if ':' in l}
            return kb['MemTotal'] / 2**20, kb['MemAvailable'] / 2**20
        import subprocess   # Mac. shortcut: never run on a Mac, upgrade when someone tests it there
        vm = subprocess.check_output(['/usr/bin/vm_stat'], text=True)
        pages = sum(int(re.search(rf'Pages {k}:\s+(\d+)', vm).group(1)) for k in ('free', 'inactive'))
        return (int(subprocess.check_output(['/usr/sbin/sysctl', '-n', 'hw.memsize'])) / 2**30,
                pages * int(re.search(r'page size of (\d+)', vm).group(1)) / 2**30)
    except Exception:   # noqa: BLE001
        return None


def _at_once():
    """The most helpers the app runs side by side (its own default: 64, or 32 on a PC with 4 GB or less)."""
    n, m = os.environ.get('CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS', ''), _mem()
    return int(n) if n.isdigit() and int(n) else 32 if m and m[0] <= 4 else 64


def _free(p):
    """Free space in GB on the drive of this folder, or None when it cannot be read."""
    import shutil
    fake = os.path.join(STATE, 'disk-test.json')   # for the tests, as in _mem
    if os.environ.get('BIGBOSS_STATE') and os.path.exists(fake):
        return float(_load('disk-test.json')['free'])
    while not os.path.isdir(p) and os.path.dirname(p) != p:
        p = os.path.dirname(p)
    try:
        return shutil.disk_usage(p).free / 2**30
    except OSError:
        return None


def _size(root):
    """GB in a folder, links not followed."""
    n = 0
    for d, ds, fs in os.walk(root) if not _linked(root) else ():
        ds[:] = [k for k in ds if not _linked(os.path.join(d, k))]
        for f in fs:
            try:
                n += os.lstat(os.path.join(d, f)).st_size
            except OSError:
                pass
    return n / 2**30


def _disk_line(x):
    """What the round's copies took, and what is left of them. The free space shows a copy made anywhere else."""
    k = x.get('disk')
    if not k:
        return ''
    gb = lambda v: 'unknown' if v is None else f'{v:.0f} GB' if v >= 10 or not v else f'{v:.1f} GB' if v >= 0.05 else 'under 0.1 GB'
    return (f" Work copies took {gb(k['work'])}, the test copy {gb(k['joined'])}; left behind: {gb(k.get('left', 0))}. "
            f"Free on the drive: {gb(k['free0'])} at the start, {gb(k.get('free1'))} at the end (other programs count too).")


def _mem_line():
    m = _mem()
    return f'MEMORY: the PC has {m[0]:.0f} GB, {m[1]:.1f} GB free now.' if m else 'MEMORY: cannot be read on this system, so a limit is not enforced.'


def _box_spec():
    """The after-chart box: the AskUserQuestion call the dispatcher puts up, word for word."""
    m = _mem()
    half = f'{max(1, int(m[1] // 2))} GB' if m else '16 GB'
    return {'questions': [
        {'question': 'Start this round?', 'header': 'Start', 'multiSelect': False, 'options': [
            {'label': 'Start', 'description': 'Begin the round with the limits below.'},
            {'label': 'Change the chart', 'description': 'Nothing starts; say what to change.'}]},
        {'question': 'Memory the helpers may use?', 'header': 'Memory', 'multiSelect': False, 'options': [
            {'label': 'Unlimited', 'description': 'No memory limit for this round.'},
            {'label': half, 'description': 'About half of what is free now.' if m else 'A fixed limit.'}]},
        {'question': 'Most helpers at once?', 'header': 'Helpers', 'multiSelect': False, 'options': [
            {'label': 'Unlimited', 'description': f'As many as there is work for, up to {_at_once()}, what the app allows. Heavy tests still wait for free memory.'},
            {'label': '10', 'description': 'Slower, and lighter on the PC.'}]}]}


def _box_read(answers):
    """The ticks of one box: (start, memory GB or None, helpers or None, why refused or '')."""
    got = {}
    for q, a in (answers or {}).items():
        for k, pat in BOX_Q.items():   # one key per question: the memory question names the helpers too
            if re.search(pat, str(q), re.I):
                got.setdefault(k, str(a))
                break
    if set(got) != set(BOX_Q):
        return False, None, None, 'the box must have the three questions: Start this round? / Memory the helpers may use? / Most helpers at once?'
    if not re.fullmatch(r'\s*(start|go|yes|ok(ay)?)\s*[.!]*\s*', got['start'], re.I):
        return False, None, None, f"the user did not tick Start ({got['start']!r})"
    lim = {}
    for k in ('memory', 'helpers'):   # a tick, or what they typed in the box: one number in it is the number
        a = got[k]
        n = re.findall(r'\d+(?:\.\d+)?', a)
        if not n and re.search(r'unlimited|no limit|\b(any|all)\b', a, re.I):
            lim[k] = None
            continue
        if len(n) != 1 or float(n[0]) <= 0 or re.search(r"\b(not|no|don.?t)\b", a, re.I) or (k == 'helpers' and '.' in n[0]):
            return False, None, None, f'the {k} answer {a!r} is neither Unlimited nor one number'
        lim[k] = float(n[0]) if k == 'memory' else int(n[0])
    return True, lim['memory'], lim['helpers'], ''


def switch(on, session, by_user=False):
    """by_user: the hook saw the user's own command. From the command line it needs a Yes in the fixed box."""
    have = session in _sessions()
    if have != on:
        if not by_user and not _yes(session, 'on' if on else 'off'):
            word = 'on' if on else 'off'
            print(f"{word.upper()} REFUSED: the user switches the mode, with '/bigboss{'' if on else ' off'}' at the start of a message or a "
                  f"tick. {_how(word)}")
            return 1
        s = [x for x in _sessions() if x != session] + ([session] if on else [])
        with open(SESSIONS + '.tmp', 'w', encoding='utf8') as f:
            f.write('\n'.join(s) + ('\n' if s else ''))
        _swap(SESSIONS)
    print(f"big boss mode {'ON' if on else 'OFF'} for session {session}" + ('\n' + _mem_line() + '\n' + _next(session, True) if on else ''))
    return 0


def _lessons():
    try:
        return [l.rstrip() for l in open(LESSONS, encoding='utf8') if l.startswith('- ')]
    except OSError:
        return []


def lesson(rnd, wrong, now):
    if not (rnd.strip() and wrong.strip() and now.strip()):
        print('LESSON REFUSED: needs --round <name> --wrong "<what went wrong>" --now "<what is done differently>"')
        return 1
    one = lambda s: ' '.join(s.split())
    with open(LESSONS, 'a', encoding='utf8') as f:
        f.write(f"- [{one(rnd)}] WRONG: {one(wrong)} | NOW: {one(now)}\n")
    print(f'lesson {len(_lessons())} written: every later chart must answer to it')
    return 0


def round_cmd(what, session, nothing_lost='', name='', unmerged=''):
    r = _load('round.json')
    w = [s for s in r.get('working', []) if s != session]
    started, names, les0 = r.get('started', {}), r.get('names', {}), r.get('lessons0', {})
    if what == 'start':
        if not name.strip():
            print('ROUND START REFUSED: needs --name <round> (the name its lessons are written under)')
            return 1
        if session in r.get('working', []):
            print(f"ROUND START REFUSED: round '{names.get(session, '')}' is working. End it first (`round end`).")
            return 1
        if not any(x.get('session') == session and x.get('go') and x.get('items') and x.get('real') and time.time() - x.get('time', 0) < MAX_AGE
                   for x in _load('stamp.json').get('plans', [])):
            print('ROUND START REFUSED: this session has no live plan the user said go to (check, show the chart, go; '
                  f'a go older than {MAX_AGE // 3600} h has run out, and a chart without "real" is from an older version).')
            return 1
        st = _load('stamp.json')
        x = next(p for p in reversed(st['plans']) if p.get('session') == session and p.get('go') and p.get('items') and p.get('real'))
        need = _load('own.json').get('disk_gb', DISK_GB)
        free = _free(x['joined'])
        if free is not None and free < need:
            print(f"ROUND START REFUSED: {free:.0f} GB free on the drive of {x['joined']}, and a round starts only with {need:g} GB. Tell the user: they make room, "
                  'or name another amount (`disk <GB>`, only on their word).')
            return 1
        x['disk'] = {'work': 0, 'joined': 0, 'free0': free}
        _save_stamp(st)
        les0[session] = len(_lessons())
        if SCAN is not None:
            _dump(f'protected-{session}.json', {'t': time.time(), 'files': SCAN})
        w.append(session)
        started[session] = time.time()
        names[session] = name.strip()
        rm = _load('ram.json')   # the round's memory use is counted from here
        rm.setdefault('base', {}).pop(session, None)
        m = _mem()
        if m:
            rm['base'][session] = m[1]
        _dump('ram.json', rm)
        for f in ('commands.json', 'said.json'):   # these belong to one round
            log = _load(f)
            if log.pop(session, None):
                _dump(f, log)
    else:
        if session not in r.get('working', []):
            print('no round was working for this session: nothing to end')
            return 0
        t0 = started.get(session)   # absent for a round started before this rule: let it end
        st = _load('stamp.json')
        x = _live(st, session) or {'items': {}, 'men': {}}
        left = [i for i, it in x['items'].items() if it['stage'] not in OVER]
        if left:
            print(f"ROUND END REFUSED: unfinished: {', '.join(left)}. `crew` says who does them, or the user cancels them (`ask cancel <task>`).")
            return 1
        stop = _guard_folders(x, session)
        _save_stamp(st)
        if stop:
            print('ROUND END REFUSED: ' + _stopped(x))
            return 1
        why = _copies_left(x, ' '.join(unmerged.split()))
        if why:
            print(f'ROUND END REFUSED: {why}')
            return 1
        if x.get('small'):   # nothing was built: no audit, no report
            for d in (started, names, les0):
                d.pop(session, None)
            _dump('round.json', {'working': w, 'started': started, 'names': names, 'lessons0': les0})
            print('round ENDED, nothing was built. ' + _quiet(x))
            return 0
        why = _final_bad(x)
        if why:
            print(f'ROUND END REFUSED: {why}')
            return 1
        if 'waste' not in x:   # found once, so the numbers do not move while they are explained
            x['waste'] = _wasters(x, t0 or time.time(), session)
            _save_stamp(st)
        open_ = [w for w in x['waste'] if not w.get('why')]
        if open_:
            print('ROUND END REFUSED: say of each time waster why it happened and what changes, one command each:\n'
                  + '\n'.join(f"{w['id']}: {_min(w['min'])} min of {w['of']}: {w['what']}" for w in open_)
                  + f'\ngate.py waste <{open_[0]["id"]}> --cause <{"|".join(CAUSES)}> --why "<why it took so long, from the notes>" --now "<what is done differently>"\n'
                  'Cause prompt, when the user\'s own wording cost the time (unclear, too wide, a file or a limit not named, changed halfway): add '
                  '--quote "<their exact words>" --say "<how to word it next time>". Only when it is true: the quote is checked.')
            return 1
        tag = f"- [{names.get(session, '')}]"
        fresh = any(l.startswith(tag) for l in _lessons()[les0.get(session, 0):]) if names.get(session) else (
            os.path.exists(LESSONS) and os.path.getmtime(LESSONS) > (t0 or 0))
        if t0 and not fresh and not nothing_lost.strip():
            print('ROUND END REFUSED: no lesson was written under this round\'s name since it started. Every loss in the ledger (a job sent back, a helper that waited, '
                  'a false report, a fault of your own) becomes `gate.py lesson --round .. --wrong .. --now ..`; '
                  'a loss a script can catch also becomes a gate rule with a test. Truly no loss: --nothing-lost "<why>".')
            return 1
        if x.get('board'):
            why = _say_bad(x)
            if why:
                print(f'ROUND END REFUSED: {why}')
                return 1
            x['ended'] = time.time()
            if x.get('disk'):
                left = _size(x['joined'])
                x['disk'].update(left=left, joined=max(left, x['disk']['joined']), free1=_free(x['joined']))
        x['closed'] = {'name': names.get(session, ''), 't0': t0, 'fresh': _lessons()[les0.get(session, 0):], 'tag': tag}
        _save_stamp(st)
        import shutil
        shutil.rmtree(os.path.join(x.get('board') or STATE, 'jobs', 'joins'), ignore_errors=True)   # what the files held before each join
        started.pop(session, None)
        names.pop(session, None)
        les0.pop(session, None)
    _dump('round.json', {'working': w, 'started': started, 'names': names, 'lessons0': les0})
    if what == 'start':
        print('round WORKING: no new task until `round end`')
        return look(session)
    print('round ENDED: new tasks may be planned\nAPPEND THIS to rounds.md, every <n> filled in (not shown to the user):\n' + _report(x, *x['closed'].values())[1])
    _send(x, session)
    return 0


def _report(x, name, t0, fresh, tag):
    """The round's report, complete and in one shape: every heading every time, in this order. Returns (what the user gets, the rows for rounds.md)."""
    real = f"{(x.get('ended', time.time()) - t0) / 60:.0f} min" if t0 else 'not measured'
    waste, say = x.get('waste', []), x.get('say') or {'now': '', 'proof': {}, 'not_proven': [], 'next': [], 'your_turn': ''}
    wrong = [re.sub(r'^- \[.*?\] WRONG: (.*?) \| NOW: (.*)$', r'\1 -> \2', l) for l in fresh if l.startswith(tag)]
    wrong = [l for l in wrong if not any(l.startswith(f"{w['what']}: ") for w in waste)]
    items, rows, by = x['items'], '', {}
    cell = lambda t: str(t).replace('|', '/')
    points, cover = [], [f"{k} by {it['covered']}" for k, it in items.items() if it.get('covered')]
    for i in _tasks(items):
        fam = {k: v for k in _family(items, i) for v in (_verdict(items[k]),) if v != 'split'}
        of = lambda w: [k for k, v in fam.items() if v == w]
        few = lambda ks: ', '.join(ks[:4]) + (f' and {len(ks) - 4} more' if len(ks) > 4 else '')
        left = of('open')
        result = ('cancelled by you' if fam and set(fam.values()) == {'cancelled'} else f"not done: {few(of('not done'))}" if of('not done') else
                  f"waits for you: {few(of('owner'))}" if of('owner') else f"done, {len(left)} open point{'s' * (len(left) > 1)}" if left else
                  f"covered by {', '.join(dict.fromkeys(items[k]['covered'] for k in of('covered')))}" if of('covered') and all(v == 'covered' or 'of' in items[k] for k, v in fam.items()) else 'done')
        points += [f"{k}{' (not done)' if v == 'not done' else ''}: {_brief(items[k]['open'])}" for w in ('not done', 'owner', 'open') for k, v in fam.items() if v == w]
        rows += f"| {i} | {result} | {len(fam)} | {cell(say['proof'].get(i, ''))} |\n"
    points += [f"{k}: {_brief(it['open'])}" for k, it in items.items() if ('lanes' in it or 'tie' in it) and it.get('open')]
    for i, it in items.items():
        for l in it['log']:
            by.setdefault(l['by'], []).append((i, l['min']))
    part = lambda head, ls: f'\n**{head}:**' + (''.join(f'\n- {l}' for l in ls) or ' none.') + '\n'
    times, chain = _clock(x, t0)
    lanes = lambda k, by_: len({it[by_] for it in items.values() if k in it and it['stage'] == 'done' and (k == 'lanes' or 'lanes' not in it)})
    return (f"## Round {name}: report\n{say['now']}\n\n| Task | Result | Jobs | Proof |\n|---|---|---|---|\n{rows}"
            + part('Open points', points) + part('Covered by another job', [', '.join(cover)] if cover else [])
            + f"\n**Checked by Opus:** {lanes('of', 'from')} task{'s' * (lanes('of', 'from') != 1)}, put into the new program in {lanes('lanes', 'what')} merge{'s' * (lanes('lanes', 'what') != 1)}.\n"
            + _seams(x) + '\n**Copies:** ' + (f"the test copy stays in {x['joined']}, not in the real program yet: {x['unmerged']}" if x.get('unmerged') else 'none left.') + _disk_line(x) + '\n'
            + _final_line(x) + part('Not proven', say['not_proven'])
            + f'\n**Time:** {real}. **Helpers:** {len(by)}.\n{times}'
            + '\n**Time wasters:**' + (''.join(f"\n{n}. **{cell(w['what'])}** ({_min(w['min'])} min of {w['of']})\n   - **Why:** {w['why'].rstrip('.')}.\n   - **Next time:** {w['now'].rstrip('.')}."
                                               for n, w in enumerate(waste, 1)) or f' none of {WASTE_MIN} min or more.') + '\n'
            + part('Your prompts', [f"You wrote \"{w['quote']}\". That cost {_min(w['min'])} min. Better: \"{w['say']}\"" for w in waste if w['cause'] == 'prompt']
                   or ['nothing in your wording cost time'])
            + part('What else went wrong, and what changes', wrong) + part('Waiting for the next round', say['next'] + [_brief(f"{r['id']}: {r['what']}") for r in x.get('next', [])[:NEXT_MAX]]
                   + ([f"and {len(x['next']) - NEXT_MAX} more in {_notes(x, 'next', 'round', 'json')}"] if len(x.get('next', [])) > NEXT_MAX else [])) + f"\n**Your turn:** {say['your_turn'] or 'nothing.'}",
            '| round | helper | effort | jobs | min at work | tokens k |\n|---|---|---|---|---|---|\n'
            + '\n'.join(f"| {name} | {p} | {EFFORT} | {', '.join(i for i, _ in js)} | {sum(m for _, m in js):.0f} | <n> |" for p, js in by.items())
            + chain)


def _tasks(items):
    return dict.fromkeys(it['from'] for it in items.values() if 'lanes' not in it and 'tie' not in it)


def _say_file(x):
    return os.path.join(x['board'], 'jobs', 'report.json').replace(chr(92), '/')


def _say_bad(x):
    """Read the dispatcher's own words for the report into the plan; why they cannot be used ('' = they can)."""
    f, tasks = _say_file(x), list(_tasks(x['items']))
    blank = {'now': '', 'proof': dict.fromkeys(tasks, ''), 'not_proven': [], 'next': [], 'your_turn': ''}
    if not os.path.exists(f):
        os.makedirs(os.path.dirname(f), exist_ok=True)
        with open(f, 'w', encoding='utf-8') as h:
            json.dump(blank, h, indent=1, ensure_ascii=False)
    try:
        with open(f, encoding='utf-8-sig') as h:
            d = json.load(h)
    except (OSError, ValueError) as e:
        return f'{f} could not be read: {e}'
    text = lambda v, n: isinstance(v, str) and len(v) <= n and not re.search(r'[\r\n]|<[^<>]+>', v)
    proof = d.get('proof') if isinstance(d, dict) else None
    last = max((l['t1'] for it in x['items'].values() for l in it['log']), default=0)
    bad = ('it is older than the last job of this round: write it anew' if os.path.getmtime(f) < last - 2 else
           'it is not the printed form' if not isinstance(d, dict) or set(d) != set(blank) or not isinstance(proof, dict) else
           f"proof is asked for exactly these: {', '.join(tasks)}" if set(proof) != set(tasks) else
           '"now" is empty or over 300 characters: what the user has now and where, in one or two sentences' if not text(d['now'], 300) or not d['now'].strip() else
           next((f'the proof of {k} is empty or over {SAY_MAX} characters' for k, v in proof.items() if not text(v, SAY_MAX) or not v.strip()), '') or
           next((f'"{k}" is a list of single lines, each at most {SAY_MAX} characters ([] = none)' for k in ('not_proven', 'next')
                 if not isinstance(d[k], list) or not all(text(v, SAY_MAX) and v.strip() for v in d[k])), '') or
           ('' if text(d['your_turn'], 300) else '"your_turn" is one line of at most 300 characters ("" = nothing): what the user tries or decides'))
    if bad:
        return (f'the report needs your words in {f}: {bad}. Plain language, one line each: "now" (what the user has now), "proof" per task (what was seen or '
                'measured), "not_proven", "next" (left for the next round), "your_turn". The gate writes all the rest.')
    x['say'] = d
    return ''


def _send(x, session):
    """Print the finished report; the Stop hook checks that it goes out as it is."""
    c = x['closed']
    text = _report(x, *c.values())[0]
    owed = _load('owed.json')
    owed[session] = {'text': text, 'tries': 0}
    _dump('owed.json', owed)
    print(f'THE REPORT. It is your whole last message, word for word, with nothing before or after it:\n{text}\n'
          f'END OF THE REPORT. Something in it is wrong or changes later: edit {_say_file(x)}, run `report`, send what it prints.')


def report_cmd(session):
    st = _load('stamp.json')
    x = _live(st, session) or next((x for x in reversed(st.get('plans', [])) if x.get('session') == session and x.get('closed')), None)
    why = 'this session has no round to report on' if not x else _say_bad(x)
    if why:
        print(f'REPORT REFUSED: {why}')
        return 1
    _save_stamp(st)
    if x.get('closed'):
        _send(x, session)
    else:
        print('The words are taken. `round end` prints the report.')
    return 0


def _stop(data, sid):
    """The main session ends its turn: a report goes out word for word, and a working round stays quiet."""
    msg, flat = str(data.get('last_assistant_message') or ''), lambda t: ' '.join(t.split())
    owed = _load('owed.json')
    o = owed.get(sid)
    if o:
        o['tries'] += 1
        if flat(msg) == flat(o['text']) or o['tries'] > SEND_TRIES:   # never a loop: after that it goes out as it is
            owed.pop(sid)
        _dump('owed.json', owed)
        return '' if sid not in owed else ('The round report did not go out word for word, so rounds cannot be compared. Your whole next message is exactly this text, '
                                           f"with nothing before or after it:\n{o['text']}")
    x = _live(_load('stamp.json'), sid)
    if not x or data.get('stop_hook_active') or x.get('small') or all(it['stage'] in OVER for it in x['items'].values()):
        return ''
    if len(msg) > QUIET_MAX and not _load('spoke.json').get(sid):
        return f'That message was too long for a working round: every update looks the same. Do not repeat it. Every update is the UPDATE line, here: {_update(x, sid)}\nWrite that line, then run `watch` in the foreground.'
    # round pt20: every helper that ended woke the session, and 53 of 70 turns said only "-"; notices that come while `watch` runs need no turn of their own
    return '' if x.get('stop') or not _at_work(x) else 'Jobs are open and helpers work: do not end your turn. Run `watch` in the foreground, without a word. What you wrote went out: do not repeat it.'


def _update(x, sid):
    """The one line the user gets during a round."""
    r, jobs = _load('round.json'), [it['stage'] for i, it in x['items'].items() if it['stage'] not in ('split', 'cancelled')]
    left, t0 = re.search(r'ABOUT (\d+) MIN', _left(x)), r.get('started', {}).get(sid)
    return (f"**Round {r.get('names', {}).get(sid, '')}, {_min((time.time() - (t0 or time.time())) / 60)} min in:** {jobs.count('done')} of {len(jobs)} jobs done, "
            f"{_at_work(x)} helpers at work, " + (f'about {left[1]} min left.' if left else 'time left not known yet.'))


def _verdict(it):
    """What became of one job: the word of the last level that had it, never an older note."""
    if it['stage'] in ('cancelled', 'split') or it['stage'] == 'owner' and it.get('open'):   # its question answered: judged like any other
        return it['stage']
    return ('covered' if it.get('covered') else 'done') if not it.get('open') else 'not done' if it.get('short') else 'open'


def _brief(t):
    t = ' '.join(re.sub(r'^(scout|build|audit|merge)(, NOT JOINED)?: ', '', t).split())
    return t if len(t) <= 160 else t[:157].rsplit(' ', 1)[0] + '...'


def _final_line(x):
    f = x.get('final')
    return '' if not f else (f"\n**Final audit:** tests {f['tests']}" + (f" ({f['despite']})" if f['despite'] else '')
                             + f"; used by hand: {f['used']}; " + (f"built: {f['built']}" if f['built'] else f"not built: {f['nobuild']}") + '\n'
                             + (f"**Changed in the program after it was put in:** {x['put_in_later'][0]} files ({', '.join(x['put_in_later'][1])}{', ...' if x['put_in_later'][0] > 5 else ''})\n" if x.get('put_in_later', [0])[0] else ''))


def _clicks(t):
    """Why this is no proof that the thing works for a person ('' = it is one). `none: <why>` is honest, and stays an open point."""
    if re.match(r'none\W+\w', t, re.I):
        return ''
    if re.search(r'evaluate|dispatchevent|\.\w+\(|\w\(\)', t, re.I):
        return 'a script call is not a click: the way a person takes it, with the real mouse and keys'
    return '' if len([p for p in re.split(r'->|\u2192', t) if p.strip()]) > 2 else 'name every click, from the first button to what is then seen: <first button> -> <next> -> <result>'


def _final_bad(x):
    """Why the final audit is not proven ('' = it is, or there was nothing to prove). Also after `final`: a later change needs a new one."""
    f, last = x.get('final'), max([os.path.getmtime(os.path.join(x['joined'], n)) for n in _held(x['joined'])], default=0)
    if not x.get('joins'):
        return ''
    if not f:
        return ('the final audit is not proven yet. All tests run to their end on the finished program, it was used by hand, and it was rebuilt: '
                + _call(x, 'final', '--tests <log>', '--used "<first button> -> .. -> <result>"', '--built <file>'))
    return f"the test copy changed at {_at(last)}, after the tests of the final audit ({_at(f['t'])}). Run them again, then `final` again" if last > f['t'] + 1 else ''


def final(a, session):
    """The dispatcher's proof of the final audit: a finished test log, the clicks, the built program. What it can be measured by, is."""
    st = _load('stamp.json')
    x = _live(st, session) or {'items': {'': {'stage': 'build', 'log': []}}}
    log, used, built, no, despite = (_opt(a, f'--{k}').strip() for k in ('tests', 'used', 'built', 'no-build', 'despite'))
    log = log or x.get('tests', '')   # the last merge ran them on everything
    ended = max((l['t0'] for it in x['items'].values() for l in it['log'] if l['stage'] == 'merge'), default=0)   # work gets in by a merge only; what is changed after it, _final_bad sees
    none = NO_TESTS.match(log) and NO_TESTS.match(x.get('tests', ''))
    code = '0' if none else _log_end(log)
    why = ('jobs are left' if any(it['stage'] not in OVER for it in x['items'].values()) else
           'the last merge ran only the tests of its own part: run all of them on the new program, and name the log with --tests' if not log and x.get('landed') else
           f'--tests names the saved output of the tests; {log or "nothing"} is no file' if not none and not os.path.isfile(log) else
           f'{log} does not end with a line EXIT <code>: the tests are still running, or were cut off. Run them as: <tests> > log 2>&1; echo "EXIT $?" >> log' if code is None else
           f'{log} is older than the last merge: run the tests on the finished whole' if not none and os.path.getmtime(log) < ended else
           f'the tests ended with EXIT {code}: fix it, or say with --despite which fail and why they may' if code != '0' and not despite else
           f'--used: {_clicks(used) or "what did you click?"}' if not used or _clicks(used) else
           '--built names the program that was built, or --no-build says why none is' if not (built or no) else
           f'{built} is no file' if built and not os.path.exists(built) else
           f'{built} is older than the last merge: it was not rebuilt' if built and not os.path.isdir(built) and os.path.getmtime(built) < ended else '')
    if not why:
        x['final'] = {'t': time.time() if none else os.path.getmtime(log), 'tests': log if none else f'ended with EXIT {code}', 'used': ' '.join(used.split()), 'built': built, 'nobuild': no, 'despite': despite}
        why = _final_bad(x)
    if why:
        print(f'FINAL REFUSED: {why}')
        return 1
    x.pop('waste', None)   # the time of this audit counts too
    _save_stamp(st)
    print('The final audit is on file. Now `round end`.')
    return 0


# ---- folders nobody may change
SCAN, BASE = None, {}   # what the protected folders hold now; read before the lock is taken, because it can take seconds


def _scan(roots):
    """{file: [size, date]} of everything in these folders; "!folder" leaves one out."""
    out = {}
    skip = {_real(r[1:]) for r in roots if r.startswith('!')}
    todo = [_real(r) for r in roots if not r.startswith('!')]
    while todo:
        d = todo.pop()
        if d in skip:
            continue
        try:
            with os.scandir(d) as es:
                for e in es:
                    if e.is_dir(follow_symlinks=False):
                        todo.append(os.path.normcase(e.path))
                    else:
                        v = e.stat(follow_symlinks=False)
                        out[os.path.normcase(e.path)] = [v.st_size, v.st_mtime]
        except OSError:
            continue
    return out


def _look_first(a):
    """The commands that check the protected folders, or end a merge, read the files here, before the lock."""
    global SCAN, BASE
    if a[:1] in (['done'], ['crew'], ['round']):
        sid = _opt(a, '--session')
        x = next((x for x in reversed(_load('stamp.json').get('plans', [])) if x.get('session') == sid and x.get('go')), {})
        SCAN = _scan(x['protected']) if x.get('protected') else None
        BASE = _load(f'protected-{sid}.json') if SCAN is not None and a[1:2] != ['start'] else {}
        for t in x.get('items', {}).get((a[2:3] or [''])[0], {}).get('lanes', ()) if a[0] == 'done' else ():
            for n in _inside_names(_lane_dir(x, t)):
                _equal(os.path.join(_lane_dir(x, t), n), os.path.join(_area(x, a[2]), n))


def _guard_folders(x, session):
    """Compare the protected folders with how they were when the round started. A change stops the round; put back, it goes on."""
    if SCAN is None:
        return False
    base, now = BASE, time.time()
    if base.get('t') != x.get('base_t', base.get('t')):   # the user kept a change after this command had read the list
        base = _load(f'protected-{session}.json')
    if 'files' not in base:
        return False
    was = base['files']
    merged = x.get('merged', {})   # put there by the merge, and seen by `compare`
    diff = [p for p in {*was, *SCAN} if was.get(p) != SCAN.get(p) and not (p in merged and merged[p] == SCAN.get(p))]
    if diff and x.get('stop') and _yes(session, 'protected'):
        _dump(f'protected-{session}.json', {'t': now, 'files': SCAN})
        x['base_t'] = now
        diff = []
    if x.get('put_in'):   # all of it is in there, and `compare` saw it: from then on the program is built where it lives. Another protected folder inside it stays guarded
        root = x['put_in'] + os.sep
        own = [r + os.sep for r in map(_real, (r for r in x['protected'] if not r.startswith('!'))) if (r + os.sep).startswith(root) and r + os.sep != root]
        built = [p for p in diff if p.startswith(root) and not any(p.startswith(r) for r in own)]
        x['put_in_later'] = [len(built), [os.path.basename(p) for p in sorted(built)[:5]]]   # no alarm, but the report says it
        diff = [p for p in diff if p not in built]
    if not diff:
        stop = x.pop('stop', None)
        x['clean'] = now
        for i, h in x['men'].items() if stop else ():
            if h.get('item'):
                h['t'] += now - stop['t']   # the time it stood still is nobody's work
            if h.pop('halted', None):
                h.update({'state': 'woken', 'told': False, 'stop': True, 'for': h.get('item')})
        return False
    if not x.get('stop'):
        t0 = x.get('clean') or base['t']
        # when each file was written; a date from before the round says nothing, so then it is the whole time since the last look
        spans = [(d, d) if t0 - 1 <= d <= now + 1 else (t0, now) for p in diff for d in (SCAN.get(p, [0, 0])[1],)]
        lo, hi = min(p[0] for p in spans), max(p[1] for p in spans)
        at = {k: f"{k} ({it['holder']})" for k, it in x['items'].items() if it.get('holder') and x['men'][it['holder']]['t'] <= hi}
        at.update({k: f"{k} ({l['by']})" for k, it in x['items'].items() for l in it['log'] if l['t0'] <= hi and l['t1'] >= lo})
        x['stop'] = {'t': now, 'n': len(diff), 'lo': lo, 'hi': hi, 'jobs': list(at.values()), 'some': [
            f"{p} ({'gone' if p not in SCAN else 'new' if p not in was else 'changed'})" for p in sorted(diff)[:8]]}
    return True


def _stopped(x):
    q = x['stop']
    return (f"ROUND STOPPED: {q['n']} file{'s' * (q['n'] > 1)} in a protected folder changed, {_at(q['lo'])} to {_at(q['hi'])}. At work then: {', '.join(q['jobs']) or 'no helper'}.\n  "
            + '\n  '.join(q['some']) + (f"\n  and {q['n'] - len(q['some'])} more" if q['n'] > len(q['some']) else ''))


def _linked(p):
    """A link or a junction: what lies behind it belongs to somebody else, so it is never walked into."""
    try:
        return os.path.islink(p) or getattr(os.lstat(p), 'st_reparse_tag', 0) == 0xA0000003
    except OSError:
        return False


def _held(root):
    """The files a copy really holds, as names inside it."""
    for d, ds, fs in os.walk(root) if not _linked(root) else ():
        ds[:] = [n for n in ds if n not in ('__pycache__', '.git') and not _linked(os.path.join(d, n))]
        yield from (os.path.relpath(os.path.join(d, n), root) for n in fs if not _linked(os.path.join(d, n)))


def _equal(p, q):
    try:
        a, b = os.stat(p), os.stat(q)
        return a.st_size == b.st_size and _alike(p, q, a.st_mtime_ns, b.st_mtime_ns)
    except OSError:
        return False


@functools.lru_cache(None)
def _alike(p, q, *_):
    """Two files of one size, byte by byte. Kept with their dates, so what is read before the lock is not read again under it."""
    with open(p, 'rb') as f, open(q, 'rb') as g:
        while True:
            c = f.read(2 ** 20)
            if c != g.read(2 ** 20):
                return False
            if not c:
                return True


def _needless(root, real, names=None):
    """Files of a copy that are the same as the original (it stops at SAME_MAX + 1)."""
    out = []
    for n in names if names is not None else _held(root):
        if _equal(os.path.join(root, n), os.path.join(real, n)):
            out.append(n)
            if len(out) > SAME_MAX:
                break
    return out


def _some(names):
    return f"{', '.join(names[:5])}{' and more' if len(names) > 5 else ''}"


def _lane_dir(x, lane=''):
    return x['joined'].rstrip('/') + '_lanes' + (f'/{lane}' if lane else '')


def _area(x, i):
    """The folder this job's work goes into: the copy of its lane or of its group of lanes, or the new program."""
    return x['joined'] if x['items'][i].get('whole') else _lane_dir(x, x['items'][i]['from'])


def _work(x, i=''):
    return x['joined'].rstrip('/') + '_work' + (f'/{i}' if i else '')


def _drop():
    """Delete the work copies of joined jobs. After the lock: a big one takes a while. A link in it goes, what it points to stays."""
    import shutil

    def writable(f, p, _):
        os.chmod(p, 0o700)
        f(p)
    for p in DROP:
        try:
            shutil.rmtree(p, **{'onexc' if sys.version_info >= (3, 12) else 'onerror': writable})
        except OSError as e:
            print(f'YOUR WORK COPY {p} IS NOT GONE YET ({e}): stop what still uses it and delete it yourself, or `round end` is refused.')
        try:
            os.rmdir(os.path.dirname(p))   # the last one takes the folder along
        except OSError:
            pass


def _copies_left(x, unmerged):
    """Why the round's copies stop its end ('' = none is left, or the test copy is the only place that holds the work)."""
    if not x.get('real'):   # a round from before this rule, or none
        return ''
    for w in (_work(x), _lane_dir(x)):
        left = sorted(os.listdir(w)) if os.path.isdir(w) else []
        if left:
            return (f"{len(left)} cop{'ies are' if len(left) > 1 else 'y is'} left in {w}: {_some(left)}. A joined or cancelled job: delete its copy. "
                    'One that never got joined holds the only copy of that work: finish it, or delete it when nothing in it is worth keeping.')
    held = list(_held(x['joined']))
    if not held:
        x.pop('unmerged', None)
        return ''
    same = _needless(x['joined'], x['real'], held)
    if same:
        return (f"the test copy {x['joined']} holds files that are the same in the real program: {_some(same)}. All merged (`compare` says so): delete the whole folder. "
                'Not merged yet: delete these files.')
    if not unmerged:
        return (f"the test copy {x['joined']} still holds {len(held)} file{'s' * (len(held) > 1)} the real program does not have: {_some(held)}. Merge them, `compare`, delete the folder. "
                'Only when the user has not agreed to put it into the real program yet: --unmerged "<why>". The report tells them.')
    x['unmerged'] = unmerged
    return ''


def _gone(x, root=''):
    """What the round takes out of the program: a copy of only the changed files cannot show it, so it is a list."""
    return [n.strip() for n in _lines(os.path.join(root or x['joined'], DELETED)) or [] if n.strip()]


def compare(real, session):
    """Every file of the test copy that the real program does not hold, by content and never by date. A merge script that skips a kind of file shows here."""
    x = _live(_load('stamp.json'), session)
    real = real or (x or {}).get('real', '')
    if not x or not os.path.isdir(real) or not os.path.isdir(x['joined']):
        print('COMPARE REFUSED: ' + ('no round of this session is working' if not x else f"{x['joined'] if os.path.isdir(real) else real or 'nothing'} is no folder"))
        return 1
    held, out_ = [n for n in _held(x['joined']) if n != DELETED], _gone(x)
    kinds = (('MISSING in the real folder', [n for n in held if not os.path.exists(os.path.join(real, n))]),
             ('DIFFERENT', [n for n in held if os.path.exists(os.path.join(real, n)) and not _equal(os.path.join(x['joined'], n), os.path.join(real, n))]),
             (f'STILL THERE, though {DELETED} names it', [n for n in out_ if os.path.exists(os.path.join(real, n))]))
    f = _notes(x, 'compare', 'all', 'txt')
    os.makedirs(os.path.dirname(f), exist_ok=True)
    with open(f, 'w', encoding='utf8') as out:
        out.write('\n'.join(f'{k}: {p}' for k, ps in kinds for p in sorted(ps)))
    print('\n'.join(f"{k}: {len(ps)}" + ''.join(f'\n  {p}' for p in sorted(ps)[:15]) + (f'\n  and {len(ps) - 15} more' if len(ps) > 15 else '') for k, ps in kinds)
          + f'\nThe whole list: {f}')
    if any(ps for _, ps in kinds):
        return 1
    now = {}
    for n in held + out_:   # these changes of a protected folder are the merge itself
        p = os.path.normcase(os.path.join(_real(real), n))
        now[p] = [os.path.getsize(p), os.stat(p).st_mtime] if os.path.isfile(p) else None
    with _lock(60):
        st = _load('stamp.json')
        x = _live(st, session)
        x.setdefault('merged', {}).update(now)
        if all(it['stage'] in OVER for it in x['items'].values()) and _real(real) == _real(x['real']):
            x['put_in'] = _real(real)
        _save_stamp(st)
    print(f"All {len(held)} files are in {real}. Delete {x['joined']} once every place that needs them has them.")
    return 0


def _min(m):
    return f'{m:.0f}' if m >= 10 else f'{m:.1f}'


def _short(cmd):
    """What a command does, in one readable line: without its leading `cd` and settings, and with file names instead of whole paths."""
    cmd = re.sub(r'^(\s*(cd\s+("[^"]*"|\S+)|\w+=("[^"]*"|[^\s;&"]*))\s*(&&|;|\n)\s*)+', '', cmd)
    cmd = re.sub(r'"[^"\n]*[/\\]([^"/\\\n]+)"', r'\1', cmd)
    return ' '.join(re.sub(r'(?<![\w.])[\w.~$:-]*[/\\](?:[\w.~$-]+[/\\])*(?=[\w.$-])', '', cmd).split())[:80].replace('|', '/')


PARTS = ('before the first helper worked', 'scouting', 'agreeing on the shared info', 'building', 'waiting for a turn at a shared file', 'waiting: every ticked place was taken',
         'waiting: a helper was not launched or woken yet', 'checking the lanes', 'merging into the new program', 'after the last job: final audit and report, by the main session')
NEXT_MAX = 12   # finds the report names one by one; the others are in the file
SAME_MAX = 20   # unchanged files a work copy may hold before `join` is refused: a tool may want a few beside it (a guess, not measured)
DISK_GB = 10   # free space a round needs until the user sets it (a guess, not measured)
DELETED = '_deleted.txt'   # in the test copy: the files the round takes out of the program, one path per line
NO_TESTS = re.compile(r'none\W+\w', re.I)   # a program without tests: "none: <why>", said at the merge
DROP = []   # work copies to delete once the state is saved
JOB_MAX = 30    # minutes on one job before its builder is told to join what works (the user, 2026-12-22: a round is under an hour)
CHECK_MAX = 15   # minutes on the check of one lane before its Opus is told to finish (the owner, 2026-12-22: light and quick; the number is a guess)
ONE_AGENT = 7   # separate changes one agent does alone: builders of om1, pt18 and r11 did 5, 7 and 11 each (medians)
SAY_MAX, QUIET_MAX, SEND_TRIES = 200, 400, 2   # characters of a line in the report, of a message in a working round; how often a changed report is sent back


def _spent(x, t0, now):
    """The minutes from the start of the round to now, and what each of them waited for: walked back from the job that ended last,
    each time to the job that had to end before it. The parts add up to the whole. Returns ({part: minutes}, the jobs on that chain)."""
    logs = [{**l, 'id': i} for i, it in x['items'].items() for l in it['log']]
    parts, chain, end = {}, [], now

    def add(k, sec):
        parts[k] = parts.get(k, 0) + max(0, sec) / 60
    e, part = max(logs, key=lambda l: l['t1'], default=None), 'after the last job: final audit and report, by the main session'
    while e:
        chain.append(e)
        add(part, end - e['t1'])
        add('waiting for a turn at a shared file', e['line'])
        add({'scout': 'scouting', 'tie': 'agreeing on the shared info', 'build': 'building', 'audit': 'checking the lanes', 'merge': 'merging into the new program'}[e['stage']],
            e['t1'] - e['t0'] - e['line'])
        end, mid = e['t0'], (e['ready'] + e['t0']) / 2
        full = sum(l['t0'] <= mid < l['t1'] for l in logs) >= x.get('cap', _at_once())
        part = 'waiting: every ticked place was taken' if full else 'waiting: a helper was not launched or woken yet'
        e = max((l for l in logs if l['t1'] <= max(e['ready'], t0) and l['t1'] < e['t1']), key=lambda l: l['t1'], default=None)
    add('before the first helper worked' if chain else part, end - t0)
    return parts, chain[::-1]


def _wasters(x, t0, session):
    """What cost time without need, measured, the biggest first: [{'id', 'what', 'min', 'of'}]."""
    parts, chain = _spent(x, t0, time.time())
    out = [(m, 'the round', k) for k, m in parts.items() if k.startswith(('waiting: ', 'before'))]
    logs = [{**l, 'id': i} for i, it in x['items'].items() for l in it['log']]
    out.append((sum(l['line'] for l in logs) / 60, 'helper time', 'waiting for a turn at a shared file'))
    for e in chain:
        same = [l['min'] for l in logs if l['stage'] == e['stage'] and l['id'] != e['id']]
        mid = sum(same) / len(same) if same else 0
        if len(same) > 1 and e['min'] > 2 * mid:
            out.append((e['min'] - mid, 'the round', f"{e['id']} took {_min(e['min'])} min to {e['stage']}, the others {_min(mid)} on average"))
    cmds = {}
    for sec, c in _load('commands.json').get(session, []):
        cmds.setdefault(c, []).append(sec / 60)
    out += [(sum(v), 'helper time', f'the command `{c}` ran {len(v)} times over {SLOW_MS // 1000} s') for c, v in cmds.items()]
    out += [(sec / 60, 'helper time', what) for what, sec in x.get('lost', [])]
    for i, it in x['items'].items():
        m = sum(l['min'] for l in it['log'])
        out += [(m, 'helper time', f'{i} was already done before the round')] if it.get('empty') else []
    top = sorted((w for w in out if w[0] >= WASTE_MIN), key=lambda w: -w[0])[:WASTE_TOP]
    return [{'id': f'W{n}', 'what': what, 'min': m, 'of': of} for n, (m, of, what) in enumerate(top, 1)]


def waste(wid, session, cause, why, now, quote, say):
    """The dispatcher explains one measured time waster; it becomes a lesson too."""
    st = _load('stamp.json')
    x = _live(st, session) or {}
    w = next((w for w in x.get('waste', []) if w['id'] == wid.upper()), None)
    flat = lambda t: ' '.join(t.split()).casefold()
    bad = ('run `round end` first: it names them W1, W2, ...' if not w else
           f'--cause is one of {", ".join(CAUSES)}' if cause not in CAUSES else
           'needs --why "<why it took so long>" and --now "<what is done differently>"' if not (why.strip() and now.strip()) else
           'cause prompt needs --quote "<the user\'s exact words>" and --say "<how to word it next time>"' if cause == 'prompt' and not (quote.strip() and say.strip()) else
           'the user did not write that: --quote is copied from their words, letter by letter. Their wording is not to blame? Then another cause.'
           if cause == 'prompt' and not any(flat(quote) in flat(t) for t in (x.get('words', ''), *_load('said.json').get(session, []))) else '')
    if bad:
        print(f'WASTE REFUSED: {bad}')
        return 1
    again = bool(w.get('why'))
    w.update(cause=cause, why=' '.join(why.split()), now=' '.join(now.split()), quote=' '.join(quote.split()), say=' '.join(say.split()))
    _save_stamp(st)
    left = [v['id'] for v in x['waste'] if not v.get('why')]
    print(f"{w['id']} explained. " + (f"Left: {', '.join(left)}." if left else 'All explained: run `round end`.'))
    return 0 if again else lesson(_load('round.json').get('names', {}).get(session, ''), f"{w['what']}: {_min(w['min'])} min of {w['of']}, because {w['why']}", w['now'])


def _clock(x, t0):
    """The report's part on time: (where it went, the longest chain for rounds.md)."""
    if not t0:
        return '', ''
    parts, chain = _spent(x, t0, x.get('ended', time.time()))
    whole = sum(parts.values()) or 1
    by = {m: sum(l['min'] for it in x['items'].values() for l in it['log'] if x['men'][l['by']]['model'] == m) for m in NAMES}
    line_all = sum(l['line'] for it in x['items'].values() for l in it['log']) / 60
    line = ' -> '.join(f"{e['id']} {e['stage']} {_min(e['min'])}" + (f" (+{_min(e['line'] / 60)} in line)" if e['line'] >= 6 else '') for e in chain)
    return ('\n**Where the time went** (what held up the end; adds up to the whole round):\n| What | Min | Share |\n|---|---|---|\n'
            + ''.join(f'| {k} | {_min(parts.get(k, 0))} | {parts.get(k, 0) / whole:.0%} |\n' for k in PARTS)
            + f"\n**All helpers together:** {', '.join(f'{NAMES[m]} {_min(v)} min' for m, v in by.items())}; {_min(line_all)} min of it in line for a shared file.\n",
            f'\nThe longest chain: {line}' if chain else '')


def cancel(task, session):
    """`task` is a task or a job of the round, or the plan's own name (all of it)."""
    st = _load('stamp.json')
    of = next((x['items'][task] for x in st.get('plans', []) if x.get('session') == session and not x.get('closed') and task in (x.get('items') or {})), {})
    if 'lanes' in of:
        print(f"CANCEL REFUSED: {task} only puts {', '.join(of['lanes'])} together. Name the task that is not wanted")
        return 1
    task = of['from'] if 'of' in of else task   # its check: the whole task
    hit = [(x, [i for i in x['items'] if task == x['task'] or i in _family(x['items'], task)])
           for x in st.get('plans', []) if x.get('session') == session and x.get('items') and not x.get('closed')]
    if not any(ids for _, ids in hit):
        print(f"CANCEL REFUSED: '{task}' is no task, job or plan of this session")
        return 1
    if not _yes(session, 'cancel', task):
        print(f"CANCEL REFUSED: cancelling is the user's call. {_how('cancel', task)}")
        return 1
    gone, held, late = [], [], []
    for x, ids in hit:
        for i in ids:
            it = x['items'][i]
            if it['stage'] in DOES:
                it['stage'] = 'cancelled'
                gone.append(i)
                held += [f"{it['holder']} (done {it['holder']} {i})"] if it.get('holder') else []
        # what was built of a task that is not wanted any more is not merged either
        for t in {x['items'][i]['from'] for i in ids} if task == x['task'] or task in _tasks(x['items']) else ():
            fam = _family(x['items'], t)
            if t in x.get('landed', {}) or any(t in x['items'][x['items'][k]['merge']]['lanes'] for k in fam if x['items'][k].get('merge')):   # one that was sent back is in no merge
                late.append(t)
            else:
                for k in fam:
                    if x['items'][k]['stage'] == 'done':
                        x['items'][k]['stage'] = 'cancelled'
                        gone.append(k)
        _crew(x)
    _save_stamp(st)
    print(f"'{task}' CANCELLED: {', '.join(gone) or 'nothing was left to stop'}."
          + (f" At work on it: {', '.join(held)}. SendMessage each: \"Your job is cancelled: undo nothing, run your done command.\"" if held else '')
          + (f" TOO LATE for {', '.join(late)}: it is in the new program or being merged. Tell the user; taking it out is a task of its own." if late else '')
          + f' What a cancelled task left lies in its lane copy ({_lane_dir(x)}/<task>): delete it, and tell the user.')
    return 0


def judge(data):
    """Every reason the plan breaks the rules (an empty list = it may be charted)."""
    if not isinstance(data, dict) or not isinstance(data.get('tasks'), list) or not data['tasks']:
        return ['the plan needs "tasks", a list: `gate.py new <task> <task> ...` prints a start'
                + (' (this one is in the old form, with pieces, teams and minutes)' if isinstance(data, dict) and 'pieces' in data else '')]
    bad = [f'"{k}" is empty: {why}' for k, why in (
        ('task', "the round's name in a few words"), ('words', "the user's own words for the tasks"),
        ('board', "the folder of this round's notes; it holds RULES.md"),
        ('real', 'the folder of the real program (a new one: the empty folder it will live in). Helpers read from it whatever nobody changes'),
        ('joined', 'the folder of the test copy, outside "real" or in a corner of it no build reads: it starts empty, and every built job puts only its changed files there')) if not str(data.get(k) or '').strip()]
    if not isinstance(data.get('protected'), list) or not all(isinstance(p, str) and p.strip(' !') for p in data['protected']):
        bad.append('"protected" is the list of folders nobody may change in this round: the user\'s own data, game dumps, the real program ([] = none; "!<folder>" leaves one inside out)')
    items, wrong = _jobs(data['tasks'], {}, '')
    lost = [str(t.get('id')) for t in data['tasks'] if isinstance(t, dict) and 'steps' not in t]
    if lost:
        bad.append(f'"steps" is missing for {", ".join(lost)}: how many separate changes the task takes, counted in its files, not guessed')
    elif not wrong and sum(it['steps'] for it in items.values()) <= ONE_AGENT:
        n = sum(it['steps'] for it in items.values())
        return [f'TOO SMALL FOR BIG BOSS: {n} change{"s" * (n > 1)}, and one agent does up to {ONE_AGENT} alone. There is no way round this and no box for it: tell the user in one line, then do the work yourself in this session, without helpers.']
    return bad + wrong or _circle(items)


def _jobs(rows, have, task, stage='scout'):
    """Jobs out of a list of {"id", "what", "files", "after", "steps"}: ({id: job}, what is wrong with them).
    task '' = the plan's own tasks; else the jobs found inside that task, which wait for what it waits for."""
    out, bad = {}, []
    if not isinstance(rows, list):
        return {}, ['a list of jobs is needed: [{"id", "what", "files", "after", "steps"}]']
    for r in rows:
        i = r.get('id') if isinstance(r, dict) else None
        if not isinstance(i, str) or not re.fullmatch(r'\w[\w-]*', i) or i.upper() == WHOLE:
            bad.append(f'every job needs its own "id" (letters, digits, -): {i!r}')
            continue
        if i.lower() in {k.lower() for k in (*have, *out)}:
            bad.append(f'{i}: this id is taken')
            continue
        if not str(r.get('what') or '').strip():
            bad.append(f'{i}: "what" is empty: what gets built, in one sentence')
        lists = {k: r.get(k) or [] for k in ('files', 'uses', 'after', 'before')}
        if any(not isinstance(v, list) or not all(isinstance(s, str) for s in v) for v in lists.values()):
            bad.append(f'{i}: "files", "uses", "after" and "before" are lists of names')
            continue
        steps = r.get('steps', 1)
        if type(steps) is not int or steps < 1:
            bad.append(f'{i}: "steps" is the number of separate changes in it, 1 or more')
            continue
        if task and (type(r.get('items')) is not int or r['items'] < 1 or type(r.get('screen')) is not bool):
            bad.append(f'{i}: "items" is how many things it has to cover (counted, 1 when it is one thing), "screen" is true when the user sees or clicks it, else false')
            continue
        out[i] = {'items': r.get('items') or 1, 'screen': bool(r.get('screen')), 'unlike': ' '.join(str(r.get('unlike') or '').split()), 'what': ' '.join(str(r.get('what')).split()), 'words': str(r.get('words') or (have[task]['words'] if task else '')),
                  'files': lists['files'], 'uses': list(dict.fromkeys(lists['uses'] + (have[task].get('uses', []) if task else []))), 'gives': ' '.join(str(r.get('gives') or '').split())[:GIVES_MAX],
                  'after': list(dict.fromkeys(lists['after'] + (have[task]['after'] if task else []))),
                  'before': lists['before'], 'addon': str(r.get('addon') or '').strip(), 'steps': steps, 'sized': 'steps' in r, 'from': task or i, 'stage': stage, 'log': [], 'since': time.time(), 'born': time.time()}
    known = {**have, **out}
    for i, it in out.items():
        lost = [a for a in it['uses'] + it['after'] + it['before'] if a not in known]
        if lost:
            bad.append(f"{i} uses or waits for {', '.join(lost)}, which is not a job of the round")
        for b in it['before']:
            if b in out:
                out[b]['after'].append(i)
    return out, bad


def _near(a, b):
    """The files of two jobs that are the same one, however each of them wrote it down."""
    key = lambda f: re.sub(r'(:\d.*|\s*\(.*)$', '', str(f).replace(chr(92), '/').strip().lower()).strip('/')
    pairs = ((p, q) for p in map(key, a) for q in map(key, b) if p and q)
    return sorted({min(p, q, key=len) for p, q in pairs if p == q or p.endswith('/' + q) or q.endswith('/' + p)})


def _waits(items, i):
    """What this job has to wait for: a job of its own lane that is not over, or another lane that is not in the new program yet."""
    lane = lambda a: items[a]['from'] if a in items else a
    return [a for a in items[i]['after'] if not (_over(items, a) if lane(a) == items[i]['from'] else _landed(items, lane(a)))]


def _bases(items, t):
    """The tasks inside a lane copy: the task itself, or all of a merged group."""
    return [b for s in items[t]['lanes'] for b in _bases(items, s)] if 'lanes' in items.get(t, {}) else [t]


def _checks(items, k):
    """The checks of the tasks inside a merge."""
    return [c for o in items[k]['of'] for c in _checks(items, o)] if 'lanes' in items[k] else [k]


def _abroad(items, i, names):
    """Those of these jobs or tasks that belong to another lane."""
    return [a for a in names if (items[a]['from'] if a in items else a) != items[i]['from']]


def _crosses(items, i):
    """This job shares something with another lane, or a scout made it wait for one (a wait of the plan itself is the user's)."""
    it, plan = items[i], items.get(items[i]['from'], {}).get('after', ())
    return bool(_abroad(items, i, [*it.get('uses', ()), *(a for a in it['after'] if a not in plan)]))


def _untied(items, i):
    """A job that shares something waits these few minutes: until every task is scouted and one Opus has read the shared info of all lanes."""
    t = next((o for o in items.values() if 'tie' in o), None)
    return (items[i]['stage'] == 'build' and (t['stage'] not in OVER if t else any(o['stage'] == 'scout' for o in items.values()))
            and bool(items[i].get('gives') or _crosses(items, i) or any({i, items[i]['from']} & {*o.get('uses', ())} for o in items.values())))


def _uses(items, i):
    """The jobs whose shared info this one builds against."""
    return [k for k in dict.fromkeys(k for u in (*items[i].get('uses', ()), *items[i]['after']) for k in _family(items, u)) if k != i and items[k].get('gives')]


def _stale(items, lanes):
    """Shared info that changed after a job of these lanes was built against it."""
    return [f"{k} now gives: {items[k]['gives']} ({i} was built before that)" for i, it in items.items() if it['from'] in lanes and it['stage'] == 'done' and it.get('read')
            for k in (*_uses(items, i), i) if items[k].get('told', 0) > it['read']]


def _loose(items):
    """Loose ends of the shared info: needed by a job and given by none, given and used by none, no example that both sides can test."""
    live = {i: it for i, it in items.items() if it['stage'] not in ('split', 'cancelled') and not {'of', 'tie'} & {*it}}
    need, used, out = {}, set(), []
    for i, it in live.items():
        for u in (*it.get('uses', ()), *it['after']):
            fam = [k for k in _family(live, u) if k != i]
            used.update(fam)
            if u in it.get('uses', ()) and not any(live[k].get('gives') or live[k].get('empty') for k in fam):   # empty = it was there before the round
                need.setdefault(u, []).append(i)
    out += [f"NEEDED, NOT MADE: {u} does not say what it gives, and {', '.join(ks)} build{'s' * (len(ks) == 1)} on it" for u, ks in need.items()]
    out += [f"MADE, NOT USED: {k} gives \"{it['gives'][:110]}\", and no job uses it" for k, it in live.items() if it.get('gives') and k not in used]
    return out + [f'NO EXAMPLE: {k} is used by another lane, and its info has no "example: <input> -> <result>"' for k, it in live.items()
                  if it.get('gives') and not re.search(r'\bexample\b', it['gives'], re.I) and any(k in _uses(items, i) for i in live if live[i]['from'] != it['from'])]


def _outside(x, mine):
    """What these lanes together still need from others, and what others need from them: a group has the same list as a lane."""
    items = x['items']
    pairs = [(i, k) for i in items for k in _uses(items, i) if (items[i]['from'] in mine) != (items[k]['from'] in mine)]
    row = lambda head, ps: f"{head}: " + '; '.join(f"{k} ({items[k]['from']}): {items[k]['gives']} [used by {', '.join(i for i, q in ps if q == k)}]" for k in dict.fromkeys(k for _, k in ps)) + '\n' if ps else ''
    return (row('NEEDED FROM OUTSIDE, not here yet, so its stand-in stays', [(i, k) for i, k in pairs if items[i]['from'] in mine and items[k]['from'] not in x.get('landed', {})])
            + row('OTHERS NEED FROM HERE, exactly this', [(i, k) for i, k in pairs if items[k]['from'] in mine]))


def _seams(x):
    """How well the parts fitted together, in one line of the report."""
    items = x['items']
    lanes, merges, by, loose = _tasks(items), [it for it in items.values() if 'lanes' in it and it['stage'] == 'done'], {}, _loose(items)
    for it in items.values():
        for f in it.get('files', ()) if it['from'] in lanes else ():
            f = re.split(r'[:\s]', re.sub(r'^[a-z]:', '', f.lower().replace(chr(92), '/')))[0]
            by.setdefault('/'.join(f.split('/')[-2:]), set()).add(it['from'])
    wide = sorted((f for f in by if len(by[f]) > 3), key=lambda f: -len(by[f]))
    near = sorted(len({o for s in by.values() if t in s for o in s} - {t}) for t in lanes)
    first, later = (sum(it.get('seams', 0) for it in merges if (it.get('level') == 1) == q) for q in (True, False))
    return (f"\n**Seams:** {sum(it.get('backs', 0) for it in merges)} of {len(lanes)} lanes sent back; {first + later} things did not fit together, {first} of them found in the first merges; "
            f"loose ends: {len(loose) or 'none'}{' (' + '; '.join(map(_brief, loose[:3])) + ')' if loose else ''}; files of more than three lanes: {len(wide) or 'none'}"
            + (f" (most: {wide[0]}, {len(by[wide[0]])} lanes)" if wide else '') + f"; a typical lane shares files with {near[len(near) // 2] if near else 0} others.\n")


def _shared_file(x):
    """The shared info of the whole round in one file, for whoever puts the parts together."""
    p = os.path.join(x['board'], 'SHARED.md').replace(chr(92), '/')
    with open(p, 'w', encoding='utf8') as f:
        f.write('\n'.join(f"{k} ({it['from']}): {it['gives']}" for k, it in x['items'].items() if it.get('gives')) or 'nothing')
    return p


def _landed(items, lane):
    """All of this task is in the new program, or there is nothing of it to wait for."""
    fam = [it for it in items.values() if it['from'] == lane]
    return all(it['stage'] in OVER for it in fam) and (any(it.get('landed') or 'of' in it and it['stage'] == 'cancelled' for it in fam)
                                                       or not any(it['stage'] == 'done' for it in fam))


def _needs(items, i):
    """The jobs that have to be over before this one: of another lane, every one."""
    out = []
    for a in items[i]['after']:
        lane = items[a]['from'] if a in items else a
        out += _family(items, a) if lane == items[i]['from'] else [k for k in _family(items, lane) if 'of' not in items[k]]
    return out


def _wanted(items, i):
    """Another job waits for this one, or builds against it."""
    return any(it['stage'] in DOES and {i, items[i]['from']} & {*it['after'], *it.get('uses', ())} for it in items.values())


def _family(items, a):
    """The job a, or every job a scout made of the task a."""
    return [i for i, it in items.items() if i == a or it['from'] == a]


def _over(items, a):
    return all(items[i]['stage'] in OVER for i in _family(items, a))


def _circle(items):
    """Jobs that wait on each other can never start."""
    color = {}   # 1 = on the way down, 2 = clear
    for root in items:
        todo = [(root, None)]
        while todo:
            i, it = todo.pop()
            if it is None:
                if color.get(i):
                    continue
                color[i], it = 1, iter(_needs(items, i))
            j = next(it, None)
            if j is None:
                color[i] = 2
                continue
            todo.append((i, it))
            if color.get(j) == 1:
                return [f'{i} and {j} wait on each other in a circle' + ('' if items[i]['from'] == items[j]['from'] else ' (a job waits until the whole other task is in the new program). Build what works without it and say the rest with --open: whoever merges puts the two together')]
            todo.append((j, None))
    return []


def _chain(items):
    """The critical path, counted in work and not in guessed minutes: for each job, the steps of the longest chain it starts."""
    nxt, out = {i: set() for i in items}, {}
    for i in items:
        for j in _needs(items, i):
            nxt[j].add(i)
    todo = list(items)
    while todo:
        i = todo[-1]
        need = [j for j in nxt[i] if j not in out]
        if i not in out and need:
            todo += need
            continue
        out.setdefault(i, items[i]['steps'] + max((out[j] for j in nxt[i]), default=0))
        todo.pop()
    return out


def _neighbours(x, pool, n):
    """The n of these that share the most files: two that do not fit are found where it is clear whose they are."""
    if len(pool) <= n:
        return pool
    held = {k: set(_inside_names(_lane_dir(x, x['items'][k]['from']))) for k in pool}
    pick = list(max(((a, b) for j, a in enumerate(pool) for b in pool[j + 1:]), key=lambda p: len(held[p[0]] & held[p[1]])))
    while len(pick) < n:
        pick.append(max((k for k in pool if k not in pick), key=lambda k: sum(len(held[k] & held[o]) for o in pick)))
    return pick


def _board(x):
    """What the finished jobs lead to. All tasks scouted: one Opus reads what the lanes share. A lane with nothing left to build: its check.
    Checked lanes are put together in groups, side by side, and groups into bigger ones; the last few go into the new program."""
    items = x['items']
    if x.get('small'):
        return

    def new(k, **kw):
        k = next(n for n in (k, *(f'{k}-{c}' for c in range(2, 999))) if n not in items)
        items[k] = {'words': '', 'files': [], 'after': [], 'steps': 1, 'log': [], 'since': time.time(), 'born': time.time(), 'from': k, **kw}
        return k

    def merge(ks, whole, last=False):
        names = [items[k]['from'] for k in ks]
        m = new(f"merge-{sum('lanes' in it for it in items.values()) + 1}", stage='merge', whole=whole, last=last, level=1 + max(items[k].get('level', 0) for k in ks), of=list(ks), lanes=names,
                what=f"Put {', '.join(names)} " + ('into the new program, build it, run every test.' if last else 'into the new program, where others wait for it, and test what they touch.' if whole else 'together, and test what they touch.'))
        for k in ks:
            items[k]['merge'] = m
    if not any(it['stage'] == 'scout' or 'tie' in it for it in items.values()) and (_loose(items) or any(it['stage'] == 'build' and _crosses(items, k) for k, it in items.items())):
        new('shared-info', stage='tie', tie=True, what='Read what the lanes share, and make it fit, before anybody builds on it.')
    for t in list(_tasks(items)):
        fam = _family(items, t)
        jobs = [k for k in fam if items[k]['stage'] == 'done']
        if jobs and all(items[k]['stage'] in OVER and 'of' not in items[k] for k in fam):
            note = x.get('early', {}).pop(f'{t}-check', '')
            new(f'{t}-check', stage='audit', **({'note': note} if note else {}), what=f"Check of {t}: {items[t]['what'] if t in items else ''}", of=jobs, screen=any(items[j].get('screen') for j in jobs),
                words=items[t]['words'] if t in items else '', **{'from': t})
    ripe = [k for k, it in items.items() if 'of' in it and it['stage'] == 'done' and not (it.get('landed') or it.get('merge') or it.get('whole'))]
    # a lane that waits for another one to be in the new program cannot be waited for: that would be a circle
    late = [(ks, {items[a]['from'] if a in items else a for k in ks for a in _abroad(items, k, _waits(items, k))})
            for ks in ([k for k in _family(items, t) if items[k]['stage'] not in OVER] for t in _tasks(items)) if ks]
    if any(not on for _, on in late) and not any(it['stage'] == 'merge' and it['whole'] for it in items.values()):   # others still build: what somebody waits for goes in now
        soon = [k for k in ripe if any(on & set(_bases(items, items[k]['from'])) for _, on in late)]
        if soon:
            merge(soon, True)
            ripe = [k for k in ripe if k not in soon]
    coming = any(it['stage'] == 'merge' for it in items.values()) or any(not on for _, on in late)
    n, level = len(ripe), lambda k: items[k].get('level', 0)
    while ripe:
        if coming:   # the same size together, so that the tree stays flat
            pool = next((p for p in ([k for k in ripe if level(k) == v] for v in sorted(set(map(level, ripe)))) if len(p) > 1), [])
            pick = _neighbours(x, pool, GROUP)
        elif n > GROUP:
            pick = _neighbours(x, sorted(ripe, key=level), min(GROUP, n - GROUP + 1))
        else:
            if n == len(ripe):   # no group is on its way: these are all there is
                merge(ripe, True, not late)
            break
        if not pick:
            break
        merge(pick, False)
        ripe, n = [k for k in ripe if k not in pick], n - len(pick) + 1
    if all(it['stage'] in OVER for it in items.values()):
        _unproven(x)   # for the main session


def _ready(x, m):
    """The jobs one of level m can take now: the longest chain first, one that shares a file with a job in hand last."""
    items = x['items']
    _board(x)
    got = [i for i, it in items.items() if DOES.get(it['stage']) == m and not it.get('holder')
           and (it['stage'] == 'scout' or not (_waits(items, i) or _untied(items, i)))]
    used = {(it['from'], f) for i, it in items.items() if it.get('holder') or i in _kept(x) for f in it['files']}
    chain = _chain(items) if len(got) > 1 else {}
    return sorted(got, key=lambda i: (items[i]['stage'] != 'merge', bool(used & {(items[i]['from'], f) for f in items[i]['files']}), -chain.get(i, 0)))


def _men(x, m, *states):
    return [i for i, h in x['men'].items() if h['model'] == m and h['state'] in states]


def _at_work(x):
    return sum(h['state'] in ON for h in x['men'].values())


def _lane(x, i):
    """Who may take this job: helpers stay in their lane. '+' = one that needs the add-on tools."""
    it = x['items'][i]
    full = it.get('addon') or it['stage'] == 'audit' and (it.get('screen') or any(x['items'][k].get('addon') for k in it['of']))   # a mouse is an add-on tool too
    return '' if it['stage'] == 'scout' else 'merge' if it['stage'] in ('merge', 'tie') else it['from'] + '+' * bool(full)


def _kept(x, pid=''):
    """The jobs held for helpers who were named for them and have not come yet."""
    return {h['for'] for i, h in x.get('men', {}).items() if h.get('for') and i != pid and h['state'] in ON}


def _knows(x, pid, i):
    """How many of the parts of this merge that helper checked or put together itself; the one who agreed the shared info joins it all."""
    items = x['items']
    return sum(l['by'] == pid for k in (*items[i].get('of', ()), *(k for k, o in items.items() if 'tie' in o and items[i].get('whole'))) for l in items[k]['log'])


def _crew(x):
    """Helpers by the count of what waits: one for every SHARE jobs of a level and lane that are in hand or ready, never more than the ticked number at once. One of that lane who rests is woken before a new one is offered.
    Each is named for a job, and that job is held for them."""
    ready = {m: _ready(x, m) for m in DOES.values()}
    for i, h in list(x['men'].items()):   # an order nobody was told, or whose job is gone, is taken back and counted afresh
        if h['state'] in ('open', 'woken') and not h.get('stop') and (not h['told'] or h.get('for') and h['for'] not in ready[h['model']]):
            if h['state'] == 'open':
                del x['men'][i]
            else:
                h.update(state='resting', **{'for': None})
    room = x['cap'] - _at_work(x)
    for m in ('opus', 'sonnet', 'haiku'):
        jobs = [_lane(x, i) for i in ready[m] + [i for i, it in x['items'].items() if it.get('holder') and DOES.get(it['stage']) == m]]
        for lane in dict.fromkeys(jobs):
            on = sum(x['men'][i].get('lane') == lane for i in _men(x, m, *ON))
            n = max(0, min(room, -(-jobs.count(lane) // SHARE[m]) - on))
            room -= n
            pick = lambda: next((j for j in _ready(x, m) if j not in _kept(x) and _lane(x, j) == lane), None)   # asked anew each time: two are not named for the same file while there is another job
            for _ in range(n):
                j = pick()
                rest = [i for i in _men(x, m, 'resting') if x['men'][i].get('lane') == lane or lane == 'merge']   # whoever checked a lane puts it together with the others
                if rest:
                    x['men'][max(rest, key=lambda i: _knows(x, i, j) if j else 0)].update({'state': 'woken', 'told': False, 't': time.time(), 'late': False, 'for': j})
                    continue
                i = f"{NAMES[m]}-{max([int(k.split('-')[1]) for k, h in x['men'].items() if h['model'] == m], default=0) + 1}"
                x['men'][i] = {'model': m, 'lane': lane, 'state': 'open', 'told': False, 't': time.time(), 'for': j}


def _type(x, h):
    """The kind of helper: the light one starts without the app's add-on tools and skills (measured once: 16k tokens instead of 57k)."""
    up = os.path.dirname(os.path.dirname(HERE))
    if x.get('plain') or h.get('lane', '').endswith('+') or not os.path.isfile(os.path.join(up, 'agents', 'bigboss-helper.md')):
        return 'general-purpose'
    return ('bigboss:' if os.path.isdir(os.path.join(up, '.claude-plugin')) else '') + 'bigboss-helper'


def _open(x):
    return ', '.join(f"{i} ({h['model']}, {EFFORT}, {_type(x, h)})" + (f" for {h['for']}" if h.get('for') else '') for i, h in x['men'].items() if h['state'] == 'open')


def _orders(x, fresh=False):
    """What the dispatcher does now ('' = nothing). fresh: only when there is something it was not told yet."""
    if x.get('stop'):
        if fresh and x['stop'].get('told'):
            return ''
        x['stop']['told'] = True
        return (_stopped(x) + '\nNothing is launched or handed on. Tell the user now, with these files and jobs. Put back as they were: `crew` sees it and the round goes on. '
                'Nobody repairs them without the user\'s word. They want to keep the change: ' + _how('protected').replace('run this again', 'run `crew`'))
    due = [h for h in x['men'].values() if h['state'] in ('open', 'woken')]
    now = time.time()
    # one in line for a file is alive and waits: its own command says so
    late = [(i, h) for i, h in x['men'].items() if (h['state'] in ('working', 'woken') or h['state'] == 'open' and h['told']) and not h.get('late')
            and now - h['t'] > (LONG if h.get('item') else SILENT) and not (h.get('asked') and now - h.get('seen', 0) < STUCK)]
    stuck = [(j, t) for j, t in x.get('turns', {}).items() if not t.get('warned') and now - t['t'] > STUCK
             and any(_clash(t['files'], h['wants']) for _, h in _line(x)) and now - _touch(t['files']) > STUCK]
    if fresh and not late and not stuck and all(h['told'] for h in due):
        return ''
    for h in due:
        h['told'] = True
    out, woken = [], [i for i, h in x['men'].items() if h['state'] == 'woken']
    if _open(x):
        out.append(f'LAUNCH NOW, all in one message (description = the name; model, effort and subagent_type as printed; prompt = "start"): {_open(x)}')
    if woken:
        out.append(f"WAKE NOW: SendMessage \"Leave what you are doing and run your take command.\" to "
                   + ', '.join(i + (f" (for {x['men'][i]['for']})" if x['men'][i].get('for') else ' (its job has to wait for a new one)' if x['men'][i].get('stop') else '') for i in woken))
    for i, h in late:
        h['late'] = True
        out.append(f"LOOK: {i} was to be launched {(now - h['t']) / 60:.0f} min ago and was not. Launch it, or `release {i}`." if h['state'] == 'open' else
                   f"LOOK: {i} has had {h.get('item') or 'no job'} for {(now - h['t']) / 60:.0f} min. Read its notes; if it is gone: `release {i}`.")
    for j, t in stuck:
        t['warned'] = True
        out.append(f"LOOK: {x['items'][j].get('holder')} has held {', '.join(map(os.path.basename, t['files']))} for {j} since {_at(t['t'])} and changed nothing in "
                   f"{STUCK // 60} min; {sum(_clash(t['files'], h['wants']) for _, h in _line(x))} in line. Ask it; if it is gone: `release {x['items'][j].get('holder')}`.")
    return '\n'.join(out)


def _quiet(x):
    if x.get('small'):
        return (f"TOO SMALL FOR BIG BOSS: the scouts counted {x['small']['n']} changes in all, and one agent does up to {ONE_AGENT} alone. Nobody else is launched. Run `round end`, tell the "
                f"user in one line, then do these yourself, without helpers: {'; '.join(k + ': ' + x['items'][k]['what'] for k in x['small']['jobs'])}. The scouts' notes are in {x['board']}/jobs.")
    if all(it['stage'] in OVER for it in x['items'].values()):
        return f"ALL JOBS ARE JOINED: every lane is checked and in the new program. STEP 7, the final audit. Start with {_notes(x, WHOLE, 'open')}."
    if not _at_work(x):
        return 'STALLED: jobs are left and nobody works on them. Tell the user what blocks.'
    return 'Nothing to launch: every waiting job has its helper. Run `watch`.'


def _state(x):
    """One line: what is where."""
    n = lambda s: sum(it['stage'] == s for it in x['items'].values())
    return (f"JOBS: {n('scout')} to scout, {n('tie')} to agree on, {n('build')} to build, {n('audit')} to check, {n('merge')} to merge, {n('done')} done. "
            f"HELPERS: {_at_work(x)} at work.{_left(x)}")


def _left(x):
    """The time left at the pace measured in finished jobs ('' = not measured yet): the longest chain of jobs that wait for each other, or
    all of them shared among the places, then the checks, then the merges. Never anyone's guess."""
    pace, items = _pace(), x['items']
    todo = {i: it for i, it in items.items() if it['stage'] in DOES}
    if not todo or any(it['stage'] == 'scout' for it in todo.values()) or not pace['sonnet'] or any(it['stage'] != 'build' for it in todo.values()) and not pace['opus']:
        return ''
    opus, memo = pace['opus'] or 0, {}

    def own(i):   # a job in hand is partly done
        had = x['men'].get(todo[i].get('holder'))
        return max(1, pace[DOES[todo[i]['stage']]] - ((time.time() - had['t']) / 60 if had else 0))
    lanes = [t for t in _tasks(items) if any(k in todo for k in _family(items, t))]
    groups = [i for i, it in todo.items() if it['stage'] == 'merge']
    parts = len(lanes) + len(groups) + sum('of' in it and it['stage'] == 'done' and not (it.get('landed') or it.get('merge') or it.get('whole')) for it in items.values())
    steps = next(n for n in range(1, 99) if GROUP ** n >= parts) if lanes or not all(todo[i].get('whole') for i in groups) else 0
    merges = steps * opus + max(map(own, groups), default=0)

    def end(i):
        if i not in memo:
            memo[i] = own(i) + max([end(k) + (opus + merges if items[k]['from'] != items[i]['from'] else 0) for k in _needs(items, i) if k in todo], default=0)
        return memo[i]
    free = [0.0] * x['cap']
    for i in todo:
        if todo[i]['stage'] in ('build', 'tie'):
            free[free.index(min(free))] += own(i)
    first = max([own(i) for i, it in todo.items() if it['stage'] == 'tie'], default=0) + max([end(i) for i, it in todo.items() if it['stage'] == 'build'], default=0)
    check = opus if any(it['stage'] == 'build' for it in todo.values()) else max([own(i) for i, it in todo.items() if it['stage'] == 'audit'], default=0)
    return f' ABOUT {max(first, max(free)) + check + merges:.0f} MIN LEFT at the measured pace' + ('.' if opus else ' (checking and merging come on top).')


def _pace():
    """Measured minutes per job and level: the average of the last 40 finished ones, any round."""
    t = _load('times-lanes.json')
    return {m: sum(t[m][-40:]) / len(t[m][-40:]) if t.get(m) else None for m in NAMES}


def _live(st, session):
    """The confirmed plan of the working round of this session."""
    if session not in _load('round.json').get('working', []):
        return None
    return next((x for x in reversed(st.get('plans', [])) if x.get('session') == session and x.get('go') and x.get('items')), None)


def _notes(x, i, stage, ext='md'):
    return os.path.join(x['board'], 'jobs', f'{i}.{stage}.{ext}').replace(chr(92), '/')


def _call(x, *a):
    return f'{"python" if WIN else "python3"} "{os.path.join(HERE, "gate.py").replace(chr(92), "/")}" {" ".join(a)} --session {x["session"]}'


def _job(x, i, pid):
    """What the holder of a job reads: the same shape for every job."""
    it, s = x['items'][i], x['items'][i]['stage']
    items = x['items']
    seen = [p for k in dict.fromkeys((it['from'], i)) for p in (_notes(x, k, q) for q in ('scout', 'build', 'audit', 'merge')) if os.path.isfile(p)]
    # what it rests on, as its builder left it: the job was written down before that
    seen += [p for a in it['after'] for k in _family(items, a) for p in (_notes(x, k, 'build'),) if os.path.isfile(p) and p not in seen][:6]
    seen += [p for k in it.get('of', ()) for p in (_notes(x, k, 'merge' if 'lanes' in items[k] else 'audit' if 'lanes' in it else 'build'),) if os.path.isfile(p) and p not in seen]
    met = [k for k, o in items.items() if k != i and o['stage'] == 'done' and o['log'] and o['log'][-1]['t1'] > it.get('born', 0) and _near(o['files'], it['files'])][-8:]
    area = _area(x, i)
    if s == 'merge':
        whole, last, later = it.get('whole'), it.get('last'), list(dict.fromkeys(l['cmd'] for l in x.get('later', []) if not l.get('ran')))
        how = ((f"The new program is {area}" if whole else f"You put a few lanes together, in {area}; others do the same with other lanes now. It holds") + f"{':' if whole else ''} only the changed files, the rest is read from "
               + ('' if whole else f"{x['joined']}, then ") + f"{x['real']}. The parts: {', '.join(f'{t} in {_lane_dir(x, t)}' for t in it['lanes'])}. "
               f"FIRST run `{_call(x, 'bring', pid, i)}` with timeout 600000: it puts in every file nobody else changed, and names the ones to merge BY HAND: both sides stay. "
               'These parts were built at the same time and meet here for the first time: take out each stand-in whose real part is here now (STAND-INS in the notes), and see that whatever one part makes is called by the other. '
               + ('Then build the WHOLE program with its real build command, settings and search folders, and run ALL its tests' if last else
                  'Then run the tests of the files these parts touch, and of the places where they meet. Not all tests: the last merge does that. So run these') + ', all output into a log: '
               '<tests> > <log> 2>&1; echo "EXIT $?" >> <log>. '
               + (f"Run these once too: {' ; '.join(later)}. " if later and last else '')
               + 'It fails: fix it here. ' + (f"One lane ({', '.join(items[k]['from'] for k in it['of'] if 'lanes' not in items[k])}) is broken beyond a small fix: take its files out again and add --back <lane> --not \"<why>\"; the others go in. "
                                             if any('lanes' not in items[k] for k in it['of']) else '')
               + '`done` needs --tests <log> (a program without tests: --tests "none: <why>"; tests that may fail: --despite "<which, and why>").'
               + (f" All shared info: {x['board']}/SHARED.md." if os.path.isfile(os.path.join(x['board'], 'SHARED.md')) else ''))
    elif s == 'tie':
        rows = [f"{k} ({o['from']}): {o['what'][:110]}" + ''.join(f' | {w}: {t}' for w, t in (('gives', o.get('gives')), ('uses', ', '.join(o.get('uses', ()))), ('AFTER', ', '.join(o['after']))) if t)
                for k, o in items.items() if o['stage'] == 'build' and _untied(items, k)]
        how = ('Right after your `done` everybody writes at the same time, against this info and not against finished code. A wrong format here is built on by all. About 5 minutes, from the list below; look into the code only where two do not agree.\n'
               f'1. Whoever makes a thing and whoever uses it mean the same: name, format, unit, range, who calls it, and one example: <input> -> <result>, which both sides test. Missing or different: `{_call(x, "share", pid, i, "<job that makes it>", chr(34) + "<the info, exact>" + chr(34))}`. It replaces what the job gives.\n'
               '2. Everything that is made is also called by a job of the list. Nobody does: name the job that should: `' + _call(x, 'share', pid, i, '<that job>', '--uses <job>,<job>') + '` (all it uses, or none). It is no shared info at all: `share` it with the text "none".\n'
               f'3. AFTER means it cannot even be WRITTEN before the other is finished and merged: it deletes the old way, checks the whole, or the user has to look first. Everything else starts now: `{_call(x, "share", pid, i, "<job>", "--free")}`.\n'
               + ("LOOSE ENDS, found by the gate; `done` is refused while one is left:\n" + '\n'.join(_loose(items)) + '\n' if _loose(items) else '')
               + 'THE LIST:\n' + '\n'.join(rows))
    elif s == 'scout':
        how = f"Before `done`, write the list of jobs to {_notes(x, i, 'jobs', 'json')}"
    elif s == 'build':
        how = (f"Your work copy is {_work(x, i)}. Copy into it ONLY the files you change, under the paths they have in the program: each from {area} (what your lane joined so far) when it is "
               f"there, else from {x['joined']} (the finished lanes), else from {x['real']}. Everything else is read where it is, in that order: {x['board']}/RULES.md says how. Never write through a link. Test output, logs and older versions go into the work copy too, "
               f"nowhere else: `done` deletes it. All proven: run `{_call(x, 'join', pid, i, 'FILES')}` with timeout 600000. "
      "Something another job makes is not there yet: write against the shared info, and let your check use a small stand-in for it, never the program itself. Name it in your notes: STAND-INS. "
               f"What you make turns out different from the shared info: change that first, `{_call(x, 'share', pid, i, i, chr(34) + '<the info, exact>' + chr(34))}`; whoever uses it is told. "
               f"FILES = every file or folder of {area} this job changes, the ones a tool rebuilds too. YOURS: put ALL changes in first (a file that is not there yet goes in whole, with your change), then run the check there. "
               f"A file the program loses: its path on a line of {area}/{DELETED}, and name that file too. "
               'Others join other files at the same time: a check that fails in a file that is not yours is run once more after a minute. '
               'It changes nothing there (nothing to build, better left out)? No `join`: `done` with --nothing "<why>". Another joined job did all of it: --covered-by <job>. '
               f'A round is as long as its longest job: after {JOB_MAX} minutes join what works and is tested, and say the rest with --not. '
               f"More work found: write it into {_notes(x, i, 'jobs', 'json')}, under exactly this name; it waits for the next round.")
    else:
        how = (f"All of this lane is in {area}: only the changed files; the rest is read from {x['joined']} (the finished lanes), then from {x['real']}. Nobody else works in it now: change it there, no `join`. "
               + "The jobs were written at the same time: put them together first. A stand-in whose real part is in this lane goes out (STAND-INS in the notes); one for another lane stays, and goes into YOUR notes as STAND-INS. "
               f"Then check that it does what the user asked, by the notes of {', '.join(it['of'])}, and run its tests. About {CHECK_MAX} minutes. "
               + (f"NOT JOINED: {', '.join(k for k in it['of'] if 'NOT JOINED' in items[k].get('open', ''))}: finish them (what they had is in {_work(x)}/<job>; delete that when it is in). " if any('NOT JOINED' in items[k].get('open', '') for k in it['of']) else '')
               + 'No new jobs: nobody builds in this lane after you. A builder\'s open point you settled: --closes. What you cannot fix: --not "<what is missing>" or --open "<what is left to look at>".'
               + (' ON SCREEN: use it the way the user does, with real mouse clicks and keys, from the page or window they start on. A script that calls its functions '
                  'proves nothing here. Your notes need the line CLICKS: <first button> -> <next> -> <what is then seen> (or CLICKS: none: <why>, which stays an open point).'
                  if it.get('screen') else ''))
    n = it.get('items', 1)
    if n > 1 and s == 'build':
        how += f" It covers {n:,} things" + ': add --count <how many are done and checked> to `done`.'
    mine = [b for t in it.get('lanes', [it['from']]) for b in _bases(items, t)]
    opens = [(k, _brief(o['open']) if 'lanes' in it else o['open']) for k, o in x['items'].items() if o.get('open') and (k in it.get('of', ()) or k == i or o['from'] in mine or k in it['after'])]
    stale = _stale(items, mine) if s in ('audit', 'merge') else []
    return (f"JOB {i}" + (f" (task {it['from']})" if it['from'] != i else '') + f"\nWHAT: {it['what']}\n"
            + (f"THE USER'S WORDS: {it['words']}\n" if it['words'] else '')
            + (f"NEEDS THE ADD-ON TOOL: {it['addon']}\n" if it.get('addon') else '')
            + (f"FILES: {', '.join(it['files'])}\n" if it['files'] else '') + (f"READ FIRST: {', '.join(seen)}\n" if seen else '')
            + (f"STILL OPEN: {'; '.join(f'{k}: {t}' for k, t in opens)}. Settled now: add --closes <job>,<job> to `done`; this job's own point still open: --not.\n" if opens else '')
            + (f"FROM THE DISPATCHER: {it['note']}\n" if it.get('note') else '')
            + (f"SHARED INFO OF YOUR JOB, others build on it now, so make exactly this: {it['gives']}\n" if it.get('gives') else '')
            + (''.join(f"SHARED INFO YOU USE, made by {k}: {items[k]['gives']}\n" for k in _uses(items, i)) if s == 'build' else '')
            + ('THE EXAMPLE in the shared info is a test on both sides: who makes it gets exactly that result, who uses it takes exactly that value.\n' if s == 'build' and (it.get('gives') or _uses(items, i)) else '')
            + (_outside(x, mine) if s in ('audit', 'merge') and not it.get('last') else '')
            + (''.join(f'LOOSE END, connect it or say it with --open: {l}\n' for l in _loose(items)) if it.get('last') else '')
            + (f"SHARED INFO THAT CHANGED TOO LATE, see that it still fits: {'; '.join(stale)}\n" if stale else '')
            + ''.join(f"PINNED by {p['by']}: {p['text']}\n" for p in x.get('pins', []) if p['lane'] in mine)
            + (f"NOT THE SAME AS THE OTHER JOBS ON THESE FILES: {it['unlike']}\n" if it.get('unlike') else '')
            + (f"JOINED ON THE SAME FILES SINCE THIS JOB WAS LISTED: {'; '.join(f"{k}: {items[k]['what'][:90]}" for k in met)}. Is it done already? Look there first.\n" if met else '')
            + f"HOW: {how}\nNOTES: {_notes(x, i, s)}\nWHEN DONE: {_call(x, 'done', pid, i)}")


def _unproven(x):
    """Every NOT VERIFIED line of the notes in one file, for the last check. Returns its name."""
    out, seen = [], {j for it in x['items'].values() if it['stage'] == 'done' and 'lanes' not in it for j in it.get('of', ())}   # checked: that Opus's word counts
    for k, it in x['items'].items():
        p = '' if k in seen else next((p for p in (_notes(x, k, q) for q in ('merge', 'audit', 'build', 'scout')) if os.path.isfile(p)), '')
        m = re.search(r'NOT VERIFIED:?\**:?\s*(.{4,700})', open(p, encoding='utf8', errors='replace').read(), re.S) if p else None
        if m and not re.match(r'[-*\s]*(none|nothing)\b[\s.]*$', m[1].split('\n')[0], re.I):
            out.append(f"{k}: {' '.join(m[1].split())}")
        out += [f"{k}: {it['open']}"] if it.get('open') else []
        out += [f'{k}: a scout says it was done already, nobody proved it'] if it.get('empty') and k not in seen else []
        out += [f'{k}: the user sees or clicks it, and nobody has clicked it through yet'] if it.get('screen') and it['stage'] == 'done' and 'of' not in it and k not in seen else []
    tests = dict.fromkeys(l['cmd'] for l in x.get('later', []) if not l.get('ran'))
    out = ([f'TESTS TOO LONG FOR A TURN, run each once: ' + ' ; '.join(tests)] if tests else []) + out
    p = _notes(x, WHOLE, 'open')
    with open(p, 'w', encoding='utf8') as f:
        f.write('\n'.join(out) or 'nothing')
    return p


def _hold(x, pid, last=''):
    """Give this helper its next job in its lane, one that waited for its last job first, or let it rest. Returns what it reads."""
    h = x['men'][pid]
    _crew(x)   # orders nobody was told yet are taken back: this one is here already
    for i, o in list(x['men'].items()):
        if i != pid and o['model'] == h['model'] and not o['told'] and o.get('for') and not o.get('stop'):
            o['for'] = None
    mine, kept = h.get('for'), _kept(x, pid)
    got = sorted((j for j in _ready(x, h['model']) if j not in kept and (h.get('lane') in (None, _lane(x, j)) or _lane(x, j) == 'merge')),
                 key=lambda j: (j != mine, x['items'][j]['stage'] == 'scout' or last not in x['items'][j]['after'], -_knows(x, pid, j)))
    h.update({'for': None, 'stop': False})
    if not got:
        h.update(state='resting', item=None)
        _crew(x)
        return f'REST: nothing in your lane is free now. End your turn with the one line RESTING: {pid}. A message wakes you when there is work.'
    it = x['items'][got[0]]
    items, off = x['items'], {x['items'][a]['from'] if a in x['items'] else a for a in it['after']} - {it['from']}
    free = [] if it['stage'] == 'scout' else [l['t1'] for k in (*_needs(items, got[0]), *(k for k, o in items.items() if o.get('whole') and off & set(_bases(items, k)) or 'tie' in o and it['stage'] == 'build' and (it.get('gives') or _crosses(items, got[0]))))
                                              for l in items[k]['log']]
    it['read'] = time.time()
    h.update(state='working', item=got[0], t=time.time(), late=False, ready=max([it['since'], *free]), asked=None, line=0)
    it['holder'], h['lane'] = pid, _lane(x, got[0])
    it.setdefault('begun', time.time())
    _crew(x)
    return _job(x, got[0], pid)


def helper_cmd(what, a, session):
    """take / join / done (a helper) and release (the dispatcher). None = not yet, ask again."""
    st, (pid, i) = _load('stamp.json'), (a + ['', ''])[:2]
    x = _live(st, session)
    h = (x or {}).get('men', {}).get(pid)
    if not h or h['state'] == 'gone' or h['state'] == 'open' and what != 'release':
        print(f"{what.upper()} REFUSED: {pid or 'no name'} is not at work in a round of this session. A helper ends its turn.")
        return 1
    x['time'] = time.time()   # a round where helpers report is alive: its plan does not run out
    if what == 'done':
        _guard_folders(x, session)
    if x.get('stop') and what != 'release':
        h['halted'] = True
        _save_stamp(st)
        print(f"{_stopped(x)}\nNothing is handed on. Do not repair it. Was it a command of yours? Say which. End your turn with the line STOPPED: {pid}; a message wakes you.")
        return 1
    if what == 'release':
        i = h.get('item')
        if i:
            x.setdefault('lost', []).append([f'{pid} was gone, and {i} had to start again', time.time() - h['t']])
            x['items'][i]['holder'] = None
            x.get('turns', {}).pop(i, None)
        h.update({'state': 'gone', 'item': None, 'for': None, 'asked': None})
        if '--unknown-type' in a:   # this session of the app began before the light helper was installed
            x['plain'] = True
        x.get('heavy', {}).pop(pid, None)
        _crew(x)
        print(f"{pid} is off the round" + (f'; {i} waits again' if i else '') + f'.\n{_state(x)}\n{_orders(x)}')
    elif what == 'take':
        if h.get('item'):
            h.update({'state': 'working', 'stop': False, 'for': None})
        print(_job(x, h['item'], pid) if h.get('item') else _hold(x, pid))
    elif h.get('item') != i:
        print(f"{what.upper()} REFUSED: {pid} holds {h.get('item') or 'no job'}, not {i or '(no job named)'}. Run your take command.")
        return 1
    elif what == 'join':
        files, bad = _touched(x, i, a[2:a.index('--session') if '--session' in a else len(a)])
        turns, now, first = x.setdefault('turns', {}), time.time(), _waits(x['items'], i)
        busy = [j for j, t in turns.items() if j != i and _clash(t['files'], files)]
        if x['items'][i]['stage'] != 'build':
            bad = 'only a builder joins. A check changes the lane copy itself, a merge the new program'
        elif first:
            bad = f"{i} rests on {', '.join(first)}, not joined yet. Hand it back: `done` with --after {','.join(first)}"
        elif i in turns and busy:   # it holds files and wants more: two who wait for each other's would wait for ever
            bad = f'{busy[0]} has one of these now. Finish without it: ' + 'list the rest as a new job (the list your job names)' + ', then `done`'
        elif i not in turns:
            same = _needless(_work(x, i), x['real'])
            if len(same) > SAME_MAX:
                bad = f"your work copy {_work(x, i)} holds more than {SAME_MAX} files you did not change: {_some(same)}. Delete them all and read them from {x['real']}, then `join` again"
        if bad:
            print(f'JOIN REFUSED: {bad}')
            return 1
        it = x['items'][i]
        fresh = [k for k in (*_uses(x['items'], i), i) if x['items'][k].get('told', 0) > it.get('read', 0)] if i not in turns else []
        if fresh:
            it['read'] = now
            _save_stamp(st)
            print('JOIN REFUSED this once: shared info of your job changed while you worked. See that your work fits it, then `join` again:\n' + '\n'.join(f"{k} now gives: {x['items'][k]['gives']}" for k in fresh))
            return 1
        if i not in turns:
            save = not h.get('asked') or now - h.get('seen', 0) > SEEN / 3
            h.update(asked=h.get('asked') or now, wants=files, seen=now)
            if busy or _ahead(x, pid):
                if save:
                    _save_stamp(st)
                return None
            h.update(line=now - h['asked'], asked=None)
        t = turns.setdefault(i, {'files': [], 't': now})
        t['files'] = sorted({*t['files'], *files})
        _before(x, i, t['files'])
        print(f"YOURS: join {i} into {_area(x, i)} now: all changes first, then its check there, then `done`."
              + (f" At the same time, in other files: {', '.join(j for j in turns if j != i)}." if len(turns) > 1 else '') + _others(x, i, t['files']))
    elif what == 'heavy':
        run, line, now, m = x.setdefault('heavy', {}), x.setdefault('heavy_line', {}), time.time(), _mem()
        try:
            need = 0 if a[2:3] == ['off'] else float((a[2:3] or [''])[0])
        except ValueError:
            need = -1
        if need < 0 or need != need or m and need > m[0]:
            print('HEAVY REFUSED: heavy <helper> <job> <GB it needs> "<what>", or off')
            return 1
        if not need:
            run.pop(pid, None)
            print('Off the list of heavy things.')
        elif pid not in run:
            me = line.setdefault(pid, {'t': now})
            me['seen'] = now
            every = [r for y in st['plans'] if y['session'] in _load('round.json').get('working', []) for r in y.get('heavy', {}).values()]
            free = m[1] - sum(r['gb'] for r in every if now - r['t'] < WARM) if m else 0   # just started: not in the PC's own number yet
            first = [p for p, l in line.items() if p != pid and l['t'] < me['t'] and now - l['seen'] < SEEN]
            # one alone always goes: nothing here would ever free more memory for it
            if m and (first or every and free - need < min(SPARE, m[0] * 0.15)):
                me['why'] = f"{free:.1f} GB free, {need:g} needed and {min(SPARE, m[0] * 0.15):.0f} stay free. Running: {', '.join(r['what'] for r in every) or 'nothing'}; {len(first)} before you"
                _save_stamp(st)
                return None
            if now - me['t'] > 60:
                x.setdefault('lost', []).append([f'{i} waited for free memory', now - me['t']])
            del line[pid]
            run[pid] = {'gb': need, 'what': f"{' '.join(a[3:4]) if a[3:4] != ['--session'] else 'something'} ({pid})", 't': now}
            print('YOURS: start it now, stop it when you are through, then `heavy` with off.')
        else:
            print('YOURS already.')
    elif what == 'pin':
        text = ' '.join((a[2:3] or [''])[0].split())
        if not text or text.startswith('--') or len(text) > 400:
            print('PIN REFUSED: pin <helper> <job> "<what the others of the lane must know, at most 400 characters>"')
            return 1
        x.setdefault('pins', []).append({'lane': x['items'][i]['from'], 'by': i, 'text': text})
        print('Pinned: every later job of this lane shows it.')
    elif what == 'share':
        k, text, free, items = (a[2:3] or [''])[0], ' '.join((a[3:4] or [''])[0].split()), '--free' in a, x['items']
        uses = _opt(a, '--uses').replace(',', ' ').split() if '--uses' in a else None
        o, boss = items.get(k, {}), items[i]['stage'] != 'build'
        bad = (f'{k or "nothing"} is no job of the round' if not o else 'a builder changes only what its own job gives' if k != i and not boss else
               '' if free and boss and o['stage'] == 'build' and not o.get('holder') else '--free is for the one who agrees the shared info, about a job nobody has begun' if free else
               '' if uses and boss and (uses == ['none'] or all(u in items and u != k for u in uses)) else '--uses is for whoever agrees or merges, and names jobs or tasks of the round, or none' if uses is not None else
               f'share <helper> <its job> <job that makes it> "<names, formats, units, values: exact, at most {GIVES_MAX} characters>"' if not text or text.startswith('--') or len(text) > GIVES_MAX else '')
        if bad:
            print(f'SHARE REFUSED: {bad}')
            return 1
        if free:
            plan = items.get(o['from'], {}).get('after', ())
            o['uses'] = list(dict.fromkeys([*o.get('uses', ()), *(b for b in o['after'] if b not in plan)]))
            o['after'] = [b for b in o['after'] if b in plan]
            print(f"{k} starts with the others" + (f", but the user's plan lets it wait for {', '.join(o['after'])}." if o['after'] else '.'))
        elif uses:
            o['uses'] = [] if uses == ['none'] else uses
            print(f"{k} uses {', '.join(o['uses']) or 'nothing of others'} now.")
        else:
            now_ = time.time()
            o.update(gives='' if text.lower().strip('.') == 'none' else text, told=now_, **({'read': now_} if k == i else {}))
            print(f"Shared: {k} gives this now. Built against it: {', '.join(u for u in items if k in _uses(items, u)) or 'nobody yet'}; the gate tells them.")
        _shared_file(x)
    elif what == 'claim':
        kind, num = ' '.join(a[2:4]) if len(a) > 3 and '--session' not in a[2:4] else '', x.setdefault('claims', {})
        if not kind or num.get(kind.lower(), i) != i:
            print(f"CLAIM REFUSED: {f'{kind} belongs to {num[kind.lower()]}' if kind else 'needs <what> and <number>'}. Taken: {', '.join(f'{k} ({j})' for k, j in num.items()) or 'none'}")
            return 1
        num[kind.lower()] = i
        print(f'{kind} is reserved for {i}.')
    else:
        had, later = set(x['items']), len(x.get('next', []))
        why = _finish(x, pid, i, a)
        if why:
            print(f'DONE REFUSED: {why}')
            return 1
        if x.get('next', [])[later:]:
            print(f"FOR THE NEXT ROUND: {', '.join(str(r['id']) for r in x['next'][later:])}")
        if set(x['items']) - had:
            print(f"TAKEN ON THE LIST: {', '.join(k for k in x['items'] if k not in had)}")
        print(_hold(x, pid, i))
    _save_stamp(st)
    return 0


def _at(t):
    return time.strftime('%H:%M', time.localtime(t))


def _line(x):
    """Who stands in line for files now: jobs that others wait for first, then whoever asked first."""
    now = time.time()
    return sorted(((p, h) for p, h in x['men'].items() if h.get('item') and h.get('asked') and now - h.get('seen', 0) < SEEN),
                  key=lambda m: (not _wanted(x['items'], m[1]['item']), m[1]['asked']))


def _ahead(x, pid):
    """The jobs that stand before this helper's in line for one of its files."""
    line = _line(x)
    k = next((n for n, (p, _) in enumerate(line) if p == pid), 0)
    return [h['item'] for _, h in line[:k] if _clash(h['wants'], x['men'][pid]['wants'])]


def _place(a):
    """What one in line is told: who has its files, since when, and its place."""
    x = _live(_load('stamp.json'), _opt(a, '--session')) or {}
    h = x.get('men', {}).get(a[1])
    if not h or not h.get('asked'):
        return 'NOT YET: run the same command again.'
    has = '; '.join(f"{', '.join(map(os.path.basename, t['files']))}: {j} ({x['items'][j].get('holder')}) since {_at(t['t'])}"
                    for j, t in x.get('turns', {}).items() if _clash(t['files'], h['wants']))
    before = _ahead(x, a[1])
    return (f"NOT YET. In use: {has or 'nothing'}. You are number {len(before) + 1} in line" + (f", after {', '.join(before)}" if before else '')
            + f", since {_at(h['asked'])}. You keep your place: run the same command again.")


def _heavy_place(a):
    x = _live(_load('stamp.json'), _opt(a, '--session')) or {}
    return f"NOT YET: {x.get('heavy_line', {}).get(a[1], {}).get('why', '')}. You keep your place: run the same command again, or do another part first."


def _walk(files):
    """The files themselves, those inside a named folder too (at most 200: a turn is not the place to read a whole tree)."""
    out = []
    for p in files:
        for d, _, names in os.walk(p) if os.path.isdir(p) else [(os.path.dirname(p), [], [os.path.basename(p)])]:
            out += [os.path.join(d, n) for n in names]
            if len(out) >= 200:
                return out[:200]
    return out


def _touch(files):
    """When one of them was changed last."""
    return max([os.path.getmtime(p) for p in _walk(files) if os.path.isfile(p)], default=0)


def _lines(p):
    """The lines of a text file ([] = not there, None = not text, or too big to compare)."""
    try:
        if os.path.getsize(p) > 2 ** 20:
            return None
        with open(p, 'rb') as f:
            b = f.read()
    except OSError:
        return []
    return None if b'\0' in b else b.decode('utf8', 'replace').splitlines()


def _snap(x, i, kind):
    return os.path.join(x['board'], 'jobs', 'joins', f'{i}.{kind}.json')


def _snapped(x, i, kind):
    try:
        with open(_snap(x, i, kind), encoding='utf8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _keep_snap(x, i, kind, obj):
    os.makedirs(os.path.dirname(_snap(x, i, kind)), exist_ok=True)
    with open(_snap(x, i, kind) + '.tmp', 'w', encoding='utf8') as f:
        json.dump(obj, f)
    _swap(_snap(x, i, kind))


def _under(x, i, n):
    """The file a lane copy lies over: what the finished lanes made of it, else the original."""
    return next((q for q in (os.path.join(x['joined'], n),) if os.path.exists(q)), os.path.join(x['real'], n))


def _orig(x, p, i):
    """The file that counts for this place of the lane copy: the one there, else the one under it."""
    return p if os.path.exists(p) else _under(x, i, os.path.relpath(p, _real(_area(x, i))))


def _before(x, i, files):
    """Keep what the files of a turn held when it began (the first time counts: a helper that was gone may have left half a join)."""
    old = _snapped(x, i, 'before')
    _keep_snap(x, i, 'before', {**{p: _lines(_orig(x, p, i)) for p in _walk(files) if p not in old}, **old})


def _since(x, i):
    """The joins of other jobs since this one's work copy was made."""
    log = x['items'][i]['log']
    t0 = max([l['t0'] for l in log if l['stage'] == 'build'], default=0) or x['men'][x['items'][i]['holder']]['t']
    return t0, [e for e in x.get('joins', []) if e['t'] > t0 and e['job'] != i and x['items'][e['job']]['from'] == x['items'][i]['from']]


def _others(x, i, files):
    """What others put into the lane copy since this job's work copy was made."""
    t0, got = _since(x, i)
    same = [f"{', '.join(os.path.basename(p) for p in e['files'] if _clash([p], files))} by {e['job']} at {_at(e['t'])}" for e in got if _clash(e['files'], files)]
    return (f"\nCHANGED BY OTHERS SINCE YOUR WORK COPY WAS MADE ({_at(t0)}): {'; '.join(same)}. Merge into what is there now; what they added stays." if same else
            f"\nNobody else changed these files since your work copy was made ({_at(t0)})."
            + (f" Other files were: by {', '.join(dict.fromkeys(e['job'] for e in got))}." if got else ''))


def _tally(lines):
    out = {}
    for l in lines or []:
        if len(l.strip()) > 3:   # a lone brace says nothing
            out[l.strip()] = out.get(l.strip(), 0) + 1
    return out


def _compare(x, i):
    """The lane copy before and after this join: (the changed files, {job: lines it had added since the work copy was made and that are gone now})."""
    before = _snapped(x, i, 'before')
    after = {p: _lines(_orig(x, p, i)) for p in {*before, *_walk(x['turns'][i]['files'])}}
    for p in after:   # a file of a named folder that came in with this turn
        if p not in before:
            before[p] = _lines(_under(x, i, os.path.relpath(p, _real(_area(x, i)))))
    changed = [p for p in after if after[p] != before.get(p, []) or after[p] is None]
    lost = {}
    for e in _since(x, i)[1]:
        added = _snapped(x, e['job'], 'added')
        for p in (p for p in changed if p in added):
            was, now = _tally(before.get(p)), _tally(after[p])
            gone = [l for l in added[p] if was.get(l, 0) > now.get(l, 0)]
            if gone:
                lost.setdefault(e['job'], []).extend(f'{os.path.basename(p)}: {l[:110]}' for l in gone)
    new = {}
    for p in changed:
        was = _tally(before.get(p))
        new[p] = [l for l, n in _tally(after[p]).items() if n > was.get(l, 0)]
    return changed, lost, new


def _touched(x, i, names):
    """The files a helper names, as full paths in the lane copy: (paths, what is wrong with them)."""
    if not names:
        return [], 'name every file or folder of the lane copy that this job changes, after the job. It changes nothing there: no `join`, but `done` with --nothing "<why>"'
    root, out = _real(_area(x, i)), []
    for n in names:
        p = _real(os.path.join(root, re.sub(r'^/([A-Za-z])/', r'\1:/', _local(n)) if WIN else _local(n)))
        if '*' in n or not _inside(p, root) or not (p == root or os.path.isdir(os.path.dirname(p)) or any(os.path.isdir(os.path.dirname(os.path.join(b, os.path.relpath(p, root)))) for b in (x['joined'], x['real']))):
            return [], f"{n} is no place in the lane copy. Name it as it is called inside {_area(x, i)}; of a new folder, name the folder"
        out.append(p)
    return out, ''


def _clash(a, b):
    """One of these files is, or lies in, one of those."""
    return any(p == q or p.startswith(q + os.sep) or q.startswith(p + os.sep) for p in a for q in b)


def _put(x, i, dropped, need=False):
    """Write down what this turn put into the lane copy. Returns why it does not count ('' = it does). need: it has to hold something."""
    root, it = _real(_area(x, i)), x['items'][i]
    same = _spare(x, i, [os.path.relpath(q, root) for q in _walk(x['turns'][i]['files'])])
    if same:
        return f"these files of the lane copy are the same as the original: {_some(same)}. Delete them there: only changed files are kept"
    changed, lost, added = _compare(x, i)
    it['put'] = bool(it.get('put') or any(os.path.isfile(p) for p in changed))
    if need and not it['put'] and not dropped:
        return (f"nothing of your job is in the lane copy {_area(x, i)}: copy your changed files from {_work(x, i)} into it, run the check there, then `done`. "
                'It truly changes nothing: --nothing "<why>"')
    if lost and not dropped:
        return ('your join took out lines that other jobs had put there since your work copy was made. Put them back, or say why they go with --dropped "<why>":\n'
                + '\n'.join(f'{j}: {l}' for j, ls in lost.items() for l in ls[:6]))
    _keep_snap(x, i, 'added', added)
    x.setdefault('joins', []).append({'job': i, 't': time.time(), 'files': changed})
    it['files'] = [os.path.relpath(q, root).replace(chr(92), '/') for q in changed][:40] or it['files']
    return ''


def _spare(x, i, names=None):
    """Files a lane copy or the new program holds without need. Put back to the original is a change when a finished lane had changed it."""
    root = _real(_area(x, i))
    return [n for n in _needless(root, x['real'], names) if x['items'][i].get('whole') or not os.path.exists(os.path.join(x['joined'], n))]


def _begun(x, lane):
    """When the first builder of this lane, or of this group of lanes, made its work copy."""
    lanes = _bases(x['items'], lane)
    return min([it['begun'] for it in x['items'].values() if it['from'] in lanes and 'of' not in it and it.get('begun') and it['stage'] != 'split'], default=0)


def _inside_names(root):
    return [n.replace(chr(92), '/') for n in _held(root)]


def _behind(x, it, to):
    """The files of a group that lack what a merge put into the new program after their lanes began (round pt20: three groups went on with the older ones)."""
    out, landed = [], x.get('landed', {})
    owner = {n: t for t in landed for n in _snapped(x, t, 'lane')}
    for n in (n for n in _inside_names(to) if n in owner):
        here, there, real = (os.path.join(d, n) for d in (to, x['joined'], x['real']))
        if landed[owner[n]] < min((_begun(x, t) for t in it['lanes'] if os.path.exists(os.path.join(_lane_dir(x, t), n))), default=0) or not os.path.exists(there):
            continue
        texts = [_lines(p) for p in (here, there, real)]
        h, j, r = map(_tally, texts)
        gone = [l for l in {**r, **j} if (h.get(l, 0) < j.get(l, 0) if j.get(l, 0) > r.get(l, 0) else h.get(l, 0) > j.get(l, 0) if j.get(l, 0) < r.get(l, 0) else False)]
        if gone or None in texts and not _equal(here, there):
            here, there, real = (p.replace(chr(92), '/') for p in (here, there, real))
            out.append(f"{n}: {here} is older than what {owner[n]} put into the new program, {there}{f' (such as: {gone[0][:80]})' if gone else ''}, the original is {real}")
    return out


def _still_named(x):
    """The files of the program that still name one the round takes out (round pt20: the build list did, and the real build would have failed)."""
    names, seen, out = {os.path.basename(n): n for n in _gone(x)}, {n.replace(chr(92), '/') for n in _gone(x)}, []
    if not names:
        return out
    pat = re.compile(rb'(?<![\w.-])(' + b'|'.join(re.escape(n.encode()) for n in names) + rb')(?![\w-])')
    for root in (x['joined'], x['real']):
        for n in _inside_names(root):
            p = os.path.join(root, n)
            # shortcut: files up to 256 KB, lists and code are smaller; raise it when a list is missed
            if n in seen or n == DELETED or os.path.getsize(p) > 2 ** 18:
                continue
            seen.add(n)
            with open(p, 'rb') as f:
                b = f.read()
            m = None if b'\0' in b else pat.search(b)
            if m:
                out.append(f'{n} names {names[m[1].decode()]}')
    return out


def bring(pid, i, session):
    """Put the files of the checked lanes into their group, or into the new program, as far as nobody else changed them. The others are named: they are merged by hand."""
    import shutil
    x = _live(_load('stamp.json'), session)
    it = (x or {}).get('items', {}).get(i, {})
    if it.get('stage') != 'merge' or it.get('holder') != pid:
        print(f'BRING REFUSED: {pid} holds no merge {i}')
        return 1
    put, hand, landed = 0, [], x.get('landed', {}) if it.get('whole') else {}
    owner = {n: t for t in landed for n in _snapped(x, t, 'lane')}
    to = _area(x, i)
    os.makedirs(to, exist_ok=True)
    done = _snapped(x, i, 'brought')   # run twice: what was merged by hand meanwhile stays
    for t in it['lanes']:
        root = _lane_dir(x, t)
        for n in _inside_names(root):
            src, dst = os.path.join(root, n), os.path.join(to, n)
            if n == DELETED:
                names = dict.fromkeys(_gone(x, to) + [l.strip() for l in _lines(src) or [] if l.strip()])
                with open(dst, 'w', encoding='utf8') as f:
                    f.write('\n'.join(names) + '\n')
                continue
            if f'{t}/{n}' in done and os.path.exists(dst):
                owner[n] = t
                continue
            # made from the version that is there: the lane that put it there was in before this one began
            newer = n in owner and landed.get(owner[n], time.time()) < _begun(x, t)
            if newer or not os.path.exists(dst):
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copyfile(src, dst + '.bringing')
                os.replace(dst + '.bringing', dst)
                put, done[f'{t}/{n}'], owner[n] = put + 1, 1, t
            elif not _equal(src, dst):
                hand.append(f"{n}: {t} has {src.replace(chr(92), '/')}, {os.path.join(to, n).replace(chr(92), '/')} is from {owner.get(n, 'an earlier try')}, the original is {_under(x, i, n).replace(chr(92), '/')}")
    hand += [f'{n}: one lane takes it out ({DELETED}), another one changed it. Keep the file or the line, not both' for n in _gone(x, to) if os.path.exists(os.path.join(to, n))]
    hand += [] if it.get('whole') else _behind(x, it, to)
    _keep_snap(x, i, 'brought', done)
    print(f"{put} files put into {to}." + (f"\nBY HAND, both sides stay ({len(hand)}):\n" + '\n'.join(hand) if hand else ' Nothing to merge by hand.'))
    named = _still_named(x) if it.get('whole') else []
    if named:
        print(f"TAKEN OUT BUT STILL NAMED ({len(named)}): a build list or code among these has to change too:\n" + '\n'.join(named[:20]))
    return 0


def _log_end(log):
    """The exit code a saved test log ends with (None = it is no finished log)."""
    lines = open(log, encoding='utf8', errors='replace').read().replace('\0', '').split('\n') if os.path.isfile(log) else []
    m = re.fullmatch(r'\W*EXIT (-?\d+)\s*', next((l for l in reversed(lines) if l.strip()), ''))
    return m and m[1]


def _land(x, i, a, not_done, dropped):
    """The end of a merge: every line of every lane is in the group or the new program, and the tests ran. Returns why it is not ('' = the lanes are in)."""
    items, it, landed, to = x['items'], x['items'][i], x.setdefault('landed', {}), _area(x, i)
    back, log = _opt(a, '--back').replace(',', ' ').split(), _opt(a, '--tests').strip()
    check, whole = {items[k]['from']: k for k in it['of']}, it.get('whole')
    bad = [t for t in back if t not in check or 'lanes' in items[check[t]] or items[check[t]].get('again')]
    if bad:
        return f"--back names a lane of this merge that was not sent back before; {', '.join(bad)} is not one: fix it here, or say it with --open"
    if '--back' in a and not (back and not_done):
        return '--back needs a lane, and --not "<what is broken>"'
    owed = [l['cmd'] for l in x.get('later', []) if it.get('last') and not l.get('ran')]
    if owed or not NO_TESTS.match(log):
        code = _log_end(log)
        if code is None:
            return f'--tests names the saved output of the tests, which ends with a line EXIT <code>; {log or "nothing"} is none: <tests> > <log> 2>&1; echo "EXIT $?" >> <log>' + (f". Left for this merge: {' ; '.join(owed)}" if owed else '')
        if os.path.getmtime(log) < it['begun']:
            return f'{log} is older than this merge: run the tests on what is there now'
        if code != '0' and not _opt(a, '--despite').strip():
            return f'the tests ended with EXIT {code}: fix it, send the broken lane --back, or say with --despite which fail and why they may'
    ours, added, gone, lost = [t for t in it['lanes'] if t not in back], {}, set(_gone(x, to)), []
    for t in it['lanes']:
        root = _lane_dir(x, t)
        added[t] = {}
        for n in _inside_names(root):
            if n != DELETED:
                was = _tally(_lines(os.path.join(x['real'], n)))
                added[t][n] = [l for l, c in _tally(_lines(os.path.join(root, n))).items() if c > was.get(l, 0)]
        lost += [f'{t}: {n} is not in {DELETED}' for n in (l.strip() for l in _lines(os.path.join(root, DELETED)) or []) if n and n not in gone and t in ours]
    both = [n for n in gone if os.path.exists(os.path.join(to, n))]
    if both:
        return f"{_some(both)}: in {to} and in its {DELETED} too. Keep the file or the line, not both"
    for t in back:
        left = [n for n in added[t] if _equal(os.path.join(_lane_dir(x, t), n), os.path.join(to, n)) and not any(n in added[o] for o in ours)]
        if left:
            return f"{t} goes back, and its files are still in {to}: {_some(left)}. Take them out, run the tests again"
    begun = {t: _begun(x, t) for t in ours}
    for t, files in {**{t: _snapped(x, t, 'lane') for t in landed if whole}, **{t: added[t] for t in ours}}.items():
        for n, new in files.items():
            p = os.path.join(to, n)
            # a lane that was in before another began is what that one built on: what it took out, it took out on purpose
            heirs = [added[o][n] for o in ours if t not in ours and n in added[o] and begun[o] > landed[t]]
            if heirs:
                new = [l for l in new if all(l in h for h in heirs)]
            if not os.path.exists(p):
                lost += [f'{t}: {n} is missing'] if n not in gone and not heirs and not (t in ours and _equal(os.path.join(_lane_dir(x, t), n), os.path.join(x['real'], n))) else []
            elif new and _lines(p) is not None:
                now = _tally(_lines(p))
                lost += [f'{t}: {n}: {l[:110]}' for l in new if l not in now]
            elif t in ours and _lines(p) is None and not _equal(os.path.join(_lane_dir(x, t), n), p):
                lost += [f'{t}: {n} is not the file of this lane (no text, so the two cannot be compared line by line)']
    if lost and not dropped:
        return (f'{to} does not hold all of the lanes. Put it in, or say why it goes with --dropped "<why>":\n' + '\n'.join(lost[:12]) + (f'\nand {len(lost) - 12} more' if len(lost) > 12 else ''))
    if whole:
        if x.get('disk'):
            x['disk']['joined'] = max(x['disk']['joined'], _size(x['joined']))
        x['tests'] = (log if NO_TESTS.match(log) else os.path.abspath(log)) if it.get('last') else ''   # a merge that others waited for ran only a part of them
        for l in x.get('later', []) if it.get('last') else ():
            l['ran'] = True
        for t in ours:
            for k in _checks(items, check[t]):
                items[k]['landed'] = True
            landed.update(dict.fromkeys((t, *_bases(items, t)), time.time()))
        # what is gone from here on was taken out on purpose: only what is there now is asked of the next merge
        for t in landed:
            kept = {}
            for n, new in (added[t] if t in ours else _snapped(x, t, 'lane')).items():
                if os.path.exists(os.path.join(to, n)):
                    now = _tally(_lines(os.path.join(to, n))) if new else {}
                    kept[n] = [l for l in new if l in now]
            _keep_snap(x, t, 'lane', kept)
    for t in ours:
        if os.path.isdir(_lane_dir(x, t)):
            DROP.append(_lane_dir(x, t))
    if not ours:   # all of them were sent back: there is nothing to put anywhere
        it['landed'] = True
    for t in back:
        items[f'{check[t]}-again'] = {**items[check[t]], 'stage': 'audit', 'log': [], 'since': time.time(), 'born': time.time(), 'again': True, 'merge': None, 'holder': None,
                                      'what': f"{t} does not work with the others: {not_done}. Repair it in its lane copy."}
        it['lanes'].remove(t)
        it['of'].remove(check[t])
    return ''


def _finish(x, pid, i, a):
    """Move a job one level on. Returns why it does not ('' = moved)."""
    it, s, h, items = x['items'][i], x['items'][i]['stage'], x['men'][pid], x['items']
    not_done, nothing, owner, dropped, point, by, later = (_opt(a, k).strip() for k in ('--not', '--nothing', '--owner', '--dropped', '--open', '--covered-by', '--later'))
    if by:
        if by not in items or by == i or items[by]['stage'] != 'done' or items[by].get('covered'):
            return f'--covered-by names a job that is joined. {by}: ' + ('hand yours back with --after ' + by if by in items and by != i and not _over(items, by) else 'not one')
        nothing = nothing or f'covered by {by}'
    closes, back = (_opt(a, k).replace(',', ' ').split() for k in ('--closes', '--after'))
    if s in DOES:   # else the user cancelled it meanwhile
        p, f, new, mine = _notes(x, i, s), _notes(x, i, 'jobs', 'json'), {}, i in x.get('turns', {})
        if not (os.path.isfile(p) and os.path.getsize(p) > 20):
            return f'write your notes first: {p}'
        loose = _loose(items) if s == 'tie' else []
        if loose:
            return 'loose ends of the shared info are left. `share` settles each (the info, "none", or --uses):\n' + '\n'.join(loose)
        seams = re.search(r'SEAM FAULTS:\**[ \t]*(\d+)', open(p, encoding='utf8', errors='replace').read()) if s == 'merge' else None
        if s == 'merge' and not seams:
            return f'{p} needs the line SEAM FAULTS: <how many things did not fit between the parts, 0 when all did>'
        if back:
            bad = [b for b in back if b not in items or b == i or _over(items, b)]
            if bad or s != 'build':
                return ('--after is for a builder, and names jobs of the round that are not over'
                        + (f": {', '.join(bad)} is over already, or no job of it" if bad else ''))
            bad = _circle({**items, i: dict(it, after=[*it['after'], *back])})
            if bad:
                return bad[0]
            why = _put(x, i, dropped) if mine else ''   # the part that works is in; the rest waits on the board
            if why:
                return why
            x.get('turns', {}).pop(i, None)
            it['after'] = list(dict.fromkeys([*it['after'], *back]))
            if not mine:   # a part that was joined is work that stays
                x.setdefault('lost', []).append([f"{i} was begun before {', '.join(back)}, which it rests on", time.time() - h['t']])
            it['holder'], h['item'], h['asked'] = None, None, None
            return ''
        end = s in ('audit', 'merge', 'tie')
        if end and owner:   # the lane goes on, the question stays open
            point, owner = '; '.join(t for t in (point, f'waits for the user: {owner}') if t), ''
        first = _waits(items, i) if s == 'build' and not not_done else []
        if first:
            return f"{i} rests on {', '.join(first)}, not joined yet: `done` with --after {','.join(first)} hands it back until they are"
        if nothing and (s != 'build' or mine and any(os.path.isfile(q) for q in _compare(x, i)[0])):
            return '--nothing is for a job that changed nothing: ' + ('you changed files of the lane copy, so put them back or say what changed' if mine else 'say it in your notes')
        if s == 'build' and not (mine or not_done or nothing or owner):
            return (f"{i} is not joined yet: `{_call(x, 'join', pid, i, 'FILES')}` (FILES: what it changes there), put it into {_area(x, i)}, run its check there. "
                    'It changes nothing there: `done` with --nothing "<why>"')
        try:
            rows = json.load(open(f, encoding='utf-8-sig')) if os.path.isfile(f) else None
        except ValueError as e:
            return f'{f} is not valid JSON: {e}'
        if s == 'scout' and rows is None:
            return f'write the list of jobs first: {f} ([] when all of it is already done)'
        if rows and end:
            return f'a check or a merge takes no new jobs, nobody builds after it: fix it yourself, or say it with --not or --open, and delete {f}'
        full, got = it.get('items', 1), _opt(a, '--count').replace(',', '')
        if full > 1 and s != 'scout' and not (nothing or owner):
            if not got.isdigit():
                return f'this job covers {full:,} things: add --count <how many are done and checked>'
            if s == 'build' and int(got) < full:
                not_done = '; '.join(t for t in (f'{int(got):,} of {full:,} done', not_done) if t)
        if s == 'audit' and it.get('screen') and not (nothing or owner):
            m = re.search(r'CLICKS:\**[ \t]*(.+)', open(p, encoding='utf8', errors='replace').read())
            why = _clicks(m[1]) if m else 'the line is missing'
            if why and not (not_done and not m):
                return f'the user sees or clicks this, so {p} needs the line CLICKS: <first button> -> <next> -> <what is then seen>, done with the real mouse and keys ({why}). Could not: CLICKS: none: <why>'
            if m and re.match(r'none\W', m[1], re.I):
                point = '; '.join(t for t in ('not clicked through: ' + re.sub(r'^none\W+', '', m[1], flags=re.I), point) if t)
        cover = [c for c in closes if c in items and not items[c].get('open') and items[c]['stage'] in DOES and not items[c].get('holder') and s == 'build' and c != i]
        bad = [c for c in closes if c not in cover and not items.get(c, {}).get('open')]
        if bad:
            return f"--closes names jobs with an open point, or (from a builder) jobs nobody has begun; {', '.join(bad)} is neither"
        late = {}   # jobs of the list that now have to wait for a new one
        put_off = rows if s == 'build' and rows else []
        if not isinstance(put_off, list) or not all(isinstance(r, dict) and r.get('id') and r.get('what') for r in put_off):
            return f'{f} is not a list of jobs, each with "id" and "what": {SHAPE}'
        if rows is not None and s == 'scout':
            new, bad = _jobs(rows, x['items'], it['from'], 'build')
            for k, n in new.items():
                for b in (b for b in n['before'] if b in x['items']):
                    o = late.setdefault(b, dict(x['items'][b]))
                    o['after'] = o['after'] + [k]
                    if b == i or o['stage'] not in DOES or b in x.get('turns', {}) or b in cover:
                        bad.append(f'{b} cannot wait for {k} any more: it is over, being joined, or the job you hand on')
            bad = bad or _circle({**x['items'], **new, **late, i: dict(it, stage='split')})
            if bad:
                return f"{f}: {'; '.join(bad)}"
            bad = []
            for k, n in new.items():
                same = {o: _near(n['files'], items[o]['files']) for o in items if o not in (i, *n['uses'], *n['after'], *n['before'], *cover) and items[o]['from'] not in n['uses'] and items[o]['stage'] not in ('cancelled', 'split')}
                same = {o: f for o, f in same.items() if f}
                if same and not n['unlike']:
                    words = lambda t: {w for w in re.findall(r'\w{4,}', t.lower())}
                    near = sorted(same, key=lambda o: (-len(words(n['what']) & words(items[o]['what'])), items[o]['stage'] == 'done'))
                    bad.append(f"new {k} ({', '.join(n['files'][:3])}): {n['what'][:120]}\n" + '\n'.join(
                        f"    {o} ({'joined' if items[o]['stage'] == 'done' else 'open'}; {', '.join(same[o][:2])}): {items[o]['what'][:120]}" for o in near[:8])
                        + (f'\n    and {len(near) - 8} more' if len(near) > 8 else ''))
            if bad:
                return ('there are jobs on the same files, open or joined. The same work: take yours out of ' + f + '. It needs something of one of them: "uses". '
                        'Else say in the new job why it is none of them: "unlike": "<why>". Then run `done` again.\n' + '\n'.join(bad))
        # a list under another name is read by nobody: two jobs were lost that way (round om1)
        for q in sorted(os.listdir(os.path.dirname(p))):
            if re.fullmatch(re.escape(i) + r'\.jobs.*\.json', q, re.I) and q.lower() != os.path.basename(f).lower():
                try:
                    ids = [r['id'] for r in json.load(open(os.path.join(os.path.dirname(p), q), encoding='utf-8-sig'))]
                except (ValueError, TypeError, KeyError):
                    return f'{q} is not a list of jobs, and nobody reads it: the list goes into {f}'
                lost = [k for k in ids if str(k).lower() not in {n.lower() for n in (*x['items'], *new, *(r['id'] for r in put_off))}]
                if lost:
                    return f"{q} holds jobs that are on no list: {', '.join(map(str, lost))}. New jobs go into {f}: put them there and run `done` again"
        if mine:
            why = _put(x, i, dropped, not (not_done or nothing or owner))
            if why:
                return why
        elif end and s != 'tie':
            same = _spare(x, i)
            if same:
                return f"{_area(x, i)} holds files that are the same as the original: {_some(same)}. Delete them there: only changed files are kept"
            why = _land(x, i, a, not_done, dropped) if s == 'merge' else ''
            if why:
                return why
            it['seams'] = int(seams[1]) if seams else 0
            if '--back' in a:
                it['backs'] = len(_opt(a, '--back').replace(',', ' ').split())
                not_done = ''   # that lane is on the list again
        elif s == 'build':   # the files it really changed, by its notes: the scout's list is often short
            m = re.search(r'FILES:\**[ \t]*(.+)', open(p, encoding='utf8', errors='replace').read())
            more = [q.strip(' `*.') for q in re.split(r'[,;]', m[1])] if m else []
            it['files'] = list(dict.fromkeys(it['files'] + [q for q in more if re.fullmatch(r'\S*[\w-]\.\w{1,8}', q)]))[:40]
        if rows is not None and not end:
            # read once: the next level may find more and write its own. Not a name anybody would write to
            os.replace(f, _notes(x, i, f'taken-by-the-gate.{s}', 'json'))
        if put_off:   # round r11 grew from 19 jobs to 98, up to five finds deep: 18 helpers or 1,000, the replay took the same time
            x.setdefault('next', []).extend({'by': i, **r} for r in put_off)
            with open(_notes(x, 'next', 'round', 'json'), 'w', encoding='utf8') as h_:
                json.dump(x['next'], h_, indent=1, ensure_ascii=False)
        if s == 'scout':
            it['empty'] = not new   # done already, says the scout: the check of the lane proves it
        it['stage'] = 'split' if new and s == 'scout' else 'done'
        if s == 'tie':
            _shared_file(x)
        if s == 'audit' and not any(True for _ in _held(_lane_dir(x, it['from']))):   # nothing changed: nothing to merge
            it['landed'] = True
            x.setdefault('landed', {})[it['from']] = time.time()
        if s == 'build' and (it.get('put') or nothing) and not owner and os.path.isdir(_work(x, i)):
            DROP.append(_work(x, i))
            if x.get('disk'):
                x['disk']['work'] += _size(_work(x, i))
        if full > 1 and got.isdigit():
            it['count'] = int(got)
        if later:
            x.setdefault('later', []).append({'job': i, 'cmd': ' '.join(later.split())})
        if i in closes and it.get('open'):   # before a new point of this level is written down
            it['closed'] = f"{it.pop('open')} (settled by {i})"
        if not_done or point:
            it['open'] = f"{s}{', NOT JOINED' if s == 'build' and not it.get('put') and not nothing else ''}: {'; '.join(t for t in (not_done, point) if t)}"
            it['short'] = bool(not_done)
        if by:
            it['covered'] = by
        if nothing:
            it['nothing'] = nothing
        if owner:
            it.update(stage='owner', open=f'waits for the user: {owner}')
        now = time.time()
        for c in cover:
            items[c].update(stage='done', nothing=f'covered by {i}', covered=i)
        for c in (c for c in closes if c not in cover and c != i):
            x['items'][c]['closed'] = f"{x['items'][c].pop('open')} (settled by {i})"
        for b, o in late.items():
            if o.get('holder') and o['stage'] != 'scout':   # a scout only looks; its jobs will wait
                x.setdefault('lost', []).append([f"{b} was put back on the list: it has to wait for {o['after'][-1]}", now - x['men'][o['holder']]['t']])
                x['men'][o['holder']].update({'state': 'woken', 'told': False, 'item': None, 'asked': None, 't': now, 'late': False, 'for': None, 'stop': True})
                o['holder'] = None
        x['items'].update({**late, **new})
        todo = [it2 for it2 in items.values() if it2['stage'] not in OVER]
        if (s == 'scout' and todo and all(o['stage'] == 'build' and o.get('sized') and not o.get('holder') and not o['log'] for o in todo)
                and not any(l['stage'] != 'scout' for o in items.values() for l in o['log']) and sum(o['steps'] for o in todo) <= ONE_AGENT):
            x['small'] = {'n': sum(o['steps'] for o in todo), 'jobs': [k for k, o in items.items() if o in todo]}   # the scouts counted: less than the plan said
            for o in todo:
                o['stage'] = 'cancelled'
        mins = (now - h['t'] - (h.get('line') or 0)) / 60   # the time in line is counted by itself
        it['log'].append({'stage': s, 'by': pid, 'min': round(mins, 1), 't0': h['t'], 't1': now, 'ready': h.get('ready') or h['t'], 'line': h.get('line') or 0})
        for k in (it, *new.values()):
            k['since'] = now
        t = _load('times-lanes.json')
        t[h['model']] = (t.get(h['model'], []) + [round(mins, 2)])[-200:]
        _dump('times-lanes.json', t)
    else:
        x.setdefault('lost', []).append([f'{i} was cancelled while {pid} worked on it', time.time() - h['t']])
    x.get('turns', {}).pop(i, None)
    x.get('heavy', {}).pop(pid, None)
    it['holder'], h['item'] = None, None
    return ''


def amend(i, session, note, after, by, settled=''):
    """The dispatcher corrects a job nobody has begun: a note for whoever gets it, what it waits for, or that another job did it."""
    st = _load('stamp.json')
    x = _live(st, session) or {'items': {}}
    it, after, late = x['items'].get(i), after.replace(',', ' ').split(), [r for r in x.get('next', []) if r['id'] == i]
    if settled.strip() and (it and it.get('open') or late):
        if it and it.get('open'):
            it.update(closed=f"{it.pop('open')} (settled: {' '.join(settled.split())})", short=False)
        if late:
            x['next'] = [r for r in x['next'] if r['id'] != i]
            with open(_notes(x, 'next', 'round', 'json'), 'w', encoding='utf8') as f:
                json.dump(x['next'], f, indent=1, ensure_ascii=False)
        _save_stamp(st)
        print(f'{i} is settled: it is off the report.')
        return 0
    if not it and note.strip() and not (after or by) and i.endswith('-check') and i[:-6] in _tasks(x['items']):
        early = x.setdefault('early', {})   # the check comes when its lane is built
        early[i] = '; '.join(t for t in (early.get(i), ' '.join(note.split())) if t)
        _save_stamp(st)
        print(f'{i} is not on the list yet: whoever gets it reads the note.')
        return 0
    bad = (f'{i} has no open point and waits for no next round' if settled.strip() else 'no such job in a round of this session' if not it else
           'a word on it is needed: --note, --after or --covered-by' if not (note or after or by) else
           f"it is {it['stage']}" if it['stage'] not in DOES else
           f"{it['holder']} has it: SendMessage" if it.get('holder') else
           'nobody else did a check or a merge' if by and 'of' in it else
           f'{by} is not joined: only a finished job can have done this one' if by and x['items'].get(by, {}).get('stage') != 'done' else
           'it can wait only for jobs of the round' if [b for b in after if b not in x['items'] or b == i] else '')
    bad = bad or '; '.join(_circle({**x['items'], i: dict(it, after=[*it['after'], *after])}))
    if bad:
        print(f'AMEND REFUSED: {bad}')
        return 1
    it['after'] = list(dict.fromkeys([*it['after'], *after]))
    it['note'] = '; '.join(t for t in (it.get('note'), ' '.join(note.split())) if t)
    if by:
        it.update(stage='done', nothing=f'covered by {by}', covered=by)
    _crew(x)
    _save_stamp(st)
    print(f'{i} corrected.\n{_state(x)}')
    return 0


def look(session, watching=False):
    """`crew`: who to launch or wake now. `watch`: the same, but None while the dispatcher has nothing new to do."""
    st = _load('stamp.json')
    x = _live(st, session)
    if not x:
        print('no round is working for this session')
        return 1
    if not watching:
        _guard_folders(x, session)
        x['time'] = time.time()   # the dispatcher is here: a plan that ran out runs on
    _crew(x)
    orders, quiet, now = _orders(x, fresh=watching), _quiet(x), time.time()
    say = now - x.get('said', 0) >= UPDATE_GAP
    if watching and not orders and not say and quiet.startswith('Nothing'):
        _save_stamp(st)
        return None
    x['said'] = now if say else x['said']
    _save_stamp(st)
    if not watching and any(h.get('item') for h in x['men'].values()):
        print('IN HAND: ' + ', '.join(f"{h['item']} {i}" for i, h in x['men'].items() if h.get('item')))
    print((_state(x) + '\nUPDATE (write exactly this line to the user, nothing else): ' + _update(x, session) if say else _state(x) + '\nNO UPDATE NOW: write nothing.')
          + '\n' + (orders or quiet) + (f'\n{AGAIN}' if orders else ''))
    return 0


def _long_in_turn(data, ti, sid):
    """Why this command is not run now: its helper has files of the test copy, and others may need them."""
    who, cmd = str(data.get('agent_id') or ''), str(ti.get('command') or '')
    if not who:
        return ''
    log, m = _load('agents.json'), re.search(r'gate\.py["\']?\s+(?:take|join|done)\s+(\w+-\d+)', cmd)
    if m:
        if log.get(who) != [sid, m[1]]:
            with _lock():
                log = _load('agents.json')
                _dump('agents.json', {**dict(list(log.items())[-300:]), who: [sid, m[1]]})
        return ''
    x = _live(_load('stamp.json'), sid) if log.get(who, [''])[0] == sid else None
    job = x and x['men'].get(log[who][1], {}).get('item')
    if job and job in x.get('turns', {}) and (ti.get('run_in_background') or float(ti.get('timeout') or 0) > TURN_MS):
        return (f'you hold files of the test copy for {job}, and others may wait for them: only the merge and short tests now, in the foreground, with a timeout of at most {TURN_MS}. '
                'A longer test goes to the end: add --later "<command>" to `done`, and it runs once on the whole.')
    return ''


def _patient(ask, limit, step):
    """Ask under the lock every `step` seconds until there is an answer; the lock is free in between."""
    t = time.time()
    while True:
        with _lock(60):
            code = ask()
        if code is not None or time.time() - t > limit:
            return code
        time.sleep(step)


def _entry(st, plan_path, session):
    p = os.path.abspath(plan_path)
    for x in st.get('plans', []):
        if x.get('plan') == p and x.get('session') == session and x.get('items'):
            return x
    return None


def check(plan_path, session):
    data = json.load(open(plan_path, encoding='utf-8-sig'))
    bad = judge(data)
    working = _load('round.json').get('working', [])
    if session in working:
        bad.append('a round is working: no task is added to a working round. Write it on the next-round list in the '
                   "user's words, tell them, and plan it after `round end`.")
    ls = _lessons()
    if ls and isinstance(data, dict):
        # "lesson_tags": only lessons whose round name starts with, or whose text holds, one of the words are printed
        # (350 lessons cost the dispatcher about 5k tokens a check); no tags: all of them, as before
        tg = data.get('lesson_tags') or []
        tags = [t.strip().lower() for t in ([tg] if isinstance(tg, str) else tg) if isinstance(t, str) and t.strip()]
        hit = lambda l: any(l[3:].lower().startswith(t) or re.search(r'\b' + re.escape(t) + r'\b', l.lower()) for t in tags)
        shown = [l for l in ls if hit(l)] if tags else ls
        if not tags and len(ls) > 40:   # the saving must not hang on the dispatcher remembering a field
            bad.append(f'{len(ls)} lessons are on file and printing them all costs about 5k tokens: set "lesson_tags" '
                       '(this project\'s round prefixes, e.g. ["pt", "pp"]; plain words like "merge" pull in other projects\' lessons) and check again')
            shown = []
        print(f'LESSONS FROM EARLIER ROUNDS ({len(shown)} of {len(ls)}'
              + (f"; tags {', '.join(tags)}: {len(ls) - len(shown)} other lessons not shown" if tags else '')
              + '; the rule of each, the story is in lessons.md): apply each one that touches this round.\n'
              + '\n'.join(re.sub(r'\] WRONG: .*? \| NOW: ', '] NOW: ', l) for l in shown) + '\n')
        if not str(data.get('lessons') or '').strip():
            bad.append('"lessons" is empty: say in the plan how each lesson above that touches this round was applied '
                       '(traps written into RULES.md)')
    near = lambda p: os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(plan_path)), str(p))).replace(chr(92), '/')
    guarded = ['!' + near(p[1:]) if p.startswith('!') else near(p) for p in data['protected']] if not bad else []
    for p in guarded:
        if not os.path.isdir(p.lstrip('!')):
            bad.append(f'"protected": {p} is no folder')
        for k in ('board', 'joined'):
            if not p.startswith('!') and _inside(near(data[k]), p) and not any(q.startswith('!') and _inside(near(data[k]), q[1:]) for q in guarded):
                bad.append(f'"{k}" lies in the protected folder {p}: helpers write there. Leave it out with "!{near(data[k])}"')
    if guarded:   # the copies of the lanes and the builders lie beside `joined`
        guarded += [f"!{near(data['joined'])}{s}" for s in ('_lanes', '_work')]
    if not bad and not os.path.isdir(near(data['real'])):
        bad.append(f'"real": {near(data["real"])} is no folder')
    elif not bad and _inside(near(data['real']), near(data['joined'])):
        bad.append('"joined" is the real program itself, or holds it: name a folder of its own')
    elif not bad:
        for w in (near(data['joined']) + '_lanes', near(data['joined']) + '_work'):
            if os.path.isdir(w) and os.listdir(w):
                bad.append(f'{w} holds copies of an earlier round ({_some(sorted(os.listdir(w)))}), and this one would build on them. Look whether anything in them is worth keeping, then delete them, or name another "joined"')
        same = _needless(near(data['joined']), near(data['real']))
        if same:
            bad.append(f'"joined" holds unchanged files of the real program ({_some(same)}): no copy of the program is made any more. It starts empty; delete them')
    if bad:
        print('PLAN REFUSED:\n  ' + '\n  '.join(bad))
        return 1
    st, path = _load('stamp.json'), os.path.abspath(plan_path)
    plans = [x for x in st.get('plans', []) if (x.get('session') in working or time.time() - x.get('time', 0) < MAX_AGE)
             and not (x.get('plan') == path and x.get('session') == session)]
    items = _jobs(data['tasks'], {}, '')[0]
    for it in items.values():
        it['words'] = it['words'] or str(data['words'])
    x = {'time': time.time(), 'plan': path, 'session': session, 'go': False, 'task': ' '.join(str(data['task']).split()), 'words': str(data['words']), 'board': near(data['board']),
         'real': near(data['real']), 'joined': near(data['joined']), 'protected': guarded, 'items': items, 'men': {}, 'cap': _at_once(),
         'box': _box_spec()}
    _crew(x)
    _save_stamp({'plans': plans + [x]})
    print(f"CHART READY. NOTHING MAY LAUNCH YET.\nSHOW THIS, word for word:\n{_chart(x)}\n"
          'THEN put up this box with AskUserQuestion, word for word (no answers filled in):\n' + json.dumps(x['box'], ensure_ascii=False)
          + f"\nWhen it comes back with Start ticked, run: python gate.py go \"{plan_path}\" --session {session}")
    return 0


def _chart(x):
    """The chart the user sees, the same few lines every round."""
    items, pace = x['items'], _pace()
    waits = [f"{i} after {', '.join(it['after'])}" for i, it in items.items() if it['after']]
    n = len(x['men'])
    time_ = ', '.join(f'{NAMES[m]} {pace[m]:.0f} min' for m in NAMES) + ' per job, measured' if all(pace.values()) else 'not measured yet for this way of working'
    return '\n'.join([f"## Round: {x['task']}",
                      f"**{len(items)} task{'s' * (len(items) > 1)}**, each in its own lane: {', '.join(items)}." + (f" Waits: {'; '.join(waits)}." if waits else ''),
                      f"**Helpers:** {n} Haiku{'s' * (n > 1)} to list the work, a Sonnet for every free job, one Opus per task to check it; they merge side by side. All at {EFFORT} effort.",
                      f'**Time:** {time_}. The time left shows once the work is counted.'])


def go(plan_path, session):
    st = _load('stamp.json')
    x = _entry(st, plan_path, session)
    if not x:
        print('GO REFUSED: this plan was not checked for this session (run `check` first)')
        return 1
    if session in _load('round.json').get('working', []):
        print('GO REFUSED: a round is working')
        return 1
    used = {y.get('go_msg') for y in st.get('plans', []) if y.get('session') == session}   # a box counts for one chart
    # the newest box that IS the after-chart box: another question asked meanwhile does not count
    boxes = [b for b in _load('box.json').get(session, []) if b.get('t', 0) > x['time'] and b.get('t') not in used
             and 'three questions' not in _box_read(b.get('answers'))[3]]
    if not boxes:
        print('GO REFUSED: the user has not answered the after-chart box since this chart was made. Put up the box that '
              '`check` printed (AskUserQuestion, no answers filled in), end your turn if needed, and wait for their ticks.')
        return 1
    start, ram, helpers, why = _box_read(boxes[-1].get('answers'))
    if not start:
        print(f'GO REFUSED: {why}. Nothing starts: ask what to change, re-chart, and put up the box again.')
        return 1
    x.update(go=True, time=time.time(), go_msg=boxes[-1]['t'], ram=ram, cap=min(helpers or _at_once(), _at_once()), men={})
    os.makedirs(x['joined'], exist_ok=True)
    _crew(x)
    _save_stamp(st)
    print(f"GO. Memory: {'unlimited' if ram is None else f'{ram:g} GB'}; helpers at once: {x['cap']}. Now lock the round "
          f"(nobody starts before it): python gate.py round start --name <round> --session {session}")
    return 0


def _refuse(msg):
    sys.stderr.write('big boss: ' + msg + '\n')
    return 2


def _local(p):
    # this machine's own share (//localhost/C$/x) is C:/x
    return re.sub(r'^[\\/]{2}(localhost|127\.0\.0\.1)[\\/]([A-Za-z])\$', r'\2:', os.path.expanduser(p))


def _real(p):
    p = _local(p)
    if re.match(r'[\\/]{2}[^\\/?.]', p):   # another computer: read as text, never looked up (one that does not answer takes 20 s)
        return os.path.normcase(os.path.normpath(p))
    return os.path.normcase(os.path.realpath(p))


def _inside(path, folder):
    a, b = (_real(p) for p in (path, folder))
    return a == b or a.startswith(b.rstrip(os.sep) + os.sep)   # rstrip: the root of a drive already ends with the separator


# a folder that holds one of these is not moved or deleted (the installed places too, when a copy of the gate runs)
ABOVE = (HERE, STATE, PY, *(os.path.join(os.path.expanduser('~'), '.claude', *p) for p in (('skills', 'bigboss'), ('bigboss-state',))))


def _gate_file(f):
    r = _real(f)
    parts = r.split(os.sep)
    auto = any(a == '.claude' and b in ('hooks', 'plugins') for a, b in zip(parts, parts[1:]))   # scripts the app runs by itself
    t = f.lower().replace(chr(92), '/')
    name = os.path.basename(r).split(':')[0].rstrip('. ')   # Windows opens "x.json." and "x.json::$DATA" as x.json
    in_state = _inside(f, STATE) or 'bigboss-state' in t or 'bigbos~' in t
    stem, ext = os.path.splitext(name)
    if (re.fullmatch(HOOK_PROGS, stem) and ext in RUNNABLE) or '/claude-mem/' in t:   # a program another hook starts
        return True
    if ext in RUNNABLE and os.path.dirname(r) in PATH_DIRS:   # any program on the search path: a hook may start it
        return True
    if PY_TEXT and PY_TEXT in t and not re.search(re.escape(PY_TEXT) + r'/(lib/site-packages|scripts|site-packages|dist-packages)(/|$)', t):
        return True   # Python's files by a name that is not looked up (this PC's own network name)
    # in the state folder only the rounds ledger is the dispatcher's to write
    return (_inside(f, HERE) or 'skills/bigboss' in t or (in_state and name != 'rounds.md')
            or (name in SETTINGS and os.path.basename(os.path.dirname(r)) == '.claude')
            or auto or name in ('managed-settings.json', '.claude.json', '.mcp.json') or (_inside(f, PY) and not any(_inside(f, d) for d in PY_OPEN)))


def _names(text):
    """Does this text name the gate's own files (its state, its folder, a settings file)? Running a gate script does not count."""
    c = text.lower().replace(chr(92), '/')
    return bool('bigboss-state' in c or 'bigboss_state' in c or 'bigbos~' in c or re.search(HOME_SETTINGS, c)
                or (re.search(r'\.claude|claude~\d', c) and re.search(r'settings(\.local)?\.json', c))
                or len(re.findall('skills/bigboss', c)) > len(re.findall(RUN_GATE, c)))


def _strings(v):
    if isinstance(v, str):
        yield v
    for x in (v.values() if isinstance(v, dict) else v if isinstance(v, list) else ()):
        yield from _strings(x)


def _unfold(cmd):
    """A command that keeps the gate's path in a variable, with the path written out where it is used. Anything unclear stays as it is, and is refused."""
    m = re.search(r'(?:^|(?<=[;&|\n]))[ \t]*\$?(\w+)[ \t]*=[ \t]*("[^"$`\n]*"|\'[^\'\n]*\'|[^\s;&|"\'`$()]+)[ \t]*(;|\n|&&)', cmd)
    if not m or not re.search(r'skills[/\\]+bigboss[/\\]+gate\.py["\']?$', m[2], re.I):
        return cmd
    rest = cmd[:m.start()] + cmd[m.end():]
    rest = re.sub(r'"?\$(?:' + m[1] + r'(?!\w)|\{' + m[1] + r'\})"?', lambda _: '"' + m[2].strip('"\'') + '"', rest)
    # the name still there (an export, a read from inside a program), or every name exported: not only a shorter way to write it
    return cmd if re.search(r'(?<!\w)' + m[1] + r'(?!\w)|\$\{!|allexport|\bset\s+-\w*a', rest) else rest


def _shell(cmd):
    """Why a shell command is refused ('' = it may run). It reads words, so it narrows the shell; it cannot close it."""
    cmd = _unfold(cmd)
    c = cmd.lower().replace(chr(92), '/')
    if re.search(r'(^|[;&|\n]\s*)(&\s*)?["\']?claude(\.exe|\.cmd)?["\']?(\s|$)', c) or re.search(CLI, c):
        return 'a command-line Claude is a helper outside the chart.'
    if _names(c):
        return ("this command names the gate's own files (its state, its folder or the settings). The only shell use of "
                "them is running a gate script: python <full path of gate.py> <command> ... (--help lists the commands). Read or search them with the Read or Grep tool; they "
                "are changed only with the mode off ('/bigboss off' from the user).")
    if re.search(r'claude_config_dir|managed-settings|disableallhooks|\.mcp\.json', c):
        return "this command names a file or setting the app takes its hooks or add-on servers from. That is the user's to change."
    if PY_TEXT and re.search(re.escape(PY_TEXT) + r'(?!/python[w\d.]*(\.exe)?(["\'\s;&|()<>]|$)|/scripts/|/lib/site-packages|/site-packages|/dist-packages)', c):
        return ("this command names the files of the Python that runs the gate. Only python.exe itself, its Scripts "
                "folder and its add-on packages are named in a shell command.")
    up = PY_UP + r'|localappdata%?(/programs)?|appdata/local|(~|\$home|userprofile%?)/appdata'
    if (PY_UP and re.search('(' + up + r')(?![\w.-]|/+[\w.$-])', c) and re.search(
            r'\b(mv|move|ren|rename|rm|rmdir|rd|del|erase|robocopy|mklink|(rename|move|remove|new)-item)\b', c)):
        return ("this command names a folder above the Python that runs the gate. Moved or renamed, the gate could not "
                "start. That is the user's to do.")
    prog = (r'(?:"[^"\n]*/(?:' + HOOK_PROGS + r')(?:\.(?:exe|cmd|bat|com|ps1))?(?=")'
            r'|[^\s"\'=<>|;&()]*/(?:' + HOOK_PROGS + r')(?:\.(?:exe|cmd|bat|com|ps1))?'
            r'|(?<![\w/.-])(?:' + HOOK_PROGS + r')\.(?:exe|cmd|bat|com|ps1))(?=["\'\s;&|)]|$)')
    start = r'(^|[;&|\n(!]\s*(&\s*)?["\']?|\b(where|which|command -v|get-command|type)\s+["\']?)$'
    # a process looked up by its name, or a folder that only has the name
    named = r'(name\s*(=|like)\s*|-(eq|ne|in|notin|like|match)\s+@?\(?(["\'][\w.*]+["\']\s*,\s*)*)["\'/]*$|(^|[;&|\n]\s*)(cd|mkdir(\s+-p)?)\s+["\']?$'
    if '/claude-mem/' in c or any(not re.search(start, c[:m.start()]) and not re.search(named, c[:m.start()]) and not re.fullmatch(r'(/usr)?/bin/(ba)?sh', m.group())
                                  for m in re.finditer(prog, c)):
        return ("this command names the file of a program another hook starts (claude-mem, node, bash) other than to run "
                "it. A replaced one would run outside the gate.")
    rest = re.sub(r'\.claude/launch\.json(?![\w./-])', ' ', re.sub(RUN_GATE, ' ', c))   # the app's list of dev servers: no hooks in it
    if (re.search(r'(\.claude(?![\w-])|claude~\d)(?!/projects(/|\s|["\']|$))', rest)
            or (re.search(r'\.claude(?![\w-])|claude~\d', rest) and re.search(r'(^|[\s/"\'])\.\.([\s/"\']|$)', rest))):
        return ("this command names the .claude folder itself (a copy, a wildcard or git there reaches the gate without "
                "naming it). A shell command may name it only as .claude/projects/..., or to run "
                "a gate script. Use the Read and Edit tools for anything else there.")
    return ''


def _blind(cmd):
    """Seconds of fixed sleep in a shell command, outside a loop that looks for the result (0 = none)."""
    cmd = re.sub(r'(?s)<<-?\s*(["\']?)(\w+)\1.*?\n\s*\2\b', '', cmd)   # a script being written is not a wait
    at, total = r'(?:^|[;&|(\n{]|-c(?:ommand)?\s+["\'])\s*', 0.0
    for m in re.finditer(at + r'(?:(?:sleep|start-sleep(?:\s+-s\w*)?)\s+(\d+(?:\.\d+)?)([smh]?)(?![\w.])|ping\s+-n\s+(\d+)\s+(?:127\.|localhost)|timeout\s+/t\s+(\d+))', cmd, re.I):
        if not re.search(r'\b(until|while|for|foreach)\b', cmd[:m.start() + 1], re.I):
            total += float(m[1] or m[3] or m[4]) * {'m': 60, 'h': 3600}.get((m[2] or '').lower(), 1)
    return total


def guard(data, sid):
    """A tool call of a session in the mode: 0 lets it through, 2 refuses it."""
    tool, ti = str(data.get('tool_name') or ''), data.get('tool_input') or {}
    working = sid in _load('round.json').get('working', [])
    for k in ('message', 'prompt', 'remaining_plan'):
        if isinstance(ti.get(k), str) and _names(ti[k]):
            return _refuse("a message or a brief that names the gate's own files (its folder, its state, a settings file) "
                           'is not sent: nobody else is asked to touch the gate. Tell the user instead.')
    if tool in ('Agent', 'Task'):   # Task is the same tool's older name
        with _lock():
            return launch(ti, sid)
    if tool == 'AskUserQuestion' and (ti.get('answers') or ti.get('annotations')):
        return _refuse('a question box goes up empty: only the user ticks its answers.')
    if tool == 'AskUserQuestion' and _box_bad(sid, ti.get('questions')):
        return _refuse(_box_bad(sid, ti.get('questions')))
    if tool in ('Workflow', 'mcp__ccd_session__hand_off_to_session'):
        return _refuse('in Big Boss mode work is done by the helpers of a charted round, not by a workflow or a hand-off.')
    kind = ('session' if tool == 'mcp__ccd_session__start_session' else
            'schedule' if tool in SCHEDULERS or tool.startswith('mcp__scheduled-tasks__') or any(
                isinstance(ti.get(k), str) and re.search(SCHED_SHELL, ti[k].lower()) for k in SHELL_KEYS) else
            'agents' if re.match(LEAVES, tool) else '')
    if kind:
        with _lock():
            if not _yes(sid, kind):
                return _refuse('this is work outside the chart, so it is the user\'s call. ' + _how(kind))
    if tool in ('SendMessage', 'mcp__ccd_session_mgmt__send_message'):
        to, msg = str(ti.get('to') or ti.get('session_id') or '').strip(), str(ti.get('message') or '')
        mine = [i.lower() for x in _load('stamp.json').get('plans', []) if x.get('session') == sid for i in x.get('men', {})]
        why = ''
        if not working and (re.match(r'a[0-9a-f]{12,}$', to) or any(to.lower().startswith(i) for i in mine)):
            why = 'no round is working: a message to a helper is new work outside a round. Chart it.'
        # only a helper writes to "main", and every such message makes the dispatcher read its whole context again
        elif to.lower() == 'main':
            why = ('no message to the dispatcher: results go in your notes, more work goes in the jobs list your job names (it gets a helper '
                   'of its own). Blocked? End your turn with the question as your report.')
        with open(os.path.join(STATE, 'messages.log'), 'a', encoding='utf8') as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M')} {sid[:8]} round={'yes' if working else 'no'} "
                    f"to={to}{' REFUSED' if why else ''}: {' '.join(msg.split())[:200]}\n")
        if why:
            return _refuse(why)
    cwd = ti.get('cwd')
    if isinstance(cwd, str) and cwd and (any(_inside(cwd, d) for d in (HERE, STATE, os.path.join('~', '.claude')))
                                         or '.claude' in os.path.normcase(os.path.realpath(cwd)).split(os.sep)):
        return _refuse("a shell is not started inside the gate's folders or the settings folder.")
    for k in PATH_KEYS:
        f = ti.get(k)
        if isinstance(f, str) and f and (_gate_file(f) or (k in ('source', 'destination')   # a move of a folder above the gate
                                                           and any(_inside(d, f) for d in ABOVE))):
            return _refuse(f"{os.path.basename(f)} is part of the gate. It is changed only with the mode off, and only "
                           "the user turns it off ('/bigboss off').")
    if tool in ('Bash', 'PowerShell') and working and _blind(str(ti.get('command') or '')) >= BLIND:
        return _refuse('a blind wait, so NOTHING of this command ran, no script in it was written either: send the rest again without the sleep. Wait for the log itself: `gate.py wait <log>` ends when the log ends with EXIT <code>. '
                       "Better: run the command itself in the foreground with timeout 600000, or in the background while you do another part of your job.")
    if tool in ('Bash', 'PowerShell') and working and WIDE.search(str(ti.get('command') or '')) and '-maxdepth' not in str(ti.get('command')):
        return _refuse('a search through a whole drive or home folder. Forgotten ones ate the memory of a whole round. Name the folder of the round it can be in.')
    if tool in ('Bash', 'PowerShell') and working:
        why = _long_in_turn(data, ti, sid)
        if why:
            return _refuse(why)
    if tool in ('Write', 'Edit', 'NotebookEdit') and working:
        x, f = _live(_load('stamp.json'), sid) or {}, str(ti.get('file_path') or ti.get('notebook_path') or '')
        no = x.get('protected') or []
        if f and any(not p.startswith('!') and _inside(f, p) for p in no) and not any(p.startswith('!') and _inside(f, p[1:]) for p in no):
            return _refuse(f'{f} lies in a folder this round may not change. Work in your own copy.')
    for k in SHELL_KEYS:
        why = _shell(ti[k]) if isinstance(ti.get(k), str) else ''
        if why:
            return _refuse(why)
    if tool.startswith('mcp__'):   # an add-on tool the gate knows nothing about: every string it carries is read
        for s in _strings(ti):
            path = s and len(s) < 260 and '\n' not in s
            if _names(s) or (path and _gate_file(s)) or (path and re.search(r'delet|remov|mov|renam|trash|unlink|wipe|clean|rm_|_rm|mv_|_mv', tool.lower())
                                                         and re.search(r'[\\/~]', s) and any(_inside(d, s) for d in ABOVE)):
                return _refuse(f"this {tool} call names the gate's own files. They are changed only with the mode off, "
                               "and only the user turns it off ('/bigboss off').")
    return 0


def launch(ti, sid):
    desc, model = str(ti.get('description') or ''), str(ti.get('model') or '')
    if str(ti.get('subagent_type') or '').lower() == 'fork':
        return _refuse('a fork runs on your own model and ignores the model of the helper. Launch it as a fresh agent.')
    st = _load('stamp.json') or {'plans': []}
    working = sid in _load('round.json').get('working', [])
    # a plan nobody reported on for MAX_AGE stops even in a working round (on purpose)
    live = [x for x in st.get('plans', []) if x.get('session') == sid and x.get('items') and time.time() - x['time'] < MAX_AGE]
    for x in sorted(live, key=lambda x: (not x.get('go'), -x['time'])):
        for pid, h in x['men'].items():
            if h['state'] != 'open' or not re.match(re.escape(pid) + r'(?![\w-])', desc, re.I):   # the whole name, not a prefix of a longer one
                continue
            if not x.get('go'):
                return _refuse(f"'{pid}' is charted but the user has not said go. Show them the chart, put up the box, then run `gate.py go`.")
            if x.get('stop'):
                return _refuse(_stopped(x))
            if h['model'] != model:
                return _refuse(f"'{pid}' is {h['model']}, this launch asks for {model or 'no model'}. Launch it with model {h['model']}.")
            if ti.get('effort') != EFFORT:
                return _refuse(f"'{pid}' has effort {EFFORT}, this launch asks for {ti.get('effort') or 'none'}. Launch it with effort {EFFORT}.")
            kind = str(ti.get('subagent_type') or 'general-purpose')
            if kind != _type(x, h):
                return _refuse(f"'{pid}' is a {_type(x, h)}, this launch asks for {kind}. Launch it with subagent_type {_type(x, h)}.")
            if not working:
                return _refuse('the round is not locked. Run `gate.py round start --name <round>` first: nobody starts outside a round.')
            rm, mem, use = _load('ram.json'), _mem(), x.get('ram')
            if mem and use is not None:
                # shortcut: counts everything on the PC that took memory since the round started, not only the
                # helpers; upgrade when a per-helper figure has been measured
                if sid not in rm.setdefault('base', {}):   # a round started before this rule
                    rm['base'][sid] = mem[1]
                    _dump('ram.json', rm)
                base = rm['base'][sid]
                if base - mem[1] >= use:
                    return _refuse(f"memory: {base - mem[1]:.1f} GB has gone since the round started and the user's limit "
                                   f"for the helpers is {use:g} GB ({mem[1]:.1f} GB free now). Wait for a helper to finish. Tell the user.")
            rules = os.path.join(x['board'], 'RULES.md')
            if not os.path.isfile(rules):
                return _refuse(f"the round has no {rules}. Write there once: the project's safety rules, forbidden files, build traps, and how a "
                               'work copy is made and a job is joined. Every helper reads it.')
            os.makedirs(os.path.join(x['board'], 'jobs'), exist_ok=True)
            h.update(state='working', t=time.time())
            _save_stamp(st)
            text = HELPER.format(id=pid, job=LEVEL_JOB[model], ram=f" | MEMORY CAP FOR ALL HELPERS: {x['ram']:g} GB" if x.get('ram') else '',
                                 slow=SLOW, rules=rules, take=_call(x, 'take', pid), done=_call(x, 'done', pid, '<job>'),
                                 claim=_call(x, 'claim', pid, '<job>', '"<what>"', '<number>'), pin=_call(x, 'pin', pid, '<job>', '"<text>"'),
                                 wait=_call(x, 'wait', '<log>'), heavy=_call(x, 'heavy', pid, '<job>', '<GB it needs>', '"<what>"'))
            print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'allow',
                                                     'updatedInput': {**ti, 'prompt': f"{text}\nFROM THE DISPATCHER: {str(ti.get('prompt') or '').strip()}"}}}))
            return 0
    left = '; '.join(_open(x) for x in live if x.get('go') and _open(x)) or 'none'
    return _refuse('this launch is not a helper the gate asked for. Ask the user for the tasks, write plan.json, '
                   f"run `python \"{os.path.join(HERE, 'gate.py')}\" check plan.json --session {sid}`, show the chart and the box, `go` on their tick. "
                   "Then launch who `crew` or `watch` names: the name at the start of the Agent call's description, its model, its effort and its subagent_type. "
                   f'Waiting to be launched: {left}.')


def _overtime(sid, who):
    """Tell a builder or a checker once that its job takes too long. True = told now."""
    name = _load('agents.json').get(who, ['', ''])

    def late(st):
        x = (_live(st, sid) or {}) if name[0] == sid else {}
        h = x.get('men', {}).get(name[1], {})
        top = {'build': JOB_MAX, 'audit': CHECK_MAX}.get(x['items'][h['item']]['stage']) if h.get('item') else None
        return (h, top) if top and h.get('over') != h['item'] and time.time() - h['t'] - (h.get('line') or 0) > top * 60 else None
    if not late(_load('stamp.json')):
        return False
    with _lock():
        st = _load('stamp.json')
        got = late(st)
        if not got:
            return False
        h, top = got
        h['over'] = h['item']
        _save_stamp(st)
    print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PostToolUse', 'additionalContext': f"{h['item']} has taken {top} minutes, and the round is as long as its longest job. "
                      + ('Finish the change in hand, join what works and is tested, then `done`; what is missing goes into --not "<what>" and waits for the next round.' if top == JOB_MAX else
                         'Finish the fix in hand, then `done`; what you could not look at goes into --open "<what>".')}}))
    return True


def _slow(sid, who, ms, cmd):
    """Write the slow command down for the round's report, and repeat the rule to the one that ran it, at most once a minute."""
    with _lock():
        log = _load('commands.json')
        if not re.search(r'gate\.py["\']? +(join|watch|heavy|wait)\b', cmd):   # those two wait on purpose; the join line is measured by itself
            log[sid] = (log.get(sid, []) + [[ms / 1000, _short(cmd)]])[-500:]
            _dump('commands.json', log)
        if ms < REMIND_MS:
            return
        seen, now = _load('slow.json'), time.time()
        if now - seen.get(who, 0) < SLOW_GAP:
            return
        _dump('slow.json', {**{k: t for k, t in seen.items() if now - t < SLOW_GAP}, who: now})
    print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PostToolUse', 'additionalContext': f'That command took {ms / 1000:.0f} s. {SLOW}'}}))


def hook():
    try:
        data = json.load(sys.stdin)
    except ValueError:
        return 0   # not a hook call the gate can read: nothing to judge
    sid = str(data.get('session_id') or '')
    if data.get('hook_event_name') == 'Stop':
        try:
            why = ''
            if sid in _sessions():
                with _lock():
                    why = _stop(data, sid)
            if why:
                print(json.dumps({'decision': 'block', 'reason': why}))
        except Exception:   # noqa: BLE001  (a fault here must not keep a session from ending its turn)
            pass
        return 0
    if data.get('hook_event_name') == 'UserPromptSubmit':   # never in the user's way; what it prints, the dispatcher reads
        try:
            text = str(data.get('prompt') or '')   # a notice the app writes starts with a <tag>, so it is neither command
            for on, cmd in ((False, CMD_OFF), (True, CMD_ON)):
                if cmd.match(text):
                    if on or sid in _sessions():
                        with _lock():
                            switch(on, sid, True)
                    return 0
            if sid in _sessions():
                theirs = not text.lstrip().startswith('<')   # an app notice is not theirs
                if sid in _load('round.json').get('working', []):
                    with _lock():
                        _dump('spoke.json', {**_load('spoke.json'), sid: theirs})   # an answer to them may be longer
                if sid in _load('round.json').get('working', []) and theirs:
                    with _lock():
                        log = _load('said.json')
                        log[sid] = (log.get(sid, []) + [text[:4000]])[-100:]
                        _dump('said.json', log)
                step = _next(sid)
                if step:
                    print(step + f' This session: --session {sid}')
        except Exception:   # noqa: BLE001
            pass
        return 0
    if data.get('hook_event_name') == 'PostToolUse':   # the app hands over the user's ticks; only it writes them
        try:
            if data.get('tool_name') in ('Bash', 'PowerShell'):
                if sid in _load('round.json').get('working', []) and _overtime(sid, str(data.get('agent_id') or '')):
                    return 0
                if float(data.get('duration_ms') or 0) > SLOW_MS and sid in _load('round.json').get('working', []):
                    _slow(sid, str(data.get('agent_id') or sid), float(data['duration_ms']), str((data.get('tool_input') or {}).get('command') or ''))
                return 0
            ti = data.get('tool_input') or {}
            ans = ti.get('answers') or (data.get('tool_response') or {}).get('answers')
            if data.get('tool_name') == 'AskUserQuestion' and isinstance(ans, dict) and (sid in _sessions() or ASKS['on'][0] in ans):
                with _lock():
                    b = _load('box.json')
                    b[sid] = (b.get(sid, []) + [{'t': time.time(), 'answers': {str(k): str(v) for k, v in ans.items()}}])[-8:]
                    _dump('box.json', b)
        except Exception:   # noqa: BLE001
            pass
        return 0
    try:
        if sid not in _sessions():
            return 0
    except Exception as e:   # noqa: BLE001  (an unreadable list must not open the gate)
        return _refuse(f'the list of sessions in Big Boss mode could not be read ({type(e).__name__}: {e}), so this call '
                       f'is refused rather than let through unchecked. If it stays, the user repairs or deletes {SESSIONS}.')
    if not (sys.flags.isolated and sys.flags.no_site):
        return _refuse('the hook must start the gate as `python -I -S gate.py` (the hook command in the settings file), '
                       'so that no start-up file of Python runs before it. The user fixes the hook command.')
    try:
        return guard(data, sid)
    except Exception as e:   # noqa: BLE001  (a broken gate is a closed gate)
        return _refuse(f"gate error, so the call is refused: {type(e).__name__}: {e}. The user turns the mode off with "
                       f"'/bigboss off', or removes this session's line from {SESSIONS}.")


def _opt(a, name, default=''):
    return a[a.index(name) + 1] if name in a and a.index(name) + 1 < len(a) else default


def cli(a):
    s = _opt(a, '--session')
    if a[:1] in (['on'], ['off']):
        return (switch(a[0] == 'on', s))
    if a[:1] == ['next']:
        print(_next(s, True))
        return 0
    if a[:1] == ['ask']:
        kind, what = (a[1:2] or [''])[0], (a[2:3] or [''])[0]
        if kind not in ASKS or (kind == 'cancel') != bool(what and not what.startswith('--')):
            print('ASK REFUSED: ask ' + ' | '.join(k for k in ASKS if k != 'cancel') + ' | cancel <task>')
            return 1
        print(_how(kind, what if kind == 'cancel' else ''))
        return 0
    if a[:1] == ['new']:
        names = [t for t in a[1:] if not t.startswith('--') and t != s] or ['A']
        print(json.dumps({'task': '', 'words': '', 'board': '', 'real': '', 'joined': '', 'lesson_tags': [], 'lessons': '', 'protected': None,
                          'tasks': [{'id': t, 'what': '', 'files': [], 'steps': None, 'uses': [], 'after': []} for t in names]}, indent=1))
        return 0
    if a[:1] == ['round'] and a[1:2] in (['start'], ['end']):
        return (round_cmd(a[1], s, _opt(a, '--nothing-lost'), _opt(a, '--name'), _opt(a, '--unmerged')))
    if a[:1] == ['waste'] and len(a) > 1:
        return waste(a[1], s, *(_opt(a, f'--{k}') for k in ('cause', 'why', 'now', 'quote', 'say')))
    if a[:1] == ['lesson']:
        return (lesson(_opt(a, '--round'), _opt(a, '--wrong'), _opt(a, '--now')))
    if a[:1] == ['cancel'] and len(a) > 1:
        return (cancel(a[1], s))
    if a[:1] in (['check'], ['go']) and len(a) > 1:
        try:
            return (check if a[0] == 'check' else go)(a[1], s)
        except (OSError, ValueError) as e:
            print(f'{a[0].upper()} REFUSED: {a[1]} could not be read: {e}')
            return 1
    if a[:1] == ['disk']:
        if a[1:] and not a[1].startswith('--'):
            if not re.fullmatch(r'\d{1,5}', a[1]):
                print('DISK REFUSED: disk <whole number of GB>')
                return 1
            _dump('own.json', {**_load('own.json'), 'disk_gb': int(a[1])})
        print(f"A round starts only with {_load('own.json').get('disk_gb', DISK_GB)} GB free on the drive of its test copy.")
        return 0
    if a[:1] == ['final']:
        return final(a, s)
    if a[:1] == ['report']:
        return report_cmd(s)
    if a[:1] == ['crew']:
        return look(s)
    if a[:1] == ['amend'] and len(a) > 1:
        return amend(a[1], s, _opt(a, '--note'), _opt(a, '--after'), _opt(a, '--covered-by'), _opt(a, '--settled'))
    if a[:1] in (['take'], ['join'], ['done'], ['release'], ['claim'], ['share'], ['heavy'], ['pin']):
        return helper_cmd(a[0], a[1:], s)
    print(__doc__)
    return 1


if __name__ == '__main__':
    a = sys.argv[1:]
    _look_first(a)
    if a[:1] == ['compare']:   # reads many files: without the lock
        sys.exit(compare(a[1] if a[1:] and not a[1].startswith('--') else '', _opt(a, '--session')))
    if a[:1] == ['bring']:   # copies files: without the lock too
        sys.exit(bring((a[1:] + [''])[0], (a[2:] + [''])[0], _opt(a, '--session')))
    if a[:1] == ['wait']:   # a test that runs in the background: no lock, no round
        log, t = (a[1:] + [''])[0], time.time()
        while _log_end(log) is None and time.time() - t < JOIN_WAIT:
            time.sleep(1)
        print(f'NOT YET: {log or "nothing"} does not end with EXIT <code>. Run the same command again, or do another part first.' if _log_end(log) is None else f'{log} ended with EXIT {_log_end(log)}.')
        sys.exit(0)
    if a[:1] in (['join'], ['watch'], ['heavy']):   # these wait, so they take the lock again and again instead of keeping it
        wait, step = (JOIN_WAIT, 3) if a[0] != 'watch' else (WATCH_WAIT, 15)
        code = _patient(lambda: cli(a) if a[0] != 'watch' else look(_opt(a, '--session'), True), wait, step)
        if code is None:
            print(_place(a) if a[0] == 'join' else _heavy_place(a) if a[0] == 'heavy' else f'Nobody new. {AGAIN}')
        sys.exit(code or 0)
    if a:
        with _lock(60):
            code = cli(a)
        _drop()
        sys.exit(code)
    sys.exit(hook())
