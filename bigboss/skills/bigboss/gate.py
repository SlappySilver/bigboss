"""Big Boss gate: makes the round hard to deviate from. The PreToolUse hook on the Agent tool runs this file with no
arguments (JSON on stdin). The dispatcher runs the commands (every one takes --session <id>):

    on / off                         say whether this session is under the gate. The switch itself is the user's message:
                                     the hook turns the mode on at `/bigboss` and off at `/bigboss off`
    next                             print the one step that comes now (the hook prints it at every user message too)
    ask <on|off|session|schedule|agents|cancel <team>>
                                     print the fixed Yes/No box for a decision that is the user's. The gate never reads
                                     their sentences: a tick in this box, or one of the two commands, is the only word
    seven <task>                     print a starting plan (4 haiku, 2 sonnet, 1 opus, the dispatcher) to edit
    check plan.json --target <min>   judge the plan, print the chart and the box to put up. Nothing may launch yet.
    go plan.json                     the user ticked the after-chart box (Start, memory, helpers): its answers, which only
                                     the app can write (PostToolUse on AskUserQuestion), set the round's limits. Now
                                     pieces may launch.
    round start --name <r> / round end  lock the round (no new plan until `round end`) / open it again
    rechart plan.json --after <ids> --why "<what was learned>"
                                     a group reported: the edited plan (real times, the next group's new size) replaces
                                     the old one. Allowed in a working round. Launched pieces stay launched.
    add plan.json --why "<what came up>"
                                     something unexpected: a worker is added mid-round. Refused unless the round's end
                                     moves EARLIER than the last accepted chart.
    cancel <team or task>            after a Yes in the `ask cancel <team>` box: its pieces can no longer start (the plan's
                                     task name cancels the whole plan)
    lesson --round <name> --wrong "<what went wrong>" --now "<what is done differently from now on>"
                                     one line into lessons.md (in the state folder). Every loss of a round becomes one.

Lessons are carried forward by the gate, not by memory: `check` prints every lesson and refuses a plan whose "lessons"
field does not say how they were applied to this chart; `round end` is refused until this round's lessons are written
(or --nothing-lost "<why>"); `go` is refused until the user has answered the after-chart box put up AFTER the chart
was made (a PostToolUse hook on AskUserQuestion records the answers; a box sent with answers already filled in is
refused, so only the user's ticks count).

A plan: {"task", "board": "<folder of the round's notes, with RULES.md>", "ask": {"words", "reading": {"<team>": "<what it builds>"}}, "counts": "<what the critical path showed for the team sizes>",
"lesson_tags": [optional words: check prints only the lessons whose round name starts with one or whose text holds one],
"lessons": "<how each earlier lesson that touches this round was applied>", "pieces": [{"id", "team", "model": haiku|sonnet|opus|main, "minutes": n or [best, likely, worst], "after": [ids]}]}.

check refuses the plan (exit 1, plain reasons) unless
  - no round is working for the session (a new task waits for the next round);
  - "ask" has the user's words and one sentence per team of what will be built; "board" names the notes folder;
  - "counts" says what the critical path showed (team sizes come from the chart, before the teams are made);
  - every agent piece names its team and a model; "main" is the dispatcher, never launched;
  - every team has at least one haiku, one sonnet and one opus;
  - inside a team the order is haiku -> sonnet -> opus: every sonnet waits for a haiku of its team, every opus for
    a sonnet of its team, and no piece waits for a higher level of its own team;
  - every agent piece GOES UP THE CHAIN: a later piece of a strictly higher level waits for it, so nothing reaches
    the user unaudited;
  - the critical path fits the target time.

hook: a session listed in sessions.txt may start an agent only when the launch names a piece (its id at the start of the
Agent call's description, with that piece's model) of a plan that was checked AND confirmed with `go`, once. Other
sessions are not touched. Exit 2 + a sentence on stderr blocks the call. The same hook also refuses, in such a session:
a launch before the pieces it waits for; workflows, hand-offs and (without a tick in its box) new sessions; a
command-line Claude; a message to a helper when no round is working; and changes to the gate's own files. A fixed
box goes up word for word, a brief has the four HEADS, and the gate adds the same HELPER text to every one. A broken gate is a closed gate: an error refuses.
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
LEVEL = {'haiku': 0, 'sonnet': 1, 'opus': 2, 'main': 3}
MAX_AGE = 6 * 3600   # a confirmed plan may be worked through for this long
# k tokens one helper costs, by model (round 6 wave 5 ledger in rounds.md: 2204k/17 haiku, 2638k/14 sonnet, 2482k/10 opus)
TOKENS_K = {'haiku': 130, 'sonnet': 190, 'opus': 250}
# the after-chart box: its three questions are found by these words; the answers come only from the app
BOX_Q = {'start': r'\bstart\b', 'memory': r'\bmemory\b', 'helpers': r'\bhelpers?\b'}
STATE_FILES = ('stamp.json', 'sessions.txt', 'round.json', 'box.json', 'lessons.md', 'messages.log', 'lock')
PATH_KEYS = ('file_path', 'notebook_path', 'path', 'source', 'destination', 'out_dir')   # where a tool names the file it writes
SHELL_KEYS = ('command', 'input', 'code')                                         # where a tool carries a shell command
# the one way a shell command may name the gate's folder: python <the full path of one of its scripts> ...
# gate.py needs a command word after it: without one it reads a hook call from its input, and a piped line would be
# taken for the user's own message. Only the flags -X utf8 and -B: -i would run piped code inside the gate.
RUN_GATE = (r'python[\d.]*(\.exe)?["\']?[ \t]+(-x[ \t]+utf8[ \t]+|-b[ \t]+)*["\']?[^\s"\'<>|;&]*skills/bigboss/'
            r'(gate\.py["\']?[ \t]+(on|off|next|ask|seven|check|go|round|rechart|add|cancel|lesson)\b|(test_gate|critical_path)\.py)')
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
        'cancel': ('Cancel {} in this round?', 'Its helpers that have not started never start.')}
YES_AGE = 3600   # a Yes is good for this long
# what the dispatcher writes in every brief; the gate adds the rest, the same for every helper
HEADS = ('WORDS:', 'OWNS:', 'FACTS:', 'DONE WHEN:')
LEVEL_JOB = {
    'haiku': 'You SCOUT. Read only, change nothing. Map every item of WORDS: file and line, and what is there now.',
    'sonnet': 'You BUILD. Check the scouts\' notes on the board first (a claim, not a fact), then do every item of WORDS, one at a time, each with its check.',
    'opus': 'You AUDIT. The builders\' "done" is a claim: prove each item of WORDS with a probe of your own, and fix what is wrong.'}
HELPER = """
---- The same for every helper of the round (added by the gate) ----
PIECE: {id} | TEAM: {team} | MINUTES: {minutes}{ram}
JOB: {job}
NEXT MAN: {nxt}
FIRST READ: {rules}
NOTES FILE (yours alone): {notes}
RULES
1. WORDS is the whole spec. Nothing beyond it. Two readings: take the plain one and write the other in your notes.
2. Within 2 minutes, first line of your notes: SIZE: <minutes> min; split: yes/no; parts: <a> | <b>; I keep: <part>
3. Message "main" only to add or remove men: that SIZE line with split: yes, or a line starting ADD: or REMOVE:.
4. Change only files in OWNS. No subagents. Keep line endings. Never remove a failing test to pass. Label guesses.
5. Grep first, read only the line ranges you need, trim command output.
6. Blocked: end your turn with the question as your report.
REPORT (in your notes file, under 300 words, these lines in this order)
START / END: <clock read each time>
RESULT: <per item of WORDS: done, not done, why>
EVIDENCE: <the command or probe and what it printed>
FILES: <changed files>
NOT VERIFIED: <list, or none>
NEXT: <what the next man must do> = <minutes>; split: yes/no; parts: <a> | <b>
Your final message is one line: POSTED: {notes}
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
        gone = x.get('done', []) + x.get('cancelled', [])
        ready = [i for i in x.get('left', {}) if all(a in gone for a in x.get('after', {}).get(i, []))]
        step = (f"STEP 6, the round. Launch when what they wait for has posted: {', '.join(ready)}." if x.get('left')
                else 'every piece is launched. After the last POSTED: STEP 7 final audit, STEP 8 lessons, STEP 9 report.')
        return (f"BIG BOSS, round {r.get('names', {}).get(sid, '')}: {step} A message from the user is one of four, whatever "
                'its wording: a question (answer in 1-2 lines); a new task (next-round list, say it waits); a correction to a '
                'task of the round (to the helper that holds it); a cancel, stop or off (`ask cancel <team>` box). Not sure which: a box with those four.')
    if x and time.time() - x.get('time', 0) < MAX_AGE:
        if not x.get('go'):
            return ('BIG BOSS: STEP 4, the box. The chart is shown and the after-chart box is up or comes next; after Start run `go`. '
                    'If the user wants a change, whatever the wording: edit the plan, `check`, show the chart, box again.')
        if x.get('left'):
            return 'BIG BOSS: STEP 5, the start: `round start --name <round>`, then launch the first group.'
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


