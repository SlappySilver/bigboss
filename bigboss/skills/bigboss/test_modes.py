"""Self-check of molecules and cells in gate.py: small rounds with made-up helpers, all in this process (the real state is never touched).
python test_modes.py   -> prints each case and ALL OK, or exits 1. test_gate.py checks the rest of the gate."""
import atexit
import contextlib
import importlib.util
import io
import json
import os
import re
import shutil
import sys
import tempfile
import time

TOP = tempfile.mkdtemp(prefix='bb-modes-').replace(chr(92), '/')
atexit.register(lambda: shutil.rmtree(TOP, ignore_errors=True))
os.environ['BIGBOSS_STATE'] = TOP + '/state'
spec = importlib.util.spec_from_file_location('gate', os.environ.get('GATE_UNDER_TEST') or os.path.join(os.path.dirname(os.path.abspath(__file__)), 'gate.py'))
gate = importlib.util.module_from_spec(spec)
sys.dont_write_bytecode = True
spec.loader.exec_module(gate)
gate._mem = lambda: (64.0, 40.0)   # never the real PC: a full one is not a fault of the gate
gate._free = lambda p: 999.0
gate.TURN_WAIT = 0
TRIES, fails = [], []
REAL_TRY = gate._start_try
gate._start_try = lambda x, k: TRIES.append((k, x['session']))   # run by tries() below, one after another
PY = '"' + sys.executable.replace(chr(92), '/') + '"'
RUN = """import os, sys
where = os.environ['BIGBOSS_LAYERS'].split(os.pathsep)
def read(f):
    return next((open(os.path.join(d, f)).read() for d in where if os.path.exists(os.path.join(d, f))), '')
f, *words = sys.argv[1:]
missing = [w for w in words if w not in read(f)]
sys.exit(f'{f} lacks {missing}' if missing else 0)
"""


def ok(name, cond, out=''):
    print(('ok   ' if cond else 'FAIL ') + name)
    if not cond:
        fails.append(name)
        print('     ' + str(out).strip().replace('\n', '\n     ')[-900:])


def has(f, *words):
    """The check: this file holds these words, in the first folder that has it."""
    return ' '.join((PY, 'run.py', f, *words))


def g(*a, sid='s'):
    """One command, as the gate runs it: what comes before the lock, the command, what comes after."""
    a, out = [*map(str, a), '--session', sid], io.StringIO()
    gate.PROOF.clear()
    with contextlib.redirect_stdout(out):
        gate._look_first(a)
        with gate._lock():
            code = gate.cli(a)
        gate._drop()
        gate.DROP.clear()
    return code, out.getvalue()


def tries():
    """The checks that nobody waits for."""
    while TRIES:
        with contextlib.redirect_stdout(io.StringIO()):
            gate._try(*TRIES.pop(0))


def state(sid='s'):
    return next(x for x in reversed(gate._load('stamp.json')['plans']) if x['session'] == sid)


def change(f, sid='s'):
    """The test reaches into the round, for what would take a whole round to get to."""
    st = gate._load('stamp.json')
    f(next(x for x in reversed(st['plans']) if x['session'] == sid))
    gate._save_stamp(st)


def answer(sid='s', **kw):
    time.sleep(0.02)   # later than what was shown, also for a clock that ticks every 16 ms
    b = gate._load('box.json')
    b[sid] = b.get(sid, []) + [{'t': time.time(), 'answers': kw['answers']}]
    gate._dump('box.json', b)


def box(mode=None, sid='s'):
    answer(sid, answers={'Start this round?': 'Start', 'Memory the helpers may use?': 'Unlimited', 'Most helpers at once?': 'Unlimited', **({'Which structure?': mode} if mode is not None else {})})


def write(p, text):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf8') as f:
        f.write(text if isinstance(text, str) else json.dumps(text))


def plan(tasks=('TA', 'TB'), waits={}, **over):
    p = TOP + '/plan.json'
    write(p, {'task': 'test', 'words': 'build it', 'board': TOP + '/board', 'real': TOP + '/real', 'joined': TOP + '/new', 'protected': [], 'lessons': 'x',
              'tasks': [{'id': t, 'what': f'{t} is built', 'steps': 9, **waits.get(t, {})} for t in tasks], **over})
    return p


