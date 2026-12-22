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
    round start --name <r> / round end   lock the round (no new task until `round end`) / open it again
    crew                        who to launch or wake now, by the count of jobs that wait
    watch                       the same, but it waits until there is somebody new (run it in the background)
    release <helper>            that helper is gone: its job goes back on the list
    cancel <task>               after a Yes in the `ask cancel <task>` box (the plan's own name cancels everything)
    waste <W1> --cause <prompt|plan|helper|machine|plugin> --why ".." --now ".." [--quote "<the user's words>" --say "<better words>"]
                                explain one time waster that `round end` measured; it is refused until each is explained
    lesson --round <name> --wrong "<what went wrong>" --now "<what is done differently from now on>"

and every helper runs, with its own name (its brief holds the full commands):

    take <helper>               its next job, or REST
    join <helper> <job>         an auditor's turn to put a proven job into the test copy: one at a time, it waits its turn
    done <helper> <job> [--not "<what is missing>"]   hand the job on; the answer is its next job, or REST

A plan: {"task": "<the round's name>", "words": "<the user's own words>", "board": "<folder of the round's notes, with RULES.md>",
"joined": "<folder of the test copy>", "lesson_tags": [optional words: check prints only the lessons whose round name starts with
one or whose text holds one], "lessons": "<how each earlier lesson that touches this round was applied>",
"effort": optional {"haiku"|"sonnet"|"opus": low|medium|high|xhigh|max},
"tasks": [{"id", "what": "<what gets built>", "words": optional, "files": optional, "after": optional [ids]}]}.
No teams, no head-counts and no minutes: nobody knows them before a scout has looked.

How a round runs. Every job goes Haiku -> Sonnet -> Opus:
  - a Haiku scouts a task and cuts it into jobs (board/jobs/<task>.jobs.json); a task that is already done goes straight to an Opus;
  - a Sonnet builds one job in a work copy of its own; more work it finds goes on the list the same way;
  - an Opus audits it, fixes it, and joins it into the test copy at once; when all are joined, one Opus checks the whole;
  - whoever finishes takes the next job: the one the most work waits for first. Nobody waits for a team;
  - helpers are added by COUNT: one per SHARE jobs that are ready or in hand, up to the number the user ticked. A helper with
    nothing to do ends its turn and is woken, with what it already knows, before a new one is launched;
  - minutes are measured, never guessed: `done` records them, and the time left is worked out from those.

Lessons are carried forward by the gate, not by memory: `check` prints them and refuses a plan whose "lessons" field does not say
how they were applied; `round end` is refused until this round's lessons are written (or --nothing-lost "<why>") and while a job
is unfinished; `go` is refused until the user has answered the after-chart box put up AFTER the chart was made.

hook: a session listed in sessions.txt may launch only a helper that `crew` named (the name at the start of the Agent call's
description, with its model and effort), once, in a locked round the user said go to. The gate writes the whole brief. Other
sessions are not touched. Exit 2 + a sentence on stderr blocks the call. The same hook also refuses, in such a session:
workflows, hand-offs and (without a tick in its box) new sessions; a command-line Claude; a message to a helper when no round
is working; a blind sleep in a round; and changes to the gate's own files. A fixed box goes up word for word. After a shell
command over 15 s in a round the helper gets the slow-command rule again (PostToolUse, once a minute at most).
A broken gate is a closed gate: an error refuses.
"""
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
STAMP = os.path.join(STATE, 'stamp.json')
SESSIONS = os.path.join(STATE, 'sessions.txt')
LESSONS = os.path.join(STATE, 'lessons.md')
MAX_AGE = 6 * 3600   # a confirmed plan may be worked through for this long
# k tokens one helper costs, by model (round 6 wave 5 ledger in rounds.md: 2204k/17 haiku, 2638k/14 sonnet, 2482k/10 opus)
TOKENS_K = {'haiku': 130, 'sonnet': 190, 'opus': 250}
# the after-chart box: its three questions are found by these words; the answers come only from the app
BOX_Q = {'start': r'\bstart\b', 'memory': r'\bmemory\b', 'helpers': r'\bhelpers?\b'}
EFFORTS = ('low', 'medium', 'high', 'xhigh', 'max')
# a starting guess (the owner's, 2026-12-21), to be judged from the ledger rows `round end` prints
EFFORT = {'haiku': 'low', 'sonnet': 'medium', 'opus': 'high'}
WASTE_MIN, WASTE_TOP = 1, 6   # a time waster is this many minutes or more; the biggest ones have to be explained
CAUSES = ('prompt', 'plan', 'helper', 'machine', 'plugin')   # who can change it: the user's wording, the dispatcher's plan, a helper, the PC and its builds, this gate
SLOW_MS, SLOW_GAP = 15000, 60   # a command this long earns the reminder; seconds between two of them for one helper
SLOW = ("Make slow commands finish sooner. Still run every test and check. Split slow commands into parts that don't depend on "
        "each other and run them at the same time, within the round's memory and core limits. A check script you write should "
        'finish in about a minute unless a reliable answer needs longer.')
PATH_KEYS = ('file_path', 'notebook_path', 'path', 'source', 'destination', 'out_dir')   # where a tool names the file it writes
SHELL_KEYS = ('command', 'input', 'code')                                         # where a tool carries a shell command
# the one way a shell command may name the gate's folder: python <the full path of one of its scripts> ...
# gate.py needs a command word after it: without one it reads a hook call from its input, and a piped line would be
# taken for the user's own message. Only the flags -X utf8 and -B: -i would run piped code inside the gate.
RUN_GATE = (r'python[\d.]*(\.exe)?["\']?[ \t]+(-x[ \t]+utf8[ \t]+|-b[ \t]+)*["\']?[^\s"\'<>|;&]*skills/bigboss/'
            r'(gate\.py["\']?[ \t]+(on|off|next|ask|new|check|go|round|crew|watch|release|take|join|done|cancel|lesson|waste)\b|test_gate\.py)')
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
        'cancel': ('Cancel {} in this round?', 'It is taken off the list; the rest goes on.')}
# one helper for every so many jobs of its level that are ready or in hand. Haiku 4: a scout's look is short, and more scouts
# saved 2 minutes of 65 for 1.3M tokens in a simulation with random job lengths (2026-12-21)
SHARE = {'haiku': 4, 'sonnet': 1, 'opus': 1}
AT_ONCE = 18       # helpers at work at the same time; the app allows about 20 (an older note, not measured again)
LONG, SILENT = 45 * 60, 5 * 60   # seconds on one job, or without taking one, before the dispatcher is told to look
JOIN_WAIT, WATCH_WAIT = 100, 3600   # seconds one `join` / `watch` call waits before it says so
DOES = {'scout': 'haiku', 'build': 'sonnet', 'audit': 'opus'}   # who does a job in which stage
OVER = ('done', 'cancelled', 'split')     # stages with nothing left to do (split: its jobs took over)
ON = ('open', 'working', 'woken')         # states of a helper that takes a place; the others: resting, gone
NAMES = {'haiku': 'Haiku', 'sonnet': 'Sonnet', 'opus': 'Opus'}
WHOLE = 'WHOLE'    # the last job: the test copy as one thing
BLIND = 30         # seconds of fixed sleep in one command that count as a blind wait
YES_AGE = 3600   # a Yes is good for this long
SHAPE = '[{"id": "<short name>", "what": "<one sentence>", "files": ["<file>"], "after": ["<job it needs first>"], "steps": <number of separate changes>}]'
LEVEL_JOB = {
    'haiku': 'You SCOUT. Read only, change nothing in the project. Find out what exactly has to be done: file and line, what is there now, what is '
             'already done. Then cut it into jobs that can be built at the same time, each by one builder: separate files or separate parts, "after" '
             'only where a job truly cannot start without another. The number of builders follows from your list, so cut wherever it can be cut. '
             f'The list: {SHAPE}. All of it already done: [].',
    'sonnet': 'You BUILD. The scout\'s notes are a claim: check them first. Do the job in your own work copy, with its check. More work found than '
              f'the job says: do not do it, list it as new jobs, and it gets a builder of its own. The list: {SHAPE}.',
    'opus': 'You AUDIT. The builder\'s "done" is a claim: prove it with a probe of your own, and fix what is wrong yourself. Then join it. Others '
            'joined before you: merge the changes, never copy a whole file over theirs.'}
HELPER = """You are {id} in a Big Boss round. {job}
START: run this, it prints your job:
{take}
Every `done` prints your next job: do it, and the next, until it says REST. Never wait for anybody.
FIRST READ: {rules}{ram}
RULES
1. THE USER'S WORDS are the whole spec. Nothing beyond them. Two readings: take the plain one and write the other in your notes.
2. No subagents and no messages. Blocked: end your turn with the question as your report; the answer reaches you.
3. Keep line endings. Never remove a failing test to pass. Label guesses.
4. Grep first, read only the line ranges you need, trim command output.
5. {slow}
6. A long command runs in the background while you do another part of the job. A fixed sleep of 30 s or more is refused.
NOTES (the file your job names, under 300 words, these lines in this order)
RESULT: <done, not done, why>
EVIDENCE: <the command or probe and what it printed>
WORK COPY: <its folder> FILES: <changed files>
NOT VERIFIED: <list, or none>
THEN hand it on:
{done}
(something of it cannot be done: add --not "<what is missing>")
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
    try:
        return json.load(open(os.path.join(STATE, name), encoding='utf8'))
    except (OSError, ValueError):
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

    def __enter__(self):
        self.f, t = open(os.path.join(STATE, 'lock'), 'a+'), time.time()
        while True:
            try:
                self.f.seek(0)
                return _flock(self.f, True)
            except OSError:
                if time.time() - t > 8:
                    self.f.close()
                    raise TimeoutError('the gate state stayed locked for 8 s')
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


def _next(sid):
    """The one step that comes now, read from the round's state and never from the user's words."""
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
    return ('BIG BOSS: no round is working. STEP 1, the tasks: their message holds the tasks or you ask for them. Then STEP 2 '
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
            {'label': 'Unlimited', 'description': f'As many as there is work for, up to {AT_ONCE}.'},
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
    print(f"big boss mode {'ON' if on else 'OFF'} for session {session}" + ('\n' + _mem_line() + '\n' + _next(session) if on else ''))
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


def round_cmd(what, session, nothing_lost='', name=''):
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
        if not any(x.get('session') == session and x.get('go') and x.get('items') and time.time() - x.get('time', 0) < MAX_AGE
                   for x in _load('stamp.json').get('plans', [])):
            print('ROUND START REFUSED: this session has no live plan the user said go to (check, show the chart, go; '
                  f'a go older than {MAX_AGE // 3600} h has run out).')
            return 1
        les0[session] = len(_lessons())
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
        report = _report(x, names.get(session, ''), t0, _lessons()[les0.get(session, 0):], tag)
        started.pop(session, None)
        names.pop(session, None)
        les0.pop(session, None)
    _dump('round.json', {'working': w, 'started': started, 'names': names, 'lessons0': les0})
    if what == 'start':
        print('round WORKING: no new task until `round end`')
        return look(session)
    print('round ENDED: new tasks may be planned\n' + report)
    return 0


def _report(x, name, t0, fresh, tag):
    """The round's report, the same shape every time: the measured parts filled in, the rest as <...>."""
    real = f'{(time.time() - t0) / 60:.0f} min' if t0 else 'not measured'
    wrong = [re.sub(r'^- \[.*?\] WRONG: (.*?) \| NOW: (.*)$', r'- \1 -> \2', l) for l in fresh if l.startswith(tag)] or ['- nothing']
    waste = x.get('waste', [])
    wrong = [l for l in wrong if not any(l.startswith(f"- {w['what']}: ") for w in waste)] or ['- nothing else']
    items, rows, by = x['items'], '', {}
    for i in dict.fromkeys(it['from'] for it in items.values()):
        fam = [items[k] for k in _family(items, i)]
        lost = '; '.join(it['open'] for it in fam if it.get('open'))
        result = 'cancelled by you' if all(it['stage'] == 'cancelled' for it in fam) else f'not done: {lost}' if lost else 'joined and audited'
        rows += f"| {i} | {result} | {sum(it['stage'] != 'split' for it in fam)} | <proof> |\n"
    for i, it in items.items():
        for l in it['log']:
            by.setdefault(l['by'], []).append((i, l['min']))
    return ('SHOW THIS, word for word, every <...> filled in:\n'
            f'## Round {name}: report\n| Task | Result | Jobs | Proof |\n|---|---|---|---|\n{rows}'
            f"\n**Time:** {real}. **Helpers:** {len(by)}.\n{_clock(x, t0, waste)}"
            '**Not proven:** <list, or none>\n**What went wrong, and what changes:**\n' + '\n'.join(wrong)
            + '\n**Waiting for the next round:** <list, or none>'
            + '\nAPPEND THIS to rounds.md, every <n> filled in (not shown to the user):\n'
            '| round | helper | effort | jobs | min at work | tokens k |\n|---|---|---|---|---|---|\n'
            + '\n'.join(f"| {name} | {p} | {x['men'][p]['effort']} | {', '.join(i for i, _ in js)} | {sum(m for _, m in js):.0f} | <n> |"
                        for p, js in by.items()))


def _min(m):
    return f'{m:.0f}' if m >= 10 else f'{m:.1f}'


def _short(cmd):
    """A command without its leading `cd ... &&`, cut to one readable line."""
    return ' '.join(re.sub(r'^\s*cd\s+("[^"]*"|\S+)\s*(&&|;)\s*', '', cmd).split())[:80].replace('|', '/')


def _spent(x, t0, now):
    """The minutes from the start of the round to now, and what each of them waited for: walked back from the job that ended last,
    each time to the job that had to end before it. The parts add up to the whole. Returns ({part: minutes}, the jobs on that chain)."""
    logs = [{**l, 'id': i} for i, it in x['items'].items() for l in it['log']]
    parts, chain, end = {}, [], now

    def add(k, sec):
        parts[k] = parts.get(k, 0) + max(0, sec) / 60
    e, part = max(logs, key=lambda l: l['t1'], default=None), 'final audit and report, by the main session'
    while e:
        chain.append(e)
        add(part, end - e['t1'])
        add('waiting for a turn at the test copy', e['line'])
        add('the last check of the whole' if e['id'] == WHOLE else {'scout': 'scouting', 'build': 'building', 'audit': 'auditing and joining'}[e['stage']],
            e['t1'] - e['t0'] - e['line'])
        end, mid = e['t0'], (e['ready'] + e['t0']) / 2
        full = sum(l['t0'] <= mid < l['t1'] for l in logs) >= x.get('cap', AT_ONCE)
        part = f"waiting: all {x.get('cap')} places were taken" if full else 'waiting: a helper was not launched or woken yet'
        e = max((l for l in logs if l['t1'] <= max(e['ready'], t0) and l['t1'] < e['t1']), key=lambda l: l['t1'], default=None)
    add('before the first helper worked' if chain else part, end - t0)
    return parts, chain[::-1]


def _wasters(x, t0, session):
    """What cost time without need, measured, the biggest first: [{'id', 'what', 'min', 'of'}]."""
    parts, chain = _spent(x, t0, time.time())
    out = [(m, 'the round', k) for k, m in parts.items() if k.startswith(('waiting', 'before'))]
    logs = [{**l, 'id': i} for i, it in x['items'].items() for l in it['log'] if i != WHOLE]
    for e in chain:
        same = [l['min'] for l in logs if l['stage'] == e['stage'] and l['id'] != e['id']]
        mid = sum(same) / len(same) if same else 0
        if e['id'] != WHOLE and len(same) > 1 and e['min'] > 2 * mid:
            out.append((e['min'] - mid, 'the round', f"{e['id']} took {_min(e['min'])} min to {e['stage']}, the others {_min(mid)} on average"))
    cmds = {}
    for sec, c in _load('commands.json').get(session, []):
        cmds.setdefault(c, []).append(sec / 60)
    out += [(sum(v), 'helper time', f'the command `{c}` ran {len(v)} times over {SLOW_MS // 1000} s') for c, v in cmds.items()]
    out += [(sec / 60, 'helper time', what) for what, sec in x.get('lost', [])]
    for i, it in x['items'].items():
        m = sum(l['min'] for l in it['log'])
        out += [(m, 'helper time', f'{i} was already done before the round')] if it.get('empty') else []
        out += [(m, 'helper time', f"{i} was worked on and is not done ({it['open']})")] if it.get('open') else []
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


def _clock(x, t0, waste):
    """The report's part on time: where it went, what wasted it, and what the user can word better."""
    if not t0:
        return ''
    parts, chain = _spent(x, t0, time.time())
    whole = sum(parts.values()) or 1
    by = {m: sum(l['min'] for it in x['items'].values() for l in it['log'] if x['men'][l['by']]['model'] == m) for m in EFFORT}
    cell = lambda t: str(t).replace('|', '/')
    mine = [w for w in waste if w['cause'] == 'prompt']
    line = ' -> '.join(f"{e['id']} {e['stage']} {_min(e['min'])}" for e in chain)
    return ('\n**Where the time went** (what held up the end; adds up to the whole round):\n| What | Min | Share |\n|---|---|---|\n'
            + ''.join(f'| {k} | {_min(m)} | {m / whole:.0%} |\n' for k, m in sorted(parts.items(), key=lambda p: -p[1]) if m >= 0.05)
            + (f"\n**The longest chain:** {line}\n" if chain else '')
            + f"**All helpers together:** {', '.join(f'{NAMES[m]} {_min(v)} min' for m, v in by.items())}.\n"
            + '\n**Time wasters:**' + (''.join(f"\n{n}. {cell(w['what'])}: {_min(w['min'])} min of {w['of']}. Why: {w['why']}. Next time: {w['now']}." for n, w in enumerate(waste, 1))
                                     or f' none of {WASTE_MIN} min or more.')
            + '\n\n**Your prompts:**' + (''.join(f"\n- You wrote \"{w['quote']}\". That cost {_min(w['min'])} min. Better: \"{w['say']}\"" for w in mine)
                                        or ' nothing in your wording cost time.') + '\n\n')


def cancel(task, session):
    """`task` is a task or a job of the round, or the plan's own name (all of it)."""
    st = _load('stamp.json')
    hit = [(x, [i for i in x['items'] if task == x['task'] or i in _family(x['items'], task)])
           for x in st.get('plans', []) if x.get('session') == session and x.get('items')]
    if not any(ids for _, ids in hit):
        print(f"CANCEL REFUSED: '{task}' is no task, job or plan of this session")
        return 1
    if not _yes(session, 'cancel', task):
        print(f"CANCEL REFUSED: cancelling is the user's call. {_how('cancel', task)}")
        return 1
    gone, held = [], []
    for x, ids in hit:
        for i in ids:
            it = x['items'][i]
            if it['stage'] in DOES:
                it['stage'] = 'cancelled'
                gone.append(i)
                held += [f"{it['holder']} (done {it['holder']} {i})"] if it.get('holder') else []
        _crew(x)
    _save_stamp(st)
    print(f"'{task}' CANCELLED: {', '.join(gone) or 'nothing was left to stop'}."
          + (f" At work on it: {', '.join(held)}. SendMessage each: \"Your job is cancelled: undo nothing, run your done command.\"" if held else '')
          + ' Tell the user what is left behind in the test copy.')
    return 0


def judge(data):
    """Every reason the plan breaks the rules (an empty list = it may be charted)."""
    if not isinstance(data, dict) or not isinstance(data.get('tasks'), list) or not data['tasks']:
        return ['the plan needs "tasks", a list: `gate.py new <task> <task> ...` prints a start'
                + (' (this one is in the old form, with pieces, teams and minutes)' if isinstance(data, dict) and 'pieces' in data else '')]
    bad = [f'"{k}" is empty: {why}' for k, why in (
        ('task', "the round's name in a few words"), ('words', "the user's own words for the tasks"),
        ('board', "the folder of this round's notes; it holds RULES.md"),
        ('joined', 'the folder of the test copy that every audited job is joined into, never the real program')) if not str(data.get(k) or '').strip()]
    eff = data.get('effort') or {}
    if not isinstance(eff, dict) or any(m not in EFFORT or e not in EFFORTS for m, e in eff.items()):
        bad.append(f'"effort" is {{"haiku"|"sonnet"|"opus": {"|".join(EFFORTS)}}}, or left out ({", ".join(f"{m} {e}" for m, e in EFFORT.items())})')
    items, wrong = _jobs(data['tasks'], {}, '')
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
        lists = {k: r.get(k) or [] for k in ('files', 'after')}
        if any(not isinstance(v, list) or not all(isinstance(s, str) for s in v) for v in lists.values()):
            bad.append(f'{i}: "files" and "after" are lists of names')
            continue
        steps = r.get('steps', 1)
        if type(steps) is not int or steps < 1:
            bad.append(f'{i}: "steps" is the number of separate changes in it, 1 or more')
            continue
        out[i] = {'what': ' '.join(str(r.get('what')).split()), 'words': str(r.get('words') or (have[task]['words'] if task else '')),
                  'files': lists['files'], 'after': list(dict.fromkeys(lists['after'] + (have[task]['after'] if task else []))),
                  'steps': steps, 'from': task or i, 'stage': stage, 'log': [], 'since': time.time()}
    known = {**have, **out}
    for i, it in out.items():
        lost = [a for a in it['after'] if a not in known]
        if lost:
            bad.append(f"{i} waits for {', '.join(lost)}, which is not a job of the round")
    return out, bad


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
                color[i], it = 1, iter([j for a in items[i]['after'] for j in _family(items, a)])
            j = next(it, None)
            if j is None:
                color[i] = 2
                continue
            todo.append((i, it))
            if color.get(j) == 1:
                return [f'{i} and {j} wait on each other in a circle']
            todo.append((j, None))
    return []


def _chain(items):
    """The critical path, counted in work and not in guessed minutes: for each job, the steps of the longest chain it starts."""
    nxt, out = {i: set() for i in items}, {}
    for i, it in items.items():
        for a in it['after']:
            for j in _family(items, a):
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


def _ready(x, m):
    """The jobs one of level m can take now: the longest chain first, one that shares a file with a job in hand last."""
    items = x['items']
    if WHOLE not in items and all(it['stage'] in OVER for it in items.values()) and any(it['stage'] == 'done' for it in items.values()):
        items[WHOLE] = {'what': 'The test copy as a whole: the full build, every check, and the jobs working together.', 'words': '', 'files': [],
                        'after': [], 'steps': 1, 'from': WHOLE, 'stage': 'audit', 'log': [], 'since': time.time()}
    got = [i for i, it in items.items() if DOES.get(it['stage']) == m and not it.get('holder')
           and (it['stage'] == 'scout' or all(_over(items, a) for a in it['after']))]
    used = {f for it in items.values() if it.get('holder') for f in it['files']}
    chain = _chain(items) if len(got) > 1 else {}
    return sorted(got, key=lambda i: (bool(used & set(items[i]['files'])), -chain.get(i, 0)))


def _men(x, m, *states):
    return [i for i, h in x['men'].items() if h['model'] == m and h['state'] in states]


def _at_work(x):
    return sum(h['state'] in ON for h in x['men'].values())


def _crew(x):
    """Helpers by the count of what waits: one for every SHARE jobs of a level that are in hand or ready, auditors first,
    never more than the ticked number at once. One who rests is woken before a new one is offered."""
    x['men'] = {i: h for i, h in x['men'].items() if h['state'] != 'open' or h['told']}   # offered to nobody yet: counted afresh
    room = x['cap'] - _at_work(x)
    for m in ('opus', 'sonnet', 'haiku'):
        jobs = len(_ready(x, m)) + sum(bool(it.get('holder')) and DOES.get(it['stage']) == m for it in x['items'].values())
        n = max(0, min(room, -(-jobs // SHARE[m]) - len(_men(x, m, *ON))))
        room -= n
        rest = _men(x, m, 'resting')[:n]
        for i in rest:
            x['men'][i].update(state='woken', told=False, t=time.time())
        for _ in range(n - len(rest)):
            i = f"{NAMES[m]}-{sum(h['model'] == m for h in x['men'].values()) + 1}"
            x['men'][i] = {'model': m, 'effort': x['effort'][m], 'state': 'open', 'told': False}


def _open(x):
    return ', '.join(f"{i} ({h['model']}, {h['effort']})" for i, h in x['men'].items() if h['state'] == 'open')


def _orders(x, fresh=False):
    """What the dispatcher does now ('' = nothing). fresh: only when there is something it was not told yet."""
    due = [h for h in x['men'].values() if h['state'] in ('open', 'woken')]
    late = [(i, h) for i, h in x['men'].items() if h['state'] in ('working', 'woken') and not h.get('late')
            and time.time() - h['t'] > (LONG if h.get('item') else SILENT)]
    if fresh and not late and all(h['told'] for h in due):
        return ''
    for h in due:
        h['told'] = True
    out, woken = [], [i for i, h in x['men'].items() if h['state'] == 'woken']
    if _open(x):
        out.append(f'LAUNCH NOW, all in one message (description = the name, prompt = "start"): {_open(x)}')
    if woken:
        out.append(f"WAKE NOW: SendMessage \"Work is waiting: run your take command.\" to {', '.join(woken)}")
    for i, h in late:
        h['late'] = True
        out.append(f"LOOK: {i} has had {h.get('item') or 'no job'} for {(time.time() - h['t']) / 60:.0f} min. Read its notes; if it is gone: `release {i}`.")
    return '\n'.join(out)


def _quiet(x):
    if all(it['stage'] in OVER for it in x['items'].values()):
        return 'ALL JOBS ARE JOINED AND CHECKED: STEP 7, the final audit.'
    if not _at_work(x):
        return 'STALLED: jobs are left and nobody works on them. Tell the user what blocks.'
    return 'Nothing to launch: every waiting job has its helper. Run `watch` in the background and end your turn.'


def _state(x):
    """One line: what is where."""
    n = lambda s: sum(it['stage'] == s and i != WHOLE for i, it in x['items'].items())
    return (f"JOBS: {n('scout')} to scout, {n('build')} to build, {n('audit')} to audit, {n('done')} done. "
            f"HELPERS: {_at_work(x)} at work.{_left(x)}")


def _left(x):
    """The time left at the pace measured in finished jobs ('' = not measured yet). Never anyone's guess."""
    pace, stages = _pace(), [it['stage'] for it in x['items'].values()]
    if 'scout' in stages or not pace['sonnet'] or not pace['opus']:
        return ''
    free, end = [0.0] * x['cap'], 0.0
    for need in [('sonnet', 'opus')] * stages.count('build') + [('opus',)] * stages.count('audit'):
        t = 0.0
        for m in need:
            k = free.index(min(free))
            t = free[k] = max(free[k], t) + pace[m]
        end = max(end, t)
    return f' ABOUT {end:.0f} MIN LEFT at the measured pace (jobs that wait for others take longer).' if end else ''


def _pace():
    """Measured minutes per job and level: the average of the last 40 finished ones, any round."""
    t = _load('times.json')
    return {m: sum(t[m][-40:]) / len(t[m][-40:]) if t.get(m) else None for m in EFFORT}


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
    seen = [p for k in dict.fromkeys((it['from'], i)) for p in (_notes(x, k, q) for q in ('scout', 'build', 'audit')) if os.path.isfile(p)]
    if i == WHOLE:
        how = f"Work in {x['joined']} itself; no `join`. Read the NOT VERIFIED lines of all notes in {x['board']}/jobs and prove what can be proven."
    elif s == 'scout':
        how = f"Before `done`, write the list of jobs to {_notes(x, i, 'jobs', 'json')}"
    elif s == 'build':
        how = f"Build in your own work copy of {x['joined']}, made now (it holds every job joined so far). More work found: list it in {_notes(x, i, 'jobs', 'json')}"
    else:
        how = (('The scout says this is ALREADY DONE. Prove it, or build what is missing. ' if it.get('empty') else "Audit in the builder's work copy (its notes name it). ")
               + f"Then run `{_call(x, 'join', pid, i)}`; when it says YOURS, put this job's changes into {x['joined']} and run its check there. "
               'Nobody else joins until your `done`.')
    return (f"JOB {i}" + (f" (task {it['from']})" if it['from'] != i else '') + f"\nWHAT: {it['what']}\n"
            + (f"THE USER'S WORDS: {it['words']}\n" if it['words'] else '')
            + (f"FILES: {', '.join(it['files'])}\n" if it['files'] else '') + (f"READ FIRST: {', '.join(seen)}\n" if seen else '')
            + f"HOW: {how}\nNOTES: {_notes(x, i, s)}\nWHEN DONE: {_call(x, 'done', pid, i)}")


def _hold(x, pid):
    """Give this helper its next job, or let it rest. Returns what it reads."""
    h = x['men'][pid]
    got = _ready(x, h['model'])
    # every place is taken and a built job has no auditor: one who is not an auditor makes room
    if h['model'] != 'opus' and _at_work(x) >= x['cap'] and len(_ready(x, 'opus')) > sum(not x['men'][i].get('item') for i in _men(x, 'opus', *ON)):
        got = []
    if not got:
        h.update(state='resting', item=None)
        _crew(x)
        return f'REST: nothing waits for you now. End your turn with the one line RESTING: {pid}. A message wakes you when there is work.'
    it = x['items'][got[0]]
    free = [] if it['stage'] == 'scout' else [l['t1'] for a in it['after'] for k in _family(x['items'], a) for l in x['items'][k]['log']]
    h.update(state='working', item=got[0], t=time.time(), late=False, ready=max([it['since'], *free]), asked=None, line=0)
    it['holder'] = pid
    _crew(x)
    return _job(x, got[0], pid)


def helper_cmd(what, a, session):
    """take / join / done (a helper) and release (the dispatcher). None = not yet, ask again."""
    st, (pid, i) = _load('stamp.json'), (a + ['', ''])[:2]
    x = _live(st, session)
    h = (x or {}).get('men', {}).get(pid)
    if not h or h['state'] in ('open', 'gone'):
        print(f"{what.upper()} REFUSED: {pid or 'no name'} is not at work in a round of this session. A helper ends its turn.")
        return 1
    x['time'] = time.time()   # a round where helpers report is alive: its plan does not run out
    if what == 'release':
        i = h.get('item')
        if i:
            x.setdefault('lost', []).append([f'{pid} was gone, and {i} had to start again', time.time() - h['t']])
            x['items'][i]['holder'] = None
            x['joining'] = None if x.get('joining') == i else x.get('joining')
        h.update(state='gone', item=None)
        _crew(x)
        print(f"{pid} is off the round" + (f'; {i} waits again' if i else '') + f'.\n{_state(x)}\n{_orders(x)}')
    elif what == 'take':
        print(_job(x, h['item'], pid) if h.get('item') else _hold(x, pid))
    elif h.get('item') != i:
        print(f"{what.upper()} REFUSED: {pid} holds {h.get('item') or 'no job'}, not {i or '(no job named)'}")
        return 1
    elif what == 'join':
        if x.get('joining') not in (None, i):
            if not h.get('asked'):
                h['asked'] = time.time()
                _save_stamp(st)
            return None
        if h.get('asked'):
            h.update(line=time.time() - h['asked'], asked=None)
        x['joining'] = i
        print(f"YOURS: join {i} into {x['joined']} now, run its check there, then `done`.")
    else:
        why = _finish(x, pid, i, _opt(a, '--not').strip())
        if why:
            print(f'DONE REFUSED: {why}')
            return 1
        print(_hold(x, pid))
    _save_stamp(st)
    return 0


def _finish(x, pid, i, not_done):
    """Move a job one level on. Returns why it does not ('' = moved)."""
    it, s, h = x['items'][i], x['items'][i]['stage'], x['men'][pid]
    if s in DOES:   # else the user cancelled it meanwhile
        p, f, new = _notes(x, i, s), _notes(x, i, 'jobs', 'json'), {}
        if not (os.path.isfile(p) and os.path.getsize(p) > 20):
            return f'write your notes first: {p}'
        if s == 'audit' and i != WHOLE and x.get('joining') != i and not not_done:
            return f"{i} is not joined yet: `{_call(x, 'join', pid, i)}`, put it into {x['joined']}, run its check there"
        try:
            rows = json.load(open(f, encoding='utf-8-sig')) if os.path.isfile(f) else None
        except ValueError as e:
            return f'{f} is not valid JSON: {e}'
        if s == 'scout' and rows is None:
            return f'write the list of jobs first: {f} ([] when all of it is already done)'
        if rows is not None and i != WHOLE:
            new, bad = _jobs(rows, x['items'], it['from'], 'build')
            bad = bad or _circle({**x['items'], **new, i: dict(it, stage='split')})
            if bad:
                return f"{f}: {'; '.join(bad)}"
            os.replace(f, _notes(x, i, f'jobs.{s}', 'json'))   # read once: the next level may find more and write its own
        if s == 'scout':
            it['empty'] = not new
        it['stage'] = {'scout': 'split' if new else 'audit', 'build': 'audit', 'audit': 'done'}[s]
        if not_done:
            it['open'] = f'{s}: {not_done}'
        x['items'].update(new)
        now = time.time()
        mins = (now - h['t']) / 60
        it['log'].append({'stage': s, 'by': pid, 'min': round(mins, 1), 't0': h['t'], 't1': now, 'ready': h.get('ready') or h['t'], 'line': h.get('line') or 0})
        for k in (it, *new.values()):
            k['since'] = now
        if i != WHOLE:
            t = _load('times.json')
            t[h['model']] = (t.get(h['model'], []) + [round(mins, 2)])[-200:]
            _dump('times.json', t)
    else:
        x.setdefault('lost', []).append([f'{i} was cancelled while {pid} worked on it', time.time() - h['t']])
    x['joining'] = None if x.get('joining') == i else x.get('joining')
    it['holder'], h['item'] = None, None
    return ''


def look(session, watching=False):
    """`crew`: who to launch or wake now. `watch`: the same, but None while the dispatcher has nothing new to do."""
    st = _load('stamp.json')
    x = _live(st, session)
    if not x:
        print('no round is working for this session')
        return 1
    if not watching:
        x['time'] = time.time()   # the dispatcher is here: a plan that ran out runs on
    _crew(x)
    orders, quiet = _orders(x, fresh=watching), _quiet(x)
    _save_stamp(st)
    if watching and not orders and quiet.startswith('Nothing'):
        return None
    if not watching and any(h.get('item') for h in x['men'].values()):
        print('IN HAND: ' + ', '.join(f"{h['item']} {i}" for i, h in x['men'].items() if h.get('item')))
    print(_state(x) + '\n' + (orders or quiet) + ('\nThen run `watch` again in the background.' if orders else ''))
    return 0


def _patient(ask, limit, step):
    """Ask under the lock every `step` seconds until there is an answer; the lock is free in between."""
    t = time.time()
    while True:
        with _lock():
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
                       '(traps written into RULES.md), and show that line with the chart')
    if bad:
        print('PLAN REFUSED:\n  ' + '\n  '.join(bad))
        return 1
    st, path = _load('stamp.json'), os.path.abspath(plan_path)
    plans = [x for x in st.get('plans', []) if (x.get('session') in working or time.time() - x.get('time', 0) < MAX_AGE)
             and not (x.get('plan') == path and x.get('session') == session)]
    items = _jobs(data['tasks'], {}, '')[0]
    for it in items.values():
        it['words'] = it['words'] or str(data['words'])
    near = lambda k: os.path.abspath(os.path.join(os.path.dirname(path), str(data[k]))).replace(chr(92), '/')
    x = {'time': time.time(), 'plan': path, 'session': session, 'go': False, 'task': ' '.join(str(data['task']).split()), 'words': str(data['words']), 'board': near('board'),
         'joined': near('joined'), 'items': items, 'men': {}, 'cap': AT_ONCE, 'effort': {**EFFORT, **(data.get('effort') or {})},
         'box': _box_spec()}
    _crew(x)
    _save_stamp({'plans': plans + [x]})
    print(f"CHART READY. NOTHING MAY LAUNCH YET.\nSHOW THIS, word for word:\n{_chart(data, x)}\n"
          'THEN put up this box with AskUserQuestion, word for word (no answers filled in):\n' + json.dumps(x['box'], ensure_ascii=False)
          + f"\nWhen it comes back with Start ticked, run: python gate.py go \"{plan_path}\" --session {session}")
    return 0


def _models():
    """Which version each level runs on: a plan names only the level, Claude Code picks the version from these settings."""
    return '**Models:** ' + ', '.join(f"{m.title()} = {os.environ.get(f'ANTHROPIC_DEFAULT_{m.upper()}_MODEL') or 'the Claude Code default'}"
                                      for m in TOKENS_K) + '.'


def _chart(data, x):
    """The chart the user sees, the same shape every round."""
    cell = lambda s: ' '.join(str(s).split()).replace('|', '/')
    items, pace, t = x['items'], _pace(), _load('times.json')
    waits = [f"{i} after {', '.join(it['after'])}" for i, it in items.items() if it['after']]
    time_ = ('measured per job: ' + ', '.join(f'{NAMES[m]} {pace[m]:.0f} min ({len(t[m][-40:])} jobs)' for m in EFFORT)
             + '. The time left shows once the scouts have counted the jobs.') if all(pace.values()) else (
             'not measured yet for this way of working. The time left shows once the first jobs are finished.')
    return '\n'.join([f"## Round: {x['task']}", '| Task | What gets built |', '|---|---|', *(f"| {i} | {cell(it['what'])} |" for i, it in items.items()), '',
                      f"**Start:** {len(x['men'])} Haiku scout{'s' * (len(x['men']) > 1)} find out exactly what the {len(items)} tasks need and cut them into jobs.",
                      '**Then, by count:** one Sonnet for every job that waits, one Opus for every job that is built, never more at once than you tick. '
                      'Every audited job is joined at once. The last Opus checks the whole.',
                      *([f"**Waits:** {'; '.join(waits)}."] if waits else []), f'**Time:** {time_}',
                      f"TOKENS: about {len(x['men']) * TOKENS_K['haiku'] / 1000:.1f}M for the scouts, then about {(TOKENS_K['sonnet'] + TOKENS_K['opus']) / 1000:.2f}M "
                      'per job (measured averages per helper; one that takes a second job costs less)',
                      f"**Effort:** {', '.join(f'{m} {e}' for m, e in x['effort'].items())}.", _models(), _mem_line(),
                      f"**Lessons used:** {cell(data.get('lessons') or 'none on file')}"])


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
    x.update(go=True, time=time.time(), go_msg=boxes[-1]['t'], ram=ram, cap=min(helpers or AT_ONCE, AT_ONCE), men={})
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


def _shell(cmd):
    """Why a shell command is refused ('' = it may run). It reads words, so it narrows the shell; it cannot close it."""
    c = cmd.lower().replace(chr(92), '/')
    if re.search(r'(^|[;&|\n]\s*)(&\s*)?["\']?claude(\.exe|\.cmd)?["\']?(\s|$)', c) or re.search(CLI, c):
        return 'a command-line Claude is a helper outside the chart.'
    if _names(c):
        return ("this command names the gate's own files (its state, its folder or the settings). The only shell use of "
                "them is running a gate script: python <full path of gate.py> .... Read or search them with the Read or Grep tool; they "
                "are changed only with the mode off ('/bigboss off' from the user).")
    if re.search(r'claude_config_dir|managed-settings|disableallhooks|\.mcp\.json', c):
        return "this command names a file or setting the app takes its hooks or add-on servers from. That is the user's to change."
    if PY_TEXT and re.search(re.escape(PY_TEXT) + r'(?!/python[w\d.]*(\.exe)?(["\'\s]|$)|/scripts/|/lib/site-packages|/site-packages|/dist-packages)', c):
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
    if '/claude-mem/' in c or any(not re.search(start, c[:m.start()]) and not re.fullmatch(r'(/usr)?/bin/(ba)?sh', m.group())
                                  for m in re.finditer(prog, c)):
        return ("this command names the file of a program another hook starts (claude-mem, node, bash) other than to run "
                "it. A replaced one would run outside the gate.")
    rest = re.sub(RUN_GATE, ' ', c)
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
        return _refuse('a blind wait: it sleeps a fixed time whether the work is done or not. Wait for the thing itself, with a cap '
                       "(n=0; until grep -q DONE x.log || [ $((++n)) -gt 60 ]; do sleep 2; done), or run the job in the background and do your next item.")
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
            if h['model'] != model:
                return _refuse(f"'{pid}' is {h['model']}, this launch asks for {model or 'no model'}. Launch it with model {h['model']}.")
            if ti.get('effort') != h['effort']:
                return _refuse(f"'{pid}' has effort {h['effort']}, this launch asks for {ti.get('effort') or 'none'}. Launch it with effort {h['effort']}.")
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
                                 slow=SLOW, rules=rules, take=_call(x, 'take', pid), done=_call(x, 'done', pid, '<job>'))
            print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'allow',
                                                     'updatedInput': {**ti, 'prompt': f"{text}\nFROM THE DISPATCHER: {str(ti.get('prompt') or '').strip()}"}}}))
            return 0
    left = '; '.join(_open(x) for x in live if x.get('go') and _open(x)) or 'none'
    return _refuse('this launch is not a helper the gate asked for. Ask the user for the tasks, write plan.json, '
                   f"run `python \"{os.path.join(HERE, 'gate.py')}\" check plan.json --session {sid}`, show the chart and the box, `go` on their tick. "
                   "Then launch who `crew` or `watch` names: the name at the start of the Agent call's description, its model and its effort. "
                   f'Waiting to be launched: {left}.')