def _box_spec(helpers):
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
        {'question': 'Most helpers this round?', 'header': 'Helpers', 'multiSelect': False, 'options': [
            {'label': 'Unlimited', 'description': 'Re-charts may add helpers freely.'},
            {'label': str(helpers), 'description': 'Exactly the helpers on this chart.'}]}]}


def _box_read(answers):
    """The ticks of one box: (start, memory GB or None, helpers or None, why refused or '')."""
    got = {}
    for q, a in (answers or {}).items():
        for k, pat in BOX_Q.items():   # one key per question: the memory question names the helpers too
            if re.search(pat, str(q), re.I):
                got.setdefault(k, str(a))
                break
    if set(got) != set(BOX_Q):
        return False, None, None, 'the box must have the three questions: Start this round? / Memory the helpers may use? / Most helpers this round?'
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
        if not any(x.get('session') == session and x.get('go') and time.time() - x.get('time', 0) < MAX_AGE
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
    else:
        if session not in r.get('working', []):
            print('no round was working for this session: nothing to end')
            return 0
        t0 = started.get(session)   # absent for a round started before this rule: let it end
        left = [i for x in _load('stamp.json').get('plans', []) if x.get('session') == session and x.get('go')
                for i in x.get('left', {})]
        if left:
            print(f"ROUND END REFUSED: pieces of the round never started: {', '.join(left)}. Launch them, or the user "
                  'cancels their task (`gate.py cancel <task>`).')
            return 1
        tag = f"- [{names.get(session, '')}]"
        fresh = any(l.startswith(tag) for l in _lessons()[les0.get(session, 0):]) if names.get(session) else (
            os.path.exists(LESSONS) and os.path.getmtime(LESSONS) > (t0 or 0))
        if t0 and not fresh and not nothing_lost.strip():
            print('ROUND END REFUSED: no lesson was written under this round\'s name since it started. Every loss in the ledger (a piece over its minutes, '
                  'a send-back, a false report, a fault of your own) becomes `gate.py lesson --round .. --wrong .. --now ..`; '
                  'a loss a script can catch also becomes a gate rule with a test. Truly no loss: --nothing-lost "<why>".')
            return 1
        report = _report(session, names.get(session, ''), t0, _lessons()[les0.get(session, 0):], tag)
        started.pop(session, None)
        names.pop(session, None)
        les0.pop(session, None)
    _dump('round.json', {'working': w, 'started': started, 'names': names, 'lessons0': les0})
    print('round WORKING: no new task until `round end`\n' + _next(session) if what == 'start' else 'round ENDED: new tasks may be planned\n' + report)
    return 0


def _report(session, name, t0, fresh, tag):
    """The round's report, the same shape every time: the measured parts filled in, the rest as <...>."""
    x = next((x for x in reversed(_load('stamp.json').get('plans', [])) if x.get('session') == session and x.get('go')), {})
    first = x.get('history', [{}])[0].get('from', x.get('predicted', 0))
    real = f'{(time.time() - t0) / 60:.0f} min' if t0 else 'not measured'
    wrong = [re.sub(r'^- \[.*?\] WRONG: (.*?) \| NOW: (.*)$', r'- \1 -> \2', l) for l in fresh if l.startswith(tag)] or ['- nothing']
    rows = ''.join(f"| {t} | {'cancelled by you' if t in x.get('gone_teams', []) else '<done / not done: what>'} | <proof> |\n" for t in x.get('teams', []))
    return ('SHOW THIS, word for word, every <...> filled in:\n'
            f'## Round {name}: report\n| Team | Result | Proof |\n|---|---|---|\n{rows}'
            f"\n**Time:** {real}, charted {first:.0f} min. **Helpers:** {len(x.get('done', []))}.\n"
            '**Not proven:** <list, or none>\n**What went wrong, and what changes:**\n' + '\n'.join(wrong)
            + '\n**Waiting for the next round:** <list, or none>')


def cancel(task, session):
    """`task` is a team of the round (one task) or the plan's own task name (all of it)."""
    st = _load('stamp.json')
    mine = [x for x in st.get('plans', []) if x.get('session') == session]
    if not any(task in [x.get('task')] + x.get('teams', []) for x in mine):
        print(f"CANCEL REFUSED: '{task}' is neither a team nor the task of a plan of this session")
        return 1
    if not _yes(session, 'cancel', task):
        print(f"CANCEL REFUSED: cancelling is the user's call. {_how('cancel', task)}")
        return 1
    gone = []
    for x in st.get('plans', []):
        if x.get('session') != session:
            continue
        x['gone_teams'] = sorted(set(x.get('gone_teams', [])) | {t for t in x.get('teams', []) if task in (x.get('task'), t)})
        for i in list(x.get('left', {})):
            if task in (x.get('task'), x.get('teamof', {}).get(i)):
                gone.append(i)
                del x['left'][i]
                x.setdefault('cancelled', []).append(i)   # so a piece that waited for it is not stuck
    _save_stamp(st)
    print(f"task '{task}' CANCELLED: {len(gone)} piece(s) can no longer start ({', '.join(gone) or 'none were waiting'}). "
          "Stop its running agents now and say what they left behind.")
    return 0


def judge(data):
    """Every reason the plan breaks the rules (an empty list = it may be charted)."""
    if not isinstance(data, dict) or not isinstance(data.get('pieces'), list):
        return ['the plan needs {"task", "ask", "counts", "pieces"}: `python gate.py seven <task>` prints a start']
    pieces, bad = data['pieces'], []
    ids = [p.get('id') for p in pieces if isinstance(p, dict)]
    if (len(ids) != len(pieces) or len(set(ids)) != len(ids) or not all(isinstance(i, str) and i for i in ids)
            or any('minutes' not in p or not isinstance(p.get('after', []), list) for p in pieces)):
        return ['the plan needs every piece to have its own "id" and its "minutes" (no two pieces share an id; "after" is a list)']
    num = lambda v: isinstance(v, (int, float)) and v > 0
    if not all(num(p['minutes']) or (isinstance(p['minutes'], list) and len(p['minutes']) == 3 and all(map(num, p['minutes'])))
               for p in pieces):
        return ['the plan needs "minutes" above zero for every piece: one number, or three guesses [best, likely, worst]']
    ask = data.get('ask') if isinstance(data.get('ask'), dict) else {}
    missing = [k for k in ('words', 'reading') if not str(ask.get(k) or '').strip()]
    if missing:
        bad.append('ask first: "ask" needs "words" (the user\'s words for the tasks) and "reading" (what you will build '
                   f"from them, one sentence per task); missing: {', '.join(missing)}")
    if not str(data.get('counts') or '').strip():
        bad.append('"counts" is empty: run the critical path BEFORE making the teams and say what it showed '
                   '(why each team has this many haiku, sonnet and opus)')
    by = {p.get('id'): p for p in pieces}
    lost = [f"{p.get('id')} waits for '{x}', which is not a piece of the plan"
            for p in pieces for x in p.get('after', []) if x not in by]
    if lost:
        return bad + lost
    def before(i):   # every piece that i waits for, directly or through others (each visited once: no blow-up)
        out, todo = set(), list(by[i].get('after', []))
        while todo:
            a = todo.pop()
            if a not in out:
                out.add(a)
                todo += by[a].get('after', [])
        return out

    teams = {}
    for p in pieces:
        m = p.get('model')
        if m not in LEVEL:
            bad.append(f"{p.get('id')}: model must be haiku, sonnet, opus or main, not {m!r}")
            continue
        if m == 'main':
            continue
        t = str(p.get('team') or '').strip()
        if not t:
            bad.append(f"{p['id']}: needs a \"team\" (the task it works on)")
            continue
        teams.setdefault(t, set()).add(m)
        need = {'sonnet': 'haiku', 'opus': 'sonnet'}.get(m)
        if need and not any(by[a].get('team') == t and by[a].get('model') == need for a in before(p['id'])):
            bad.append(f"{p['id']} ({m}) waits for no {need} of its own team: inside a team the scouts report before "
                       "the builders start, and the builders before the auditors")
        if not [q for q in pieces if p['id'] in q.get('after', []) and LEVEL.get(q.get('model'), -1) > LEVEL[m]]:
            bad.append(f"{p['id']} ({m}): nothing of a higher level waits for it, so its work would reach the user unaudited")
        for a in p.get('after', []):
            q = by.get(a, {})
            if q.get('team') == t and LEVEL.get(q.get('model'), -1) > LEVEL[m]:
                bad.append(f"{p['id']} ({m}) waits for {a} ({q.get('model')}) of its own team: the order inside a team is "
                           "haiku -> sonnet -> opus, never the other way")
    for t, have in sorted(teams.items()):
        lack = [m for m in ('haiku', 'sonnet', 'opus') if m not in have]
        if lack:
            bad.append(f"team '{t}' has no {' and no '.join(lack)}: every task keeps at least one haiku, one sonnet and one opus")
    return bad


def _shape(data):
    """What the hook needs from a plan: which agent pieces each piece waits for, and the teams."""
    by = {p['id']: p for p in data['pieces']}

    def agents(ids):   # a wait for a dispatcher step is a wait for the helpers that step waits for
        out, todo, seen = [], list(ids), set()
        while todo:
            a = todo.pop(0)
            if a in seen:
                continue
            seen.add(a)
            if by[a]['model'] == 'main':
                todo += by[a].get('after', [])
            else:
                out.append(a)
        return out
    return {'after': {i: agents(p.get('after', [])) for i, p in by.items() if p['model'] != 'main'},
            'teams': sorted({str(p['team']).strip() for p in by.values() if p['model'] != 'main'}),
            'teamof': {i: str(p['team']).strip() for i, p in by.items() if p['model'] != 'main'},
            'minutes': {i: p['minutes'] for i, p in by.items() if p['model'] != 'main'}}


def _entry(st, plan_path, session):
    p = os.path.abspath(plan_path)
    for x in st.get('plans', []):
        if x.get('plan') == p and x.get('session') == session:
            return x
    return None


def check(plan_path, target, session):
    sys.path.insert(0, HERE)
    import critical_path as cp
    data = json.load(open(plan_path, encoding='utf8'))
    bad = judge(data)
    if session in _load('round.json').get('working', []):
        bad.append('a round is working: no task is added to a working round. Write it on the next-round list in the '
                   "user's words, tell them, and plan it after `round end`. (A group reported? use `rechart`. "
                   'Something unexpected? use `add`.)')
    if not str(data.get('board') or '').strip():
        bad.append('"board" is empty: the folder of this round\'s notes (it holds RULES.md and one folder per team)')
    if not bad:
        said = data['ask']['reading']
        lack = [t for t in _shape(data)['teams'] if not (isinstance(said, dict) and str(said.get(t) or '').strip())]
        if lack:
            bad.append(f'"ask"."reading" needs one sentence per team, {{"<team>": "<what it builds>"}}; missing: {", ".join(lack)}')
    ls = _lessons()
    if ls:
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
                       '(times taken from real rounds, traps written into briefs), and show that line with the chart')
    if any('not a piece of the plan' in x or 'the plan needs' in x for x in bad):
        print('PLAN REFUSED:\n  ' + '\n  '.join(bad))
        return 1
    try:
        r = cp.solve(data['pieces'])
    except AssertionError as e:   # pieces that wait on each other in a circle
        print('PLAN REFUSED:\n  ' + '\n  '.join(bad + [str(e)]))
        return 1
    if r['total'] > target + 1e-9:
        bad.append(f"the critical path is {r['total']:.1f} min, over the target of {target:.0f}: split a piece on it ({' -> '.join(r['path'])})")
    cp.TARGET = target
    cp.report(data['pieces'])
    if bad:
        print('PLAN REFUSED:\n  ' + '\n  '.join(bad))
        return 1
    st = _load('stamp.json')
    working = _load('round.json').get('working', [])
    plans = [x for x in st.get('plans', []) if (x.get('session') in working or (time.time() - x['time'] < MAX_AGE and x.get('left')))
             and not (x.get('plan') == os.path.abspath(plan_path) and x.get('session') == session)]
    plans.append({'time': time.time(), 'plan': os.path.abspath(plan_path), 'session': session, 'go': False, 'done': [],
                  'left': {p['id']: p['model'] for p in data['pieces'] if p['model'] != 'main'},
                  'predicted': r['total'], 'target': target, 'task': data.get('task'), **_shape(data)})
    plans[-1]['board'] = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(plan_path)), str(data['board'])))
    plans[-1]['box'] = _box_spec(len(plans[-1]['left']))
    _save_stamp({'plans': plans})
    print(f"CHART READY ({r['total']:.1f} min). NOTHING MAY LAUNCH YET.\nSHOW THIS, word for word:\n{_chart(data, r)}\n"
          'THEN put up this box with AskUserQuestion, word for word (no answers filled in):\n'
          + json.dumps(plans[-1]['box'], ensure_ascii=False)
          + f"\nWhen it comes back with Start ticked, run: python gate.py go \"{plan_path}\" --session {session}")
    return 0


