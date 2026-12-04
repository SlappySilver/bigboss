"""Big Boss gate: makes the round hard to deviate from. The PreToolUse hook on the Agent tool runs this file with no
arguments (JSON on stdin). The dispatcher runs the commands (every one takes --session <id>):

    on / off                         put this session under the gate / take it out (the /bigboss command does this)
    ram [--use <GB>]                 show the PC's memory / set how much the helpers may use (the user's own number). No
                                     piece launches without it, or once that much has gone since the round started.
    seven <task>                     print a starting plan (4 haiku, 2 sonnet, 1 opus, the dispatcher) to edit
    check plan.json --target <min>   judge the plan and print the chart. Nothing may launch yet.
    go plan.json --answer "<reply>"  the user saw the chart and said go: their reply, quoted. Now pieces may launch.
    round start --name <r> / round end  lock the round (no new plan until `round end`) / open it again
    rechart plan.json --after <ids> --why "<what was learned>"
                                     a group reported: the edited plan (real times, the next group's new size) replaces
                                     the old one. Allowed in a working round. Launched pieces stay launched.
    add plan.json --why "<what came up>"
                                     something unexpected: a worker is added mid-round. Refused unless the round's end
                                     moves EARLIER than the last accepted chart.
    cancel <team or task>            the user (their latest message says cancel) cancels one task of the round (its team) or the whole plan (its task
                                     name): its pieces can no longer start. Always allowed.
    lesson --round <name> --wrong "<what went wrong>" --now "<what is done differently from now on>"
                                     one line into lessons.md (in the state folder). Every loss of a round becomes one.

Lessons are carried forward by the gate, not by memory: `check` prints every lesson and refuses a plan whose "lessons"
field does not say how they were applied to this chart; `round end` is refused until this round's lessons are written
(or --nothing-lost "<why>"); `go` is refused until the user has written a message AFTER the chart was made (a second
hook, on UserPromptSubmit, records when they write).

A plan: {"task", "ask": {"words", "reading"}, "counts": "<what the critical path showed for the team sizes>",
"lessons": "<how each earlier lesson that touches this round was applied>", "pieces": [{"id", "team", "model": haiku|sonnet|opus|main, "minutes": n or [best, likely, worst], "after": [ids]}]}.

check refuses the plan (exit 1, plain reasons) unless
  - no round is working for the session (a new task waits for the next round);
  - "ask" has the user's words and the dispatcher's one-sentence reading of them;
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
a launch before the pieces it waits for; workflows, hand-offs and (unless the user asked for one) new sessions; a
command-line Claude; a message to a helper when no round is working; and changes to the gate's own files. `off` and `go`
need the user's own words (kept by the UserPromptSubmit hook). A broken gate is a closed gate: an error refuses.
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
GO = re.compile(r'\b(go|yes|start|approved?|proceed)\b', re.I)
OFF = re.compile(r'big\s*boss\s+off', re.I)
# a go is made of these words only: any other word makes it a change, a condition or a later ("go when ready").
# Only for go: an off may say "until it's perfect".
GO_WORDS = set("go yes yep yeah ok okay ahead start approved approve proceed do it for sure please now lets let's "
               "good fine great looks sounds".split())
NOT = re.compile(r"\b(no|not|don.?t|never|wait|stop|hold)\b", re.I)   # a message with one of these asks for nothing
STATE_FILES = ('stamp.json', 'sessions.txt', 'round.json', 'prompts.json', 'lessons.md', 'messages.log', 'lock')
PATH_KEYS = ('file_path', 'notebook_path', 'path', 'source', 'destination', 'out_dir')   # where a tool names the file it writes
SHELL_KEYS = ('command', 'input', 'code')                                         # where a tool carries a shell command
# the one way a shell command may name the gate's folder: python <the full path of one of its scripts> ...
# gate.py needs a command word after it: without one it reads a hook call from its input, and a piped line would be
# taken for the user's own message. Only the flags -X utf8 and -B: -i would run piped code inside the gate.
RUN_GATE = (r'python[\d.]*(\.exe)?["\']?[ \t]+(-x[ \t]+utf8[ \t]+|-b[ \t]+)*["\']?[^\s"\'<>|;&]*skills/bigboss/'
            r'(gate\.py["\']?[ \t]+(on|off|ram|seven|check|go|round|rechart|add|cancel|lesson)\b|(test_gate|critical_path)\.py)')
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
# what the user's latest message must say before such a tool runs: a verb with the noun, and no question mark
ASK_SESSION = r'\b(start|open|new|launch|make|create|separate|another|own|split|side)(\s+\w+){0,3}\s+sessions?\b'
ASK_SCHED = (r'^\s*/(loop|schedule)\b|\b(schedule|loop)\s+(it|this|that|a|an|the|every)\b'
             r'|\bremind\s+me\s+(to|in|at|every|when|tomorrow|about)\b|\bwake\s+(me|yourself|up)\s+(in|at|every|when)\b'
             r'|\b(set|make|create|add|start)(\s+\w+){0,3}\s+(cron|loop|reminder|schedule|scheduled|wake-?up|timer)\b')
ASK_LEAVE = (r'\b(start|run|launch|spawn|use|send)(\s+\w+){0,3}\s+(agents?|autopilot)\b'
             r'|\b(move|send|run|continue|put)(\s+\w+){0,3}\s+(to|in|into|on)\s+(the\s+)?cloud\b')
# 6 the user asks for the mode: the command, its name alone, or a verb with it (a mention is not an ask)
ASK_ON = (r'^\s*/?big\s*boss\s*$|^\s*/bigboss\b(?!\s+off)|\bbig\s*boss\s+(mode|on)\b'
          r'|\b(use|start|run|go|turn\s+on|switch\s+on)(\s+\w+){0,2}\s+big\s*boss\b(?!\s+off)')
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


def _prompts(session):
    """What the user wrote in this session, oldest first: [{'t': time, 'text': words}] (kept by the UserPromptSubmit hook)."""
    v = _load('prompts.json').get(session)
    if isinstance(v, (int, float)):   # the format before the words were kept
        return [{'t': v, 'text': ''}]
    return v if isinstance(v, list) else []


def _norm(s):
    return ' '.join(str(s).lower().split())


def _asks(text, pattern, plain=False):
    """The user's message asks for the thing: it names it and does not say no (a wrong refusal costs one retyped line)."""
    return bool(re.search(pattern, text, re.I)) and not NOT.search(text) and not (plain and '?' in text)