def _slow(sid, who, ms, cmd):
    """Write the slow command down for the round's report, and repeat the rule to the one that ran it, at most once a minute."""
    with _lock():
        log = _load('commands.json')
        if not re.search(r'gate\.py["\']? +(join|watch)\b', cmd):   # those two wait on purpose; the join line is measured by itself
            log[sid] = (log.get(sid, []) + [[ms / 1000, _short(cmd)]])[-500:]
            _dump('commands.json', log)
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
                if sid in _load('round.json').get('working', []) and not text.lstrip().startswith('<'):   # an app notice is not theirs
                    with _lock():
                        log = _load('said.json')
                        log[sid] = (log.get(sid, []) + [text[:4000]])[-100:]
                        _dump('said.json', log)
                print(_next(sid))
        except Exception:   # noqa: BLE001
            pass
        return 0
    if data.get('hook_event_name') == 'PostToolUse':   # the app hands over the user's ticks; only it writes them
        try:
            if data.get('tool_name') in ('Bash', 'PowerShell'):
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
        print(_next(s))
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
        print(json.dumps({'task': '', 'words': '', 'board': '', 'joined': '', 'lesson_tags': [], 'lessons': '',
                          'tasks': [{'id': t, 'what': '', 'files': [], 'after': []} for t in names]}, indent=1))
        return 0
    if a[:1] == ['round'] and a[1:2] in (['start'], ['end']):
        return (round_cmd(a[1], s, _opt(a, '--nothing-lost'), _opt(a, '--name')))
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
    if a[:1] == ['crew']:
        return look(s)
    if a[:1] in (['take'], ['join'], ['done'], ['release']):
        return helper_cmd(a[0], a[1:], s)
    print(__doc__)
    return 1


if __name__ == '__main__':
    a = sys.argv[1:]
    if a[:1] in (['join'], ['watch']):   # these two wait, so they take the lock again and again instead of keeping it
        wait, step, late = ((JOIN_WAIT, 2, 'NOT YET: another auditor is joining. Run the same command again.') if a[0] == 'join' else
                            (WATCH_WAIT, 15, 'Nobody new in an hour. Run `crew`, then `watch` again.'))
        code = _patient(lambda: cli(a) if a[0] == 'join' else look(_opt(a, '--session'), True), wait, step)
        if code is None:
            print(late)
        sys.exit(code or 0)
    if a:
        with _lock():
            code = cli(a)
        sys.exit(code)
    sys.exit(hook())