def _chart(data, r):
    """The chart the user sees, the same shape every round."""
    teams = {}
    for p in data['pieces']:
        if p['model'] != 'main':
            teams.setdefault(str(p['team']).strip(), []).append(p)
    out = [f"## Round chart: {data.get('task')}", '| Team | What it builds | Haiku | Sonnet | Opus | Ready at |', '|---|---|---|---|---|---|']
    for t, ps in teams.items():
        n = [sum(p['model'] == m for p in ps) for m in ('haiku', 'sonnet', 'opus')]
        out.append(f"| {t} | {' '.join(str(data['ask']['reading'][t]).split()).replace('|', '/')} | {n[0]} | {n[1]} | {n[2]} | "
                   f"{max(r['finish'][p['id']] for p in ps):.0f} min |")
    return '\n'.join(out + ['', f"**Round:** {r['total']:.0f} min. **Helpers:** {sum(map(len, teams.values()))}, {r['peak']} at once at most. "
                              f"**Slowest chain:** {' -> '.join(r['path'])}.",
                              _tokens(data['pieces']), _mem_line(),
                              f"**Lessons used:** {' '.join(str(data.get('lessons') or 'none on file').split())}"])


def go(plan_path, session):
    st = _load('stamp.json')
    x = _entry(st, plan_path, session)
    if not x:
        print('GO REFUSED: this plan was not checked for this session (run `check` first)')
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
    n = len(x['left'])
    if helpers is not None and helpers < n:
        print(f'GO REFUSED: the user allowed {helpers} helpers and this chart has {n}. Re-chart to fit, then the box again.')
        return 1
    x['go'], x['time'], x['go_msg'] = True, time.time(), boxes[-1]['t']
    x['ram'], x['helpers'] = ram, helpers
    _save_stamp(st)
    print(f"GO: {n} agent(s) may start: " + ', '.join(f"{i} ({m})" for i, m in x['left'].items())
          + f". Memory: {'unlimited' if ram is None else f'{ram:g} GB'}; helpers this round: "
          + f"{'unlimited' if helpers is None else helpers}. First lock the round (no piece starts before it): "
          + 'python gate.py round start --name <round> --session ' + session)
    return 0