def _last(session):
    return (_prompts(session) or [{}])[-1].get('text', '')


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
    m, use = _mem(), _load('ram.json').get('use')
    return ((f'MEMORY: the PC has {m[0]:.0f} GB, {m[1]:.1f} GB free now. ' if m else 'MEMORY: cannot be read on this system, so the limit is not enforced. ')
            + (f'The helpers may use {use:g} GB (the user\'s limit).' if use else
               'NO LIMIT SET: ask the user how much memory the helpers may use, then run `gate.py ram --use <GB>`. No piece launches before that.'))


def ram(use, session):
    """The user's memory limit for the helpers, in GB. Only their own number sets it."""
    if not use:
        print(_mem_line())
        return 0
    try:
        n = float(use)
    except ValueError:
        n = 0
    said = [float(x) for x in re.findall(r'(?<![\d.])(\d+(?:\.\d+)?)\s*(?:gb|g|gigs?|gigabytes?)\b', _last(session), re.I)]
    m = _mem()
    if n <= 0 or set(said) != {n} or not _asks(_last(session), r'\d', True):
        print(f"RAM REFUSED: the limit is the user's number: their latest message must name it in GB (e.g. '16 GB'), name "
              'no other amount in GB, and not be a question or a no. Ask them how much memory the helpers may use.')
        return 1
    if m and n > m[1]:   # a limit above what is free could never be reached: the PC would run dry first
        print(f'RAM REFUSED: {n:g} GB is more than is free now ({m[1]:.1f} GB of {m[0]:.0f}). Tell the user both numbers '
              'and ask again.')
        return 1
    _dump('ram.json', {**_load('ram.json'), 'use': n})
    print(_mem_line())
    return 0