def fresh(real=()):
    for d in ('board', 'real', 'new', 'new_work', 'new_lanes'):
        shutil.rmtree(f'{TOP}/{d}', ignore_errors=True)
    for f in ('round.json', 'stamp.json', 'box.json'):
        gate._dump(f, {})
    TRIES.clear()
    os.makedirs(TOP + '/real')
    write(TOP + '/board/RULES.md', 'none')
    write(TOP + '/board/run.py', RUN)
    write(TOP + '/real/old.txt', 'the old program\n')
    for n, t in dict(real).items():
        write(f'{TOP}/real/{n}', t)


LAW = [{'law': 'old.txt keeps its name', 'check': has('old.txt', 'old')}, {'law': 'be kind'}]


def start(mode, real=(), laws=LAW, tasks=('TA', 'TB'), **over):
    """A round of this structure up to the first helper."""
    fresh(real)
    p = plan(tasks, **over)
    out = g('check', p)[1]
    box(mode)
    out += g('go', p)[1]
    write(TOP + '/board/laws.json', laws)
    out += g('laws')[1]
    answer(answers={gate.ASKS['laws'][0]: 'Yes'})
    return out + g('round', 'start', '--name', 'r1')[1]


def who(job):
    """The helper that has this job, or takes it now: everybody the gate names is launched, as the dispatcher does it."""
    for _ in range(20):
        tries()
        g('crew')
        x = state()
        if x['items'][job].get('holder'):
            return x['items'][job]['holder']
        for pid, h in x['men'].items():
            if h['state'] in ('open', 'woken') and not h.get('item'):
                change(lambda y: y['men'][pid].update(state='working', t=time.time()))
                g('take', pid)
    raise AssertionError(f'nobody gets {job}: {json.dumps(state()["men"])[:600]} {state()["items"][job]}')


def done(job, files=(), rows=None, *extra, keep=False):
    """The holder of a job writes these files, its notes and its list, and hands it on."""
    pid, it = who(job), state()['items'][job]
    for n, text in dict(files).items():
        write(f'{TOP}/new_work/{job}/{n}', text)
    write(f'{TOP}/board/jobs/{job}.{it["stage"]}.md', 'RESULT: done, and here is why it is\nNOT VERIFIED: none')
    if rows is not None:
        write(f'{TOP}/board/jobs/{job}.jobs.json', rows)
    code, out = g('done', pid, job, *extra)
    if not keep:
        tries()
    return code, out


def item(k):
    return state()['items'][k]


def scout(t, *files):
    return done(t, rows=[{'id': f'{t}{n}', 'what': f'make {f}', 'files': [f], 'steps': 5, 'items': 1, 'screen': False} for n, f in enumerate(files, 1)])


def atom(k, *uses, check=None, **kw):
    return {'id': k, 'what': f'make {k}', 'files': [f'{k}.txt'], 'gives': f'{k}.txt holds {k}', 'uses': list(uses), 'check': check or has(f'{k}.txt', k), 'small': True, **kw}


def log(code=0):
    write(TOP + '/board/tests.log', f'ran\nEXIT {code}\n')
    os.utime(TOP + '/board/tests.log', (time.time() + 2,) * 2)
    return TOP + '/board/tests.log'


def all_tests(job, *faults):
    who(job)
    write(f'{TOP}/board/jobs/{job}.faults.json', list(faults))
    return done(job, (), None, '--tests', log(1 if faults else 0))


# ---- 1. the choice
fresh()
ok('the advice names a structure that exists', gate.ADVICE in gate.MODES and {*gate.MODES} == {*gate.RESULTS}, gate.ADVICE)
c, o = g('check', plan())
x, q = state(), next(json.loads(l) for l in o.splitlines() if l.startswith('{"questions"'))['questions'][3]
ok('lanes are recommended, only they are marked, and the reason is in the chart', x['recommended'] == 'lanes' and 'lanes recommended. ' + gate.WHY in o
   and [w['label'] for w in q['options']] == ['Lanes (Recommended)', 'Molecules', 'Cells'], o)