def rechart(plan_path, session, why, after, must_shorten):
    sys.path.insert(0, HERE)
    import critical_path as cp
    st = _load('stamp.json')
    x = _entry(st, plan_path, session)
    name = 'ADD' if must_shorten else 'RECHART'
    if not x or not x.get('go'):
        print(f'{name} REFUSED: no confirmed plan at this path for this session')
        return 1
    data = json.load(open(plan_path, encoding='utf8'))
    bad = judge(data)
    if not why.strip():
        bad.append('--why is empty: say what was learned (rechart) or what came up (add)')
    if not must_shorten:
        not_done = [a for a in after if a not in x.get('done', [])]
        if not after or not_done:
            bad.append('--after must name the piece(s) of the group that just reported, and they must have been launched'
                       + (f" (not launched: {', '.join(not_done)})" if not_done else ''))
    if not bad and 'teams' in x:
        new = [t for t in _shape(data)['teams'] if t not in x['teams']]
        if new:
            bad.append(f"team(s) {', '.join(new)} are not in the plan the user said go to: a new task waits for the next "
                       'round and its own chart')
        lost = [t for t in x['teams'] if t not in _shape(data)['teams'] and t not in x.get('gone_teams', [])]
        if lost:
            bad.append(f"team(s) {', '.join(lost)} of the plan the user said go to are missing: a task leaves a round "
                       'only when the user cancels it')
    n = sum(1 for p in data.get('pieces', []) if isinstance(p, dict) and p.get('model') != 'main'
            and p.get('id') not in x.get('cancelled', []))   # a cancelled piece never runs
    if x.get('helpers') is not None and n > x['helpers']:
        bad.append(f"{n} helpers: the user's box allows {x['helpers']} this round. More needs a new chart and their box")
    gone = [d for d in x.get('done', []) if d not in {p.get('id') for p in data.get('pieces', [])}]
    if gone:
        bad.append(f"launched pieces are missing from the edited plan: {', '.join(gone)} (keep them, with their real minutes)")
    if any('not a piece of the plan' in x or 'the plan needs' in x for x in bad):
        print(f'{name} REFUSED:\n  ' + '\n  '.join(bad))
        return 1
    try:
        total = cp.solve(data['pieces'])['total']
    except AssertionError as e:
        print(f'{name} REFUSED:\n  ' + '\n  '.join(bad + [str(e)]))
        return 1
    if must_shorten and not total < x['predicted'] - 1e-9:
        bad.append(f"the round would end at {total:.1f} min, the last chart says {x['predicted']:.1f}: a worker is added "
                   'mid-round ONLY when it shortens the critical path. (If the chart is out of date, `rechart` it with the '
                   'real times first, then `add`.)')
    if bad:
        print(f'{name} REFUSED:\n  ' + '\n  '.join(bad))
        return 1
    cp.report(data['pieces'], short=True)
    x['left'] = {p['id']: p['model'] for p in data['pieces'] if p['model'] != 'main'
                 and p['id'] not in x.get('done', []) + x.get('cancelled', [])}   # a cancel stays cancelled
    x.update({k: v for k, v in _shape(data).items() if k != 'teams'})
    x['time'] = time.time()   # a round that is still being re-charted is alive: its plan does not run out
    for a in after:   # measured, so a wrong "real time" in the edited plan shows
        t0, m = x.get('launched', {}).get(a), next((p.get('minutes') for p in data['pieces'] if p['id'] == a), None)
        if t0:
            print(f"measured: {a} was launched {(time.time() - t0) / 60:.1f} min ago; the plan says {m} min")
    x.setdefault('history', []).append({'time': time.time(), 'kind': name, 'why': why, 'from': x['predicted'], 'to': total})
    x['predicted'] = total
    _save_stamp(st)
    print(_tokens(data['pieces'], x.get('cancelled', [])))
    print(f"{name} ACCEPTED: the round now ends at {total:.1f} min. Tell the user in one line. Still to launch: "
          + (', '.join(f"{i} ({m})" for i, m in x['left'].items()) or 'none'))
    return 0