def switch(on, session):
    if not on and not _asks(_last(session), OFF.pattern, True):
        print("OFF REFUSED: only the user turns the mode off: their latest message must say '/bigboss off'. "
              f"(By hand: they remove this session's line from {SESSIONS}.)")
        return 1
    if on and session not in _sessions() and not _asks(_last(session), ASK_ON, True):
        print("ON REFUSED: the mode is switched on for a session only when the latest message of that session's user "
              f"asks for Big Boss mode ('/bigboss'). (By hand: they add the session's id as a line to {SESSIONS}.)")
        return 1
    if not on or session not in _sessions():   # the off word is used up; words from before the mode came on do not count
        seen = _load('prompts.json')
        seen.pop(session, None)
        _dump('prompts.json', seen)
    s = [x for x in _sessions() if x != session] + ([session] if on else [])
    with open(SESSIONS + '.tmp', 'w', encoding='utf8') as f:
        f.write('\n'.join(s) + ('\n' if s else ''))
    _swap(SESSIONS)
    print(f"big boss mode {'ON' if on else 'OFF'} for session {session}" + ('\n' + _mem_line() if on else ''))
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
    open(LESSONS, 'a', encoding='utf8').write(f"- [{one(rnd)}] WRONG: {one(wrong)} | NOW: {one(now)}\n")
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
        if not any(x.get('session') == session and x.get('go') for x in _load('stamp.json').get('plans', [])):
            print('ROUND START REFUSED: this session has no plan the user said go to (check, show the chart, go).')
            return 1
        les0[session] = len(_lessons())
        w.append(session)
        started[session] = time.time()
        names[session] = name.strip()
        rm = _load('ram.json')   # the round's memory use is counted from here
        rm.setdefault('base', {}).pop(session, None)
        if _mem():
            rm['base'][session] = _mem()[1]
        _dump('ram.json', rm)
    else:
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
        started.pop(session, None)
        names.pop(session, None)
        les0.pop(session, None)
    _dump('round.json', {'working': w, 'started': started, 'names': names, 'lessons0': les0})
    print(f"round {'WORKING: no new task until `round end`' if what == 'start' else 'ENDED: new tasks may be planned'}")
    return 0


def cancel(task, session):
    """`task` is a team of the round (one task) or the plan's own task name (all of it)."""
    if not task.strip() or not _asks(_last(session), 'cancel', True) or not re.search(r'(?<!\w)' + re.escape(task.lower()) + r'(?!\w)', _last(session).lower()):
        print(f"CANCEL REFUSED: cancelling is the user's call: their latest message must say cancel and name '{task}' (and not no, not, "
              f"don't, wait, stop or hold). Their latest message: {_last(session)[:80]!r}")
        return 1
    st = _load('stamp.json')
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
    def before(i, seen=()):   # every piece that i waits for, directly or through others
        out = set()
        for a in by[i].get('after', []):
            if a not in seen:
                out |= {a} | before(a, seen + (i,))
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
    main = {p['id'] for p in data['pieces'] if p['model'] == 'main'}
    return {'after': {p['id']: [a for a in p.get('after', []) if a not in main] for p in data['pieces'] if p['id'] not in main},
            'teams': sorted({p['team'] for p in data['pieces'] if p['model'] != 'main'}),
            'teamof': {p['id']: p['team'] for p in data['pieces'] if p['model'] != 'main'}}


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
    ls = _lessons()
    if ls:
        print(f'LESSONS FROM EARLIER ROUNDS ({len(ls)}): apply each one that touches this round.\n' + '\n'.join(ls) + '\n')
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
    _save_stamp({'plans': plans})
    print(_mem_line())
    print(f"CHART READY ({r['total']:.1f} min). NOTHING MAY LAUNCH YET. Show the user every task, its team and the "
          f"estimated time; when they answer, run: python gate.py go \"{plan_path}\" --session {session} --answer \"<their reply>\"")
    return 0