ok('molecules and cells are offered as experiments that were slower and dearer', all('Experiment. Slower and dearer in the real test' in w['description'] for w in q['options'][1:]), q)
ok('the box asks for the structure, with the results', q['question'] == 'Which structure?' and all(r in w['description'] for r, w in zip(gate.RESULTS.values(), q['options'])), q)
ok('a structure nobody knows: refused', 'PLAN REFUSED' in g('check', plan(mode='crystal'))[1])
ok('the one the user named is marked, and is not ticked by that', 'You asked for this one' in g('check', plan(mode='cells'))[1] and state()['mode'] == 'lanes')
p = plan()
for tick, want in ((None, 'lanes'), ('', 'lanes'), ('Lanes', 'lanes'), ('Molecules (Recommended)', 'molecules'), ('cells', 'cells')):
    g('check', p)
    box(tick)
    c, o = g('go', p)
    ok(f'ticked {tick!r}: {want}, whatever was advised', c == 0 and state()['mode'] == want, o)
for tick in ('Crystal', 'not cells', 'cells or lanes'):
    g('check', p)
    box(tick)
    c, o = g('go', p)
    ok(f'the structure {tick!r}: not a go', c == 1 and 'none of lanes' in o, o)
p = plan(waits={'TB': {'words': 'y', 'after': ['TA']}})
said = g('check', p)[1]
box('Cells')
c, o = g('go', p)
o = said + o
ok('a plan where a task waits: only lanes', c == 1 and 'Only lanes can hold a task back' in o, o)

# ---- 2. the laws
fresh()
p = plan()
g('check', p)
box('Molecules')
c, o = g('go', p)
ok('after the tick the session writes the laws first', c == 0 and 'laws.json' in o and 'round start --name' not in o, o)
ok('no laws: the round does not start', 'ROUND START REFUSED' in g('round', 'start', '--name', 'r')[1])
for what, rows, word in (('eleven laws', [{'law': 'x'}] * 11, '1 to 10'), ('none', [], '1 to 10'), ('a law whose check fails today and is no goal', [{'law': 'x', 'check': has('old.txt', 'nope')}], 'fails on the program as it is'),
                         ('a goal that is reached already', [{'law': 'x', 'check': has('old.txt', 'old'), 'goal': True}], 'marked as a goal'), ('a check with shell signs', [{'law': 'x', 'check': 'python a.py | grep x'}], 'no shell signs'),
                         ('a check that names the gate', [{'law': 'x', 'check': 'python ~/.claude/bigboss-state/x.py'}], "gate's own files"), ('a program that is not there', [{'law': 'x', 'check': 'nosuchprogram a'}], 'no program here')):
    write(TOP + '/board/laws.json', rows)
    c, o = g('laws')
    ok(f'{what}: refused', c == 1 and word in o, o)
answer(answers={gate.ASKS['laws'][0]: 'Yes'})
time.sleep(0.02)
write(TOP + '/board/laws.json', LAW)
c, o = g('laws')
ok('good laws are shown with the box', c == 0 and '1. old.txt keeps its name' in o and '"questions"' in o, o)
c, o = g('round', 'start', '--name', 'r')
ok('a Yes from before these laws were shown does not count', c == 1 and 'has not ticked the laws' in o, o)
answer(answers={gate.ASKS['laws'][0]: 'Yes'})
write(TOP + '/board/laws.json', LAW + [{'law': 'one more'}])
c, o = g('round', 'start', '--name', 'r')
ok('laws that changed after they were shown: refused', c == 1 and 'changed after they were shown' in o, o)
write(TOP + '/board/laws.json', LAW)
c, o = g('round', 'start', '--name', 'r')
ok('the ticked laws start the round', c == 0 and 'round WORKING' in o and 'LAUNCH NOW' in o, o)