def _tokens(pieces, cancelled=()):
    ps = [p for p in pieces if p.get('model') in TOKENS_K and p.get('id') not in cancelled]
    return (f'TOKENS: about {sum(TOKENS_K[p["model"]] for p in ps) / 1000:.1f}M for the helpers '
            f'(estimate: {len(ps)} helpers x the measured average per model)')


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
        return _refuse('in Big Boss mode work is done by the pieces of a charted plan, not by a workflow or a hand-off.')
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
        mine = [i.lower() for x in _load('stamp.json').get('plans', []) if x.get('session') == sid for i in x.get('done', [])]
        why = ''
        if not working and (re.match(r'a[0-9a-f]{12,}$', to) or any(to.lower().startswith(i) for i in mine)):
            why = 'no round is working: a message to a helper is new work outside a round. Chart it.'
        # only a helper writes to "main", and every such message makes the dispatcher read its whole context again.
        # Its FIRST line decides (one word, the piece's id, may stand before it).
        # shortcut: it reads the words, so a helper that writes "split: yes" untruthfully gets through.
        elif to.lower() == 'main' and not re.match(r'(\S+\s+)?(size:.*split:\s*yes\b|(add|remove)\s*:)',
                                                   msg.strip().split('\n')[0], re.I):
            why = ('the dispatcher is messaged only to add or remove men: the first line is a size line that says '
                   '"split: yes", or starts with ADD: or REMOVE: and says why. Write everything else (your size line, '
                   'progress, results) in your notes on the board; your report reaches the dispatcher when you '
                   'finish. Blocked? End your turn with the question as your report.')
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
    desc, model = str(ti.get('description') or '').lower(), str(ti.get('model') or '')
    if str(ti.get('subagent_type') or '').lower() == 'fork':
        return _refuse('a fork runs on your own model and ignores the model of the piece. Launch the piece as a fresh agent.')
    st = _load('stamp.json') or {'plans': []}
    working = sid in _load('round.json').get('working', [])
    # a plan not re-charted for MAX_AGE stops even in a working round (on purpose: a re-chart brings it back)
    live = [x for x in st.get('plans', []) if x.get('session') == sid and time.time() - x['time'] < MAX_AGE]
    for x in sorted(live, key=lambda x: not x.get('go')):
        for pid, m in list(x['left'].items()):
            if re.match(re.escape(pid.lower()) + r'(?![\w-])', desc):   # the whole id, not a prefix of a longer one
                if not x.get('go'):
                    return _refuse(f"piece '{pid}' is charted but the user has not said go. Show them the chart "
                                   "(each task, its team, the estimated time), wait, then run `gate.py go`.")
                m_want = m
                if m != model:
                    return _refuse(f"the plan gives piece '{pid}' to {m}, this launch asks for {model or 'no model'}. "
                                   f"Launch it with model {m}.")
                if not working:
                    return _refuse("the round is not locked. Run `gate.py round start --name <round>` first: no piece "
                                   "starts outside a round.")
                early = [a for a in x.get('after', {}).get(pid, []) if a not in x.get('done', []) + x.get('cancelled', [])]
                if early:
                    return _refuse(f"piece '{pid}' waits for {', '.join(early)}, which never started. The order is "
                                   "haiku -> sonnet -> opus: launch those first.")
                rm, m, use = _load('ram.json'), _mem(), x.get('ram')
                if m and use is not None:
                    # shortcut: counts everything on the PC that took memory since the round started, not only the
                    # helpers; upgrade when a per-helper figure has been measured
                    if sid not in rm.setdefault('base', {}):   # a round started before this rule
                        rm['base'][sid] = m[1]
                        _dump('ram.json', rm)
                    base = rm['base'][sid]
                    if base - m[1] >= use:
                        return _refuse(f"memory: {base - m[1]:.1f} GB has gone since the round started and the user's limit "
                                       f"for the helpers is {use:g} GB ({m[1]:.1f} GB free now). Wait for a helper to "
                                       'finish, or re-chart with fewer men alive at once. Tell the user.')
                extra = ''
                if x.get('board'):   # a plan from before the fixed brief has none
                    text = str(ti.get('prompt') or '')
                    lack = [h for h in HEADS if not re.search(r'(?m)^' + re.escape(h) + r'[ \t]*\n?[ \t]*(?!(' + '|'.join(map(re.escape, HEADS)) + r'))\S', text)]
                    if lack:
                        return _refuse(f"the brief of '{pid}' lacks {', '.join(lack)} Every brief is these four lines, each with its text: "
                                       + ' '.join(HEADS) + ' The gate adds the rest (piece, board, rules, report shape).')
                    rules, team = os.path.join(x['board'], 'RULES.md'), x.get('teamof', {}).get(pid, '')
                    if not os.path.isfile(rules):
                        return _refuse(f"the round has no {rules}. Write the project's safety rules, forbidden files and build traps there once; every helper reads it.")
                    after = [i for i, a in x.get('after', {}).items() if pid in a]
                    mins = x.get('minutes', {}).get(pid, '')
                    extra = HELPER.format(id=pid, team=team, minutes=mins if not isinstance(mins, list) else f'{mins[1]} (at most {mins[2]})',
                                          ram=f" | MEMORY CAP FOR ALL HELPERS: {x['ram']:g} GB" if x.get('ram') else '', job=LEVEL_JOB[m_want],
                                          nxt=', '.join(after) or 'the dispatcher', rules=rules, notes=os.path.join(x['board'], team, pid + '.md'))
                del x['left'][pid]
                x.setdefault('done', []).append(pid)
                x.setdefault('launched', {})[pid] = time.time()
                _save_stamp(st)
                if extra:
                    print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'allow',
                                                             'updatedInput': {**ti, 'prompt': ti['prompt'].rstrip() + '\n' + extra}}}))
                return 0
    left = ', '.join(f"{i} ({m})" for x in live if x.get('go') for i, m in x['left'].items()) or 'none'
    return _refuse("this launch is not a piece of a confirmed plan. Ask the user for the tasks, write plan.json, "
                   f"run `python \"{os.path.join(HERE, 'gate.py')}\" check plan.json --target <minutes> --session {sid}`, "
                   "show the chart, and `go` on their reply; then start each piece with its id at the start of the Agent "
                   f"call's description and its model. Pieces still to launch: {left}.")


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
                print(_next(sid))
        except Exception:   # noqa: BLE001
            pass
        return 0
    if data.get('hook_event_name') == 'PostToolUse':   # the app hands over the user's ticks; only it writes them
        try:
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