def go(plan_path, session, answer):
    st = _load('stamp.json')
    x = _entry(st, plan_path, session)
    if not x:
        print('GO REFUSED: this plan was not checked for this session (run `check` first)')
        return 1
    if not answer.strip():
        print('GO REFUSED: --answer needs the user\'s reply to THIS chart, quoted. Show the chart and wait for them.')
        return 1
    since = [m for m in _prompts(session) if m.get('t', 0) > x['time']]
    if not since:
        print('GO REFUSED: the user has written nothing since this chart was made. "Go ahead" said BEFORE the chart is not '
              'a go. Show the chart and the cost (helpers, minutes), end your turn, and wait for their reply.')
        return 1
    used = {y.get('go_msg') for y in st.get('plans', []) if y.get('session') == session}   # a go counts for one chart
    hit = next((m for m in since if m.get('t') not in used and _asks(m.get('text', ''), GO.pattern, True) and len(m.get('text', '').split()) <= 8 and set(re.findall(r"[\w']+", m.get('text', '').lower())) <= GO_WORDS
                and _norm(answer) in _norm(m.get('text', ''))), None)
    if not hit:
        print('GO REFUSED: --answer must be the user\'s own words from a message written after this chart, and that '
              'message must not have been used for another chart, must be a short plain go (at most 8 words, no question mark, nothing but go-words: go, yes, go ahead, start, approved, proceed) and not no, not, don\'t, wait, stop or hold: ask for '
              'a plain go. What they wrote since the chart: '
              + ' | '.join(repr(m.get('text', '')[:80]) for m in since))
        return 1
    x['go'], x['answer'], x['time'], x['go_msg'] = True, answer, time.time(), hit['t']
    x['approved'] = len(x['left'])
    x['opus'] = sum(1 for m in x['left'].values() if m == 'opus')
    _save_stamp(st)
    print(f"GO: {len(x['left'])} agent(s) may start: " + ', '.join(f"{i} ({m})" for i, m in x['left'].items())
          + '. First lock the round (no piece starts before it): python gate.py round start --name <round> --session ' + session)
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
    n = sum(1 for p in data.get('pieces', []) if isinstance(p, dict) and p.get('model') != 'main')
    if n > max(18, x.get('approved', n)):
        bad.append(f"{n} helpers: the user said go to {x['approved']}, and a re-chart grows a round to 18 at most. "
                   'More needs a new chart and their go')
    op = sum(1 for p in data.get('pieces', []) if isinstance(p, dict) and p.get('model') == 'opus')
    if op > x.get('opus', op) + 2:
        bad.append(f"{op} Opus helpers: the user said go to {x['opus']}, and a re-chart adds two Opus at most (the cap "
                   'on helpers counts heads, not cost). More needs a new chart and their go')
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
    cp.report(data['pieces'])
    x['left'] = {p['id']: p['model'] for p in data['pieces'] if p['model'] != 'main' and p['id'] not in x.get('done', [])}
    x['after'], x['teamof'] = _shape(data)['after'], _shape(data)['teamof']
    x['time'] = time.time()   # a round that is still being re-charted is alive: its plan does not run out
    for a in after:   # measured, so a wrong "real time" in the edited plan shows
        t0, m = x.get('launched', {}).get(a), next((p.get('minutes') for p in data['pieces'] if p['id'] == a), None)
        if t0:
            print(f"measured: {a} was launched {(time.time() - t0) / 60:.1f} min ago; the plan says {m} min")
    x.setdefault('history', []).append({'time': time.time(), 'kind': name, 'why': why, 'from': x['predicted'], 'to': total})
    x['predicted'] = total
    _save_stamp(st)
    print(f"{name} ACCEPTED: the round now ends at {total:.1f} min. Tell the user in one line. Still to launch: "
          + (', '.join(f"{i} ({m})" for i, m in x['left'].items()) or 'none'))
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
                "them is running a gate script: python <full path of gate.py> .... Read them with the Read tool; they "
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
    last = _last(sid)
    working = sid in _load('round.json').get('working', [])
    for k in ('message', 'prompt', 'remaining_plan'):
        if isinstance(ti.get(k), str) and _names(ti[k]):
            return _refuse("a message or a brief that names the gate's own files (its folder, its state, a settings file) "
                           'is not sent: nobody else is asked to touch the gate. Tell the user instead.')
    if tool in ('Agent', 'Task'):   # Task is the same tool's older name
        with _lock():
            return launch(ti, sid)
    if tool in ('Workflow', 'mcp__ccd_session__hand_off_to_session'):
        return _refuse('in Big Boss mode work is done by the pieces of a charted plan, not by a workflow or a hand-off.')
    if tool == 'mcp__ccd_session__start_session' and not _asks(last, ASK_SESSION, True):
        return _refuse('a separate session is work outside the chart. It starts only when the user asks for a session '
                       'in their latest message.')
    if (tool in SCHEDULERS or tool.startswith('mcp__scheduled-tasks__')) and not _asks(last, ASK_SCHED, True):
        return _refuse('a scheduled task is work outside the chart. It is made only when the user asks for one in their '
                       'latest message.')
    if any(isinstance(ti.get(k), str) and re.search(SCHED_SHELL, ti[k].lower()) for k in SHELL_KEYS) and not _asks(last, ASK_SCHED, True):
        return _refuse('a scheduled job made in the shell is work outside the chart. It is made only when the user asks '
                       'for one in their latest message.')
    if re.match(LEAVES, tool) and not _asks(last, ASK_LEAVE, True):
        return _refuse('this tool starts helpers of its own or moves the session out of the gate. It runs only when the '
                       'user asks for it in their latest message.')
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
    live = [x for x in st.get('plans', []) if x.get('session') == sid and time.time() - x['time'] < MAX_AGE]
    for x in sorted(live, key=lambda x: not x.get('go')):
        for pid, m in list(x['left'].items()):
            if re.match(re.escape(pid.lower()) + r'(?![\w-])', desc):   # the whole id, not a prefix of a longer one
                if not x.get('go'):
                    return _refuse(f"piece '{pid}' is charted but the user has not said go. Show them the chart "
                                   "(each task, its team, the estimated time), wait, then run `gate.py go`.")
                if m != model:
                    return _refuse(f"the plan gives piece '{pid}' to {m}, this launch asks for {model or 'no model'}. "
                                   f"Launch it with model {m}.")
                if sid not in _load('round.json').get('working', []):
                    return _refuse("the round is not locked. Run `gate.py round start --name <round>` first: no piece "
                                   "starts outside a round.")
                early = [a for a in x.get('after', {}).get(pid, []) if a not in x.get('done', []) + x.get('cancelled', [])]
                if early:
                    return _refuse(f"piece '{pid}' waits for {', '.join(early)}, which never started. The order is "
                                   "haiku -> sonnet -> opus: launch those first.")
                rm, m = _load('ram.json'), _mem()
                if not rm.get('use'):
                    return _refuse('no memory limit is set. ' + _mem_line())
                if m:
                    # shortcut: counts everything on the PC that took memory since the round started, not only the
                    # helpers; upgrade when a per-helper figure has been measured
                    if sid not in rm.setdefault('base', {}):   # a round started before this rule
                        rm['base'][sid] = m[1]
                        _dump('ram.json', rm)
                    base = rm['base'][sid]
                    if base - m[1] >= rm['use']:
                        return _refuse(f"memory: {base - m[1]:.1f} GB has gone since the round started and the user's limit "
                                       f"for the helpers is {rm['use']:g} GB ({m[1]:.1f} GB free now). Wait for a helper to "
                                       'finish, or re-chart with fewer men alive at once. Tell the user.')
                del x['left'][pid]
                x.setdefault('done', []).append(pid)
                x.setdefault('launched', {})[pid] = time.time()
                _save_stamp(st)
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
    if data.get('hook_event_name') == 'UserPromptSubmit':   # silent, and never in the user's way
        try:
            # a notice the app writes itself (a finished background job, an event) starts with a tag, and quotes text
            # the dispatcher wrote: it is not the user's word
            full = str(data.get('prompt') or '')
            # outside the mode only a message that names Big Boss is kept (`on` asks for it); the next message drops it
            keep = sid in _sessions() or bool(re.search(r'big\s*boss', full, re.I))
            if not re.match(r'\s*<[a-z][\w-]*>', full, re.I) and (keep or sid in _load('prompts.json')):
                with _lock():
                    seen = _load('prompts.json')
                    # a no or a question past the cut still counts: the kept text says so
                    text = full[:500] + (' ... not' if NOT.search(full[500:]) or '?' in full[500:] else '')
                    if keep:
                        seen[sid] = (_prompts(sid) + [{'t': time.time(), 'text': text}])[-8:]
                    else:
                        seen.pop(sid, None)
                    _dump('prompts.json', seen)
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
    if a[:1] == ['ram']:
        return ram(_opt(a, '--use'), s)
    if a[:1] == ['seven']:
        t = a[1] if len(a) > 1 else 'task'
        print(json.dumps({'task': t, 'ask': {'words': '', 'reading': ''}, 'counts': '', 'pieces': [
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
        return (check(a[1], float(_opt(a, '--target', '60')), s))
    if a[:1] == ['go'] and len(a) > 1:
        return (go(a[1], s, _opt(a, '--answer')))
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