# ---- 3. molecules, from the scouts to the report
o = start('Molecules')
scout('TA', 'a.txt')
ok('nothing is divided before all scouts are through', 'base' not in state()['items'])
scout('TB', 'b.txt')
b = item('base')
pid = who('base')
text = g('take', pid)[1]
ok('one Opus writes the base; the finds of the scouts are in its list already', b['model'] == 'opus' and b['kind'] == 'element' and [r['id'] for r in json.load(open(TOP + '/board/jobs/base.jobs.json'))] == ['TA1', 'TB1'], b)
ok('its job is small, and it reads the laws', 'keep it small' in text and 'LAW 1: old.txt keeps its name' in text, text)
change(lambda x: x['men'][pid].update(t=time.time() - 3 * 3600))
gate._dump('agents.json', {'agent': ['s', pid]})
ok('nobody hurries the first agent', gate._overtime('s', 'agent') is False)
c, o = done('base', {'base.txt': 'base'}, [atom('a'), {**atom('b'), 'check': ''}])
ok('a piece without a check: refused', c == 1 and 'a check is a command' in o, o)
c, o = done('base', {'base.txt': 'base'}, [atom('a', 'ghost')])
ok('a piece that needs what nobody builds: refused', c == 1 and 'nobody builds' in o, o)
c, o = done('base', {'base.txt': 'base'}, [atom('a', 'b', check=has('a.txt', 'a', 'b-inside'), tasks=['TA']), atom('b', 'a', tasks=['TB']), atom('c', 'a', small=False), atom('d'), atom('z')])
its = state()['items']
ok('all pieces are on the list at once, the small ones for a Haiku', c == 0 and [its[k]['model'] for k in 'abcd'] == ['haiku', 'haiku', 'sonnet', 'haiku'] and all(its[k]['stage'] == 'build' for k in 'abcd'), o)
ok('the base is in, its work copy is gone', os.path.exists(TOP + '/new/base.txt') and not os.path.exists(TOP + '/new_work/base'))
text = g('take', who('c'))[1]
ok('a piece reads what it uses, and nothing of the others', 'a.txt holds a' in text and 'd.txt holds' not in text, text)
c, o = done('d', {'d.txt': 'wrong'})
ok('a piece whose check fails is a strained bond, and the next one hears the error', item('d')['tired'] and item('d-bond')['stage'] == 'repair' and "lacks ['d']" in g('take', who('d-bond'))[1], item('d'))
ok('the next one is another model than the builder first, or the builder and then a stronger one', item('d-bond')['hand'] == item('d')['by'] and [n['model'] for n in item('d-bond')['next']] == ['sonnet'], item('d-bond'))
done('d-bond', {'d.txt': 'still wrong'})
ok('a repair that does not make it fit stays out, and goes to the next', open(TOP + '/new/d.txt').read() == 'wrong' and item('d-bond')['model'] == 'sonnet' and item('d-bond')['stage'] == 'repair', item('d-bond'))
done('d-bond', {'d.txt': 'd at last'})
ok('one that fits is in', item('d')['holds'] and open(TOP + '/new/d.txt').read() == 'd at last' and not item('d').get('open'), item('d'))
done('c', {'c.txt': 'c'})
ok('a piece is not tried before what it needs is in', item('c')['stands'] and not item('c').get('tried') and not item('c').get('holds'), item('c'))
done('b', {'b.txt': 'b'})
ok('two that need each other: nothing yet with one of them', not item('b').get('tried'))
done('a', {'a.txt': 'a b-inside'})
ok('both in: tried together, and what needs them follows', all(item(k)['holds'] for k in 'abc'), {k: item(k) for k in 'abc'})
done('z', {'z.txt': 'z'})
who('tests-1')
c, o = done('tests-1', (), None, '--tests', log(1))
ok('failing tests without a list: refused', c == 1 and 'one entry for each test file' in o, o)
c, o = all_tests('tests-1', *({'file': f'test_{n}.py', 'fails': [f'case {n}: broken']} for n in range(6)))
mends = [k for k, it in state()['items'].items() if k.startswith('mend-1')]
ok('what fails is shared out by test file', len(mends) == 4 and all(item(m)['model'] == 'opus' for m in mends) and sum(item(m)['what'].count('case') for m in mends) == 6, mends)
c, o = done(mends[0], {'d.txt': 'BAD'})
ok('a repair that breaks what fitted stays out', 'NOT IN: d fitted before' in o and open(TOP + '/new/d.txt').read() == 'd at last', o)
for m in mends[1:]:
    done(m, {f'{m}.txt': 'x'}, None)