def _many(a, name):
    out = []
    if name in a:
        for v in a[a.index(name) + 1:]:
            if v.startswith('--'):
                break
            out += [s for s in v.split(',') if s]
    return out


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
            print('ASK REFUSED: ask ' + ' | '.join(k for k in ASKS if k != 'cancel') + ' | cancel <team>')
            return 1
        print(_how(kind, what if kind == 'cancel' else ''))
        return 0
    if a[:1] == ['seven']:
        t = a[1] if len(a) > 1 else 'task'
        print(json.dumps({'task': t, 'board': '', 'ask': {'words': '', 'reading': {t: ''}}, 'counts': '', 'lesson_tags': [], 'lessons': '', 'pieces': [
            {'id': f'{t}-haiku-1', 'team': t, 'model': 'haiku', 'minutes': 2},
            {'id': f'{t}-haiku-2', 'team': t, 'model': 'haiku', 'minutes': 2},
            {'id': f'{t}-haiku-3', 'team': t, 'model': 'haiku', 'minutes': 2},
            {'id': f'{t}-haiku-4', 'team': t, 'model': 'haiku', 'minutes': 2},
            {'id': f'{t}-sonnet-a', 'team': t, 'model': 'sonnet', 'minutes': [8, 12, 20], 'after': [f'{t}-haiku-1', f'{t}-haiku-2']},
            {'id': f'{t}-sonnet-b', 'team': t, 'model': 'sonnet', 'minutes': [8, 12, 20], 'after': [f'{t}-haiku-3', f'{t}-haiku-4']},
            {'id': f'{t}-opus', 'team': t, 'model': 'opus', 'minutes': [8, 12, 18], 'after': [f'{t}-sonnet-a', f'{t}-sonnet-b']},
            {'id': f'{t}-final', 'model': 'main', 'minutes': 6, 'after': [f'{t}-opus']}]}, indent=1))
        return 0
    if a[:1] == ['round'] and a[1:2] in (['start'], ['end']):
        return (round_cmd(a[1], s, _opt(a, '--nothing-lost'), _opt(a, '--name')))
    if a[:1] == ['lesson']:
        return (lesson(_opt(a, '--round'), _opt(a, '--wrong'), _opt(a, '--now')))
    if a[:1] == ['cancel'] and len(a) > 1:
        return (cancel(a[1], s))
    if a[:1] == ['check'] and len(a) > 1:
        try:
            target = float(_opt(a, '--target', '60'))
            assert target > 0
        except (ValueError, AssertionError):
            print('CHECK REFUSED: --target needs a number of minutes')
            return 1
        return (check(a[1], target, s))
    if a[:1] == ['go'] and len(a) > 1:
        return (go(a[1], s))
    if a[:1] in (['rechart'], ['add']) and len(a) > 1:
        return (rechart(a[1], s, _opt(a, '--why'), _many(a, '--after'), a[0] == 'add'))
    print(__doc__)
    return 1


if __name__ == '__main__':
    if sys.argv[1:]:
        with _lock():
            code = cli(sys.argv[1:])
        sys.exit(code)
    sys.exit(hook())