all_tests('tests-2')
ok('nothing fails: one last merge by an Opus', item('last-merge')['model'] == 'opus' and item('last-merge')['kind'] == 'last')
ok('the round is not over before it', 'ROUND END REFUSED' in g('round', 'end')[1])
c, o = done('last-merge', (), None, '--tests', log(1))
ok('the last merge with failing tests: refused', c == 1 and 'EXIT 1' in o, o)
c, o = done('last-merge', (), None, '--tests', log())
ok('the last merge is in: all is joined', c == 0 and 'ALL JOBS ARE JOINED' in g('crew')[1], o)
g('final', '--used', 'Start -> Menu -> it is there', '--no-build', 'a test')
for n in range(9):
    c, o = g('round', 'end', '--unmerged', 'a test', '--nothing-lost', 'a test')
    for w in re.findall(r'^(W\d):', o, re.M):
        g('waste', w, '--cause', 'machine', '--why', 'a test', '--now', 'nothing')
    f = TOP + '/board/jobs/report.json'
    if 'report needs your words' in o:
        write(f, {'now': 'It is built.', 'proof': {'TA': 'seen', 'TB': 'seen'}, 'not_proven': [], 'next': [], 'your_turn': ''})
        os.utime(f, (time.time() + 5,) * 2)
    if c == 0:
        break
ok('the report names the structure, the advice and the tries', c == 0 and f"**Structure:** molecules. Advised: {state()['recommended']}" in o and 'tries did not get in' in o and '| TA | done' in o and '| TB | done' in o, o)
ok('nothing is left of the work copies', not os.path.exists(TOP + '/new_work'))

# ---- 4. molecules: checks that prove nothing, checks that are wrong, limits
start('Molecules')
scout('TA', 'a.txt'), scout('TB', 'b.txt')
done('base', {'base.txt': 'base'}, [atom('a', check=has('old.txt', 'old')), atom('b', check=has('b.txt', 'impossible')), atom('c', check=has('c.txt', 'never')), atom('d', 'c')], '--open', 'look at it')
c, o = done('a', {'a.txt': 'a'})
ok('a check that passes without the piece is sent back', c == 1 and 'proves nothing' in o and not os.path.exists(TOP + '/new/a.txt'), o)
pid = who('a')
g('recheck', pid, 'a', has('old.txt', 'the'), '--why', 'the old one proves nothing')
c, o = done('a')
ok('a new one that proves nothing either: not taken', c == 1 and 'proves nothing' in o and item('a')['check'] == has('old.txt', 'old'), o)
g('recheck', pid, 'a', has('a.txt', 'a'), '--why', 'the old one proves nothing')
c, o = done('a')
ok('a better one is taken', c == 0 and item('a')['holds'] and item('a')['check'] == has('a.txt', 'a') and item('a')['blind'] is False, item('a'))
who('b')
g('recheck', who('b'), 'b', has('b.txt', 'b'), '--why', 'nobody writes impossible')
c, o = done('b', {'b.txt': 'b'})
ok('the check is wrong: somebody else decides, never the builder', c == 0 and item('b')['wait'] == 'b-judge' and not item('b').get('holds') and item('b-judge')['not_by'] == item('b')['by'] and who('b-judge') != item('b')['by'], item('b'))
text = g('take', who('b-judge'))[1]
c, o = g('done', who('b-judge'), 'b-judge')
ok('the judge sees both checks and has to answer', 'impossible' in text and 'nobody writes impossible' in text and c == 1, text + o)
g('done', who('b-judge'), 'b-judge', '--yes', 'right')
tries()
ok('yes: the new check counts, and the piece fits', item('b')['holds'] and item('b')['check'] == has('b.txt', 'b'), item('b'))
done('d', {'d.txt': 'd'})
done('c', {'c.txt': 'c'})
for n in range(12):
    if item('c-bond')['stage'] != 'repair':
        break
    done('c-bond', {'c.txt': f'try {n}'})
ok('a repair stops after its turns, and is written down', n <= gate.HANDS and item('c')['tired'] and item('c')['open'] and len(item('c-bond')['failed']) == item('c')['turns'], item('c-bond'))
ok('what stands on it is tried, and not repaired while the cause is below', item('d')['holds'] and 'd-bond' not in state()['items'], item('d'))
who('tests-1')
all_tests('tests-1')
ok('what never fitted goes to the strong ones at the end, too', "lacks ['never']" in item('mend-1')['what'], item('mend-1'))
c, o = done('mend-1', (), [{**atom('c'), 'check': has('c.txt', 'c')}])
all_tests('tests-2')
ok('they can put a wrong check right: what is built stays and is tried again', item('c')['holds'] and item('c')['check'] == has('c.txt', 'c') and 'last-merge' in state()['items'], item('c'))

start('Molecules')
scout('TA', 'a.txt'), scout('TB', 'b.txt')
write(TOP + '/board/checks/own.py', RUN)
own = f'{PY} checks/own.py e.txt e'
done('base', {'base.txt': 'base'}, [atom('a', 'b', check=has('a.txt', 'nope')), atom('b'), atom('c'), atom('e', check=own), atom('f', files=['shared.txt'], check=has('shared.txt', 'line-of-f')), atom('h', files=['shared.txt'], check=has('shared.txt', 'line-of-h'))])
g('recheck', who('a'), 'a', has('a.txt', 'a'), '--why', 'it asks for nope')
c, o = done('a', {'a.txt': 'a'})
ok('a new check before what it needs is in: nobody can tell yet', c == 1 and 'not in yet' in o, o)
who('e')
write(TOP + '/board/checks/own.py', 'pass')
c, o = done('e', {'e.txt': 'bad'})
ok('a check that somebody changed in place does not count', c == 1 and 'changed in place' in o, o)
write(TOP + '/board/checks/own.py', RUN)
who('f'), who('h')
time.sleep(0.05)
done('f', {'shared.txt': 'line-of-f\n'})
c, o = done('h', {'shared.txt': 'line-of-h\n'})
ok('a file that another one changed meanwhile: merge first', c == 1 and 'was changed by f' in o, o)
c, o = done('h', {'shared.txt': 'line-of-h\n'})
ok('merged badly: the lines of the other one are missed', c == 1 and 'line-of-f' in o, o)
c, o = done('h', {'shared.txt': 'line-of-f\nline-of-h\n'})
ok('merged well: both are in', c == 0 and item('f')['holds'] and item('h')['holds'], o)
c, o = done('c', {'c.txt': 'c', 'c1.txt': 'x'}, [atom('c1', files=['c1.txt', 'c2.txt'], check=has('c2.txt', 'c'))])
ok('a big piece names its parts, and stands on them', c == 0 and item('c1')['parent'] == 'c' and item('c')['uses'] == ['c1'] and item('c1')['depth'] == 1, o)
pid = who('c1')
g('release', pid)
ok('a crashed helper: its job goes back on the list, for the same model', not item('c1')['holder'] and item('c1')['stage'] == 'build' and who('c1') != pid, item('c1'))
old = {'old.txt': 'gone'}
first = done('e', {**old, 'e.txt': 'e'})[1]
second = done('c1', {**old, 'c2.txt': 'c'})[1]
ok('what breaks a law stays out, and goes to a stronger one', 'NOT IN: it breaks a law' in first + second and item('e')['model'] == 'sonnet', first + second)
third = done('b', {**old, 'b.txt': 'b'})[1]
ok('the third place that breaks it: then the law is wrong, it stops nobody and is reported', item('b')['stands'] and state()['laws'][0]['off'] and any('counted as wrong' in l for l in gate._unsure(state())), third)
c, o = done('a', (), None, '--owner', 'a login')
ok('only the user can go on with it: nobody else gets it', item('a')['stage'] == 'owner', o)
st = state()
ok('`join` and `pin` do not exist here', 'JOIN REFUSED' in g('join', who('e'), 'e', 'e.txt')[1] and 'PIN REFUSED' in g('pin', who('e'), 'e', 'x')[1])

# ---- 5. a check that hangs, and one that the gate lost
x = {'board': TOP + '/board'}
write(TOP + '/board/slow.py', 'import subprocess, sys, time\nsubprocess.Popen([sys.executable, "-c", "import time; time.sleep(20)"])\ntime.sleep(20)')
t = time.time()
said = gate._run(x, f'{PY} slow.py', [TOP + '/real'], 1)
ok('a check that never ends is stopped, with what it started', 'ran longer' in said and time.time() - t < 12, said)
y = {'session': 's', 'board': TOP + '/board', 'items': {}, 'tries': {'k': {'t': time.time() - 9999, 'n': 1}, 'm': {'t': time.time(), 'n': 1}}}
TRIES.clear()
gate._spawn(y)
ok('a check that gave no sign for long is started again, one at work is not', TRIES == [('k', 's')] and y['tries']['k']['n'] == 2, TRIES)
TRIES.clear()

start('Molecules')   # once with the real process, as in a round
scout('TA', 'a.txt'), scout('TB', 'b.txt')
done('base', {'base.txt': 'base'}, [atom('a'), atom('b', check=has('b.txt', 'never'))])
fake, gate._start_try = gate._start_try, REAL_TRY
done('a', {'a.txt': 'a'})
done('b', {'b.txt': 'b'})
gate._start_try = fake
for _ in range(100):
    if not state().get('tries'):
        break
    time.sleep(0.2)
ok('the real process for a check says what came out, and the list goes on', item('a').get('holds') is True and item('b').get('tired') and 'b-bond' in state()['items'], [item('a'), item('b')])

# ---- 6. cells
BIG = 'line\n' * 500


def cell(k, *files, check=None):
    return {'id': k, 'what': f'make {k}', 'files': list(files), 'read': 'nothing', 'check': check or has(files[0], k)}


o = start('Cells', real={'x.txt': BIG, 'y.txt': BIG, 'z.txt': 'line\n'})
scout('TA', 'x.txt'), scout('TB', 'y.txt', 'z.txt')
w = item('whole-job')
ok('one cell holds the whole job; over 300 lines it divides, and an Opus does it', w['kind'] == 'division' and w['stage'] == 'divide' and w['model'] == 'opus', w)
text = g('take', who('whole-job'))[1]
ok('the finds of the scouts feed the first division', 'make x.txt' in text and 'about 1050 lines' in text, text)
c, o = done('whole-job', (), [cell('all', 'x.txt', 'y.txt', 'z.txt'), cell('rest', 'n.txt')], '--says', 'the base')
ok('a division that makes nothing smaller: refused', c == 1 and 'that is no division' in o, o)
c, o = done('whole-job', (), [cell('all', 'x.txt')], '--says', 'the base')
ok('a division into one: refused', c == 1 and '2 to 4' in o, o)
c, o = done('whole-job', (), [cell('p', 'x.txt', 'new.txt'), cell('q', 'y.txt')])
ok('a mother says in one line what her daughters stand on', c == 1 and '--says' in o, o)
c, o = done('whole-job', {'base.txt': 'base'}, [cell('p', 'x.txt', 'new.txt'), cell('q', 'y.txt')], '--says', 'the base is base.txt')
ok('nobody is left out: a file that no daughter was given goes to the lightest', c == 0 and [k for k in 'pq' if 'z.txt' in item(k)['wall']] and 'Nobody was given z.txt' in item('p')['what'] + item('q')['what'], o)
ok('a daughter over 300 lines divides again', item('p')['kind'] == item('q')['kind'] == 'division' and item('q')['model'] == 'sonnet', item('p'))
two = {'x.txt': 1.0, 'y.txt': 0.5}
ok('files that two daughters share count half for each', gate._lines_of(state(), two) == 750, gate._lines_of(state(), two))
change(lambda x: [x['items'][k].update(kind='cell', stage='build', small=True, model='haiku', next=[{'model': 'sonnet'}, {'model': 'opus'}]) for k in 'pq'])
c, o = done('p', {'x.txt': 'p', 'y.txt': 'mine now'}, None, '--says', 'p is in x.txt')
ok('through the wall: the work is dropped, and a stronger one starts anew', 'went through its wall' in o and not os.path.exists(TOP + '/new/x.txt') and not os.path.exists(TOP + '/new_work/p') and item('p')['model'] == 'sonnet', o)
c, o = done('p', {'x.txt': 'nothing'}, None, '--says', 'p is in x.txt')
ok('a cell whose check fails does not get in', "NOT IN: its check fails: x.txt lacks ['p']" in o and item('p')['model'] == 'opus' and not os.path.exists(TOP + '/new/x.txt'), o)
c, o = done('p', {'x.txt': 'p'}, None, '--says', 'p is in x.txt')
ok('one that passes is in', c == 0 and item('p')['holds'] and item('p')['held'] == 'opus' and item('p')['tries'] == 3, o)
text = g('take', who('q'))[1]
ok('a sister hears one line of her, and what they both stand on', 'BESIDE YOU, p: p is in x.txt' in text and 'the base is base.txt' in text, text)
ok('the mother sleeps while a daughter is at work', item('whole-job').get('holds') is None and 'whole-job-heal' not in state()['items'])
c, o = done('q', {'y.txt': 'q'}, None, '--says', 'q is in y.txt', keep=True)
write(TOP + '/new/x.txt', 'somebody broke it')
ok('all jobs are done and a check still runs: the round is not over', not gate._all_over(state()) and 'ROUND END REFUSED' in g('round', 'end')[1])
tries()
h = item('whole-job-heal')
ok('the last daughter is in and something is wrong: the mother is woken, and hears only the failure', "x.txt lacks ['p']" in h['what'] and 'y.txt' not in h['what'] and h['hand'] == item('whole-job')['by'], h)
done('whole-job-heal', {'base.txt': 'other'})
ok('still wrong: once more', item('whole-job')['woken'] == 2 and 'whole-job-heal-2' in state()['items'])
done('whole-job-heal-2', {'base.txt': 'third'})
ok('twice at most: then it is written down', item('whole-job')['holds'] is False and 'whole-job-heal-3' not in state()['items'] and item('whole-job')['open'], item('whole-job'))
all_tests('tests-1')
done('mend-1', {'x.txt': 'p again'})
ok('what is repaired at the end counts again', item('p')['holds'] and item('whole-job')['holds'], item('whole-job'))
all_tests('tests-2')
c, o = done('last-merge', (), None, '--tests', log())
ok('a round of cells comes to its end', c == 0 and 'ALL JOBS ARE JOINED' in g('crew')[1], o)

start('Cells', real={'x.txt': BIG, 'y.txt': BIG})
scout('TA', 'x.txt'), scout('TB', 'y.txt')
done('whole-job', (), [cell('p', 'x.txt'), cell('q', 'y.txt')], '--says', 'nothing')
change(lambda x: [x['items'][k].update(kind='cell', stage='build', small=True, model='haiku', next=[{'model': 'sonnet'}]) for k in 'pq'])
g('recheck', who('p'), 'p', has('x.txt', 'less'), '--why', 'it asks too much')
c, o = done('p', {'x.txt': 'less'}, None, '--says', 'x')
ok('a cell that says its check is wrong does not crash, and waits for the word of somebody else', c == 0 and item('p')['wait'] == 'p-judge', o)
g('done', who('p-judge'), 'p-judge', '--no', 'the check is right')
ok('no: the cell goes to a stronger one', item('p')['stage'] == 'build' and item('p')['model'] == 'sonnet' and 'does not agree' in g('take', who('p'))[1], item('p'))
c, o = done('p', {'x.txt': 'p'}, None, '--says', 'x')
done('q', {'y.txt': 'wrong'}, None, '--says', 'y')
done('q', {'y.txt': 'wrong'}, None, '--says', 'y')
ok('nobody could build it: the mother hears that', item('q')['stands'] is False and 'q (y.txt)' in item('whole-job-heal')['what'], item('whole-job-heal'))
gate._dump('box.json', {'s': [{'t': time.time(), 'answers': {'Cancel test in this round?': 'Yes'}}]})
c, o = g('cancel', 'test')
ok('cancelled as a whole: nothing grows any more', c == 0 and gate._all_over(state()) and not state()['tries'], o)

start('Cells')
scout('TA', 'a.txt'), scout('TB', 'b.txt')
ok('a job under 300 lines is one cell', item('whole-job')['kind'] == 'cell' and item('whole-job')['stage'] == 'build' and item('whole-job')['model'] == 'opus')
start('Molecules')
done('TA', rows=[{'id': 'TA1', 'what': 'x', 'files': ['a'], 'steps': 1, 'items': 1, 'screen': False}]), done('TB', rows=[])
ok('too small after all: nobody else is launched', state()['small']['n'] == 1 and 'TOO SMALL' in g('crew')[1] and 'base' not in state()['items'])

print('ALL OK' if not fails else f'{len(fails)} FAILED')
sys.exit(1 if fails else 0)
