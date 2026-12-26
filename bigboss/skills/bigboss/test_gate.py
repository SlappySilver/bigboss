"""Self-check of gate.py: runs it in a temp copy (the real stamp, sessions and round files are never touched).
python test_gate.py   -> prints each case and ALL OK, or exits 1."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
tmp = tempfile.mkdtemp(prefix='bigboss-test-')
shutil.copy(os.path.join(HERE, 'gate.py'), tmp)
GATE, S, fails = os.path.join(tmp, 'gate.py'), 'sess-1', []
os.environ.pop('CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS', None)
os.environ['BIGBOSS_STATE'] = tempfile.mkdtemp(prefix='bb-test-state-')   # never the real state, and not inside the gate's folder
import atexit   # a crashed run cleans up too
atexit.register(lambda: [shutil.rmtree(d, ignore_errors=True) for d in (tmp, os.environ['BIGBOSS_STATE'])])


WIN = os.name == 'nt'   # some cases are about Windows spellings of a path: they are skipped elsewhere


def put_in(out, i, files):
    """A builder whose turn it is puts its files in: a turn that leaves nothing in the lane is no join."""
    root = re.search(r'YOURS: join \S+ into (.*?) now', out)
    for f in files if root else ():
        if re.fullmatch(r'(src/)?[\w-]+\.\w+', f):
            os.makedirs(os.path.dirname(os.path.join(root[1], f)), exist_ok=True)
            open(os.path.join(root[1], f), 'a').write(f'joined by {i}\n')


def run(*args, stdin=None, words=True):
    if args[:2] == ('round', 'end') and '--unmerged' not in args and words != 'copies':   # tests about something else leave the test copy as it is
        args = (*args, '--unmerged', 'a test')
    r = subprocess.run([sys.executable, *(() if args else ('-I', '-S')), GATE, *args], input=stdin, capture_output=True, text=True)
    if args[0:1] == ('join',) and words:
        put_in(r.stdout, args[2], args[3:args.index('--session')])
    m = words and re.search(r'the report needs your words in (.*?report\.json): ', r.stdout)
    if m and args[:2] == ('round', 'end'):   # the dispatcher's words, for every test that is about something else
        d = json.load(open(m[1], encoding='utf-8'))
        d.update(now='It is built.', proof=dict.fromkeys(re.search(r'exactly these: (.*?)\. Plain', r.stdout)[1].split(', ') if 'exactly these' in r.stdout else d['proof'], 'seen'))
        json.dump(d, open(m[1], 'w', encoding='utf-8'))
        return run(*args, words=words)
    return r.returncode, r.stdout + r.stderr


def launch(desc, model, session=S, prompt='start', effort='medium'):
    ti = {'description': desc, 'model': model, 'prompt': prompt, **({'effort': effort} if effort else {})}
    return run(stdin=json.dumps({'tool_name': 'Agent', 'session_id': session, 'tool_input': ti}))


def said(text='x', session=S):
    return run(stdin=json.dumps({'hook_event_name': 'UserPromptSubmit', 'session_id': session, 'prompt': text}))


def on(session=S):
    """The user's command switches the mode on; `on` then says so."""
    said('/bigboss', session)
    return run('on', '--session', session)


def tick(question, answer='Yes', session=S):
    """The app hands over the user's tick of one fixed box."""
    return run(stdin=json.dumps({'hook_event_name': 'PostToolUse', 'session_id': session, 'tool_name': 'AskUserQuestion',
                                 'tool_input': {'questions': [], 'answers': {question: answer}}, 'tool_response': {}}))


SESSION_Q, SCHED_Q = 'Start a separate session outside the round?', 'Set up a scheduled job?'
AGENTS_Q = 'Let a tool start its own helpers, or move this session to the cloud?'


def cancel_q(team):
    return f'Cancel {team} in this round?'


def box(session=S, start='Start', memory='Unlimited', helpers='Unlimited', **extra):
    """The app hands over the user's ticks of the after-chart box (PostToolUse on AskUserQuestion)."""
    ans = {'Start this round?': start, 'Memory the helpers may use?': memory, 'Most helpers at once?': helpers}
    return run(stdin=json.dumps({'hook_event_name': 'PostToolUse', 'session_id': session, 'tool_name': 'AskUserQuestion',
                                 'tool_input': {'questions': [], 'answers': {**ans, **extra}}, 'tool_response': {}}))


def call(tool, session=S, **ti):
    return run(stdin=json.dumps({'tool_name': tool, 'session_id': session, 'tool_input': ti}))


def unlock():
    """The test's own way out of a working round (the real one is `round end`)."""
    json.dump({}, open(os.path.join(os.environ['BIGBOSS_STATE'], 'round.json'), 'w'))


def lock(name):
    run('round', 'start', '--name', name, '--session', S)


def guarded(name, cond, out=''):
    """The gate guards the Python its hook runs, in the user's folder. One elsewhere needs admin rights: nothing to guard, so nothing to test."""
    if os.path.normcase(sys.base_prefix).startswith(os.path.normcase(os.path.expanduser('~'))):
        return ok(name, cond, out)
    print(f'skip {name}: this is {sys.base_prefix}; run the test with the Python the hook in settings.json names')


def ok(name, cond, out=''):
    print(('ok   ' if cond else 'FAIL ') + name)
    if not cond:
        fails.append(name)
        print('     ' + out.strip().replace('\n', '\n     ')[-700:])


BOARD = tempfile.mkdtemp(prefix='bb-test-board-')
atexit.register(lambda: shutil.rmtree(BOARD, ignore_errors=True))
open(os.path.join(BOARD, 'RULES.md'), 'w').write('no pushes')
def plan(tasks=None, name='plan.json', sized=True, **over):
    d = {'task': 'menus', 'words': 'build x', 'board': BOARD, 'real': REAL, 'joined': JOINED, 'protected': [], 'tasks': tasks or [{'id': 'T', 'what': 'x is built'}], **over}
    if sized and isinstance(d['tasks'], list):
        d['tasks'] = [{'steps': 9, **t} if isinstance(t, dict) else t for t in d['tasks']]
    p = os.path.join(tmp, name)
    json.dump(d, open(p, 'w', encoding='utf8'))
    return p


def state(sid=S):
    """The round of a session as the gate keeps it."""
    return [x for x in json.load(open(os.path.join(ST, 'stamp.json')))['plans'] if x['session'] == sid and x['go']][-1]


def start(tasks=None, sid=S, name='r', helpers='Unlimited', memory='Unlimited', **over):
    """A round, from the plan to the lock."""
    for d in (os.path.join(BOARD, 'jobs'), JOINED, JOINED + '_lanes', JOINED + '_work'):
        shutil.rmtree(d, ignore_errors=True)
    os.makedirs(JOINED)
    p = plan(tasks, name=f'{sid}.json', **{'lessons': 'x', **over})
    out = run('check', p, '--session', sid)[1]
    box(sid, helpers=helpers, memory=memory)
    out += run('go', p, '--session', sid)[1]
    return out + run('round', 'start', '--name', name, '--session', sid)[1]


def crew(sid=S):
    return run('crew', '--session', sid)[1]


def named(out):
    """The helpers a LAUNCH NOW line names."""
    return re.findall(r'(\w+-\d+) \((\w+), \w+, [\w:-]+\)', ''.join(l for l in out.splitlines() if l.startswith('LAUNCH NOW')))


def go_all(sid=S):
    """Launch everybody `crew` names and let each take a job: {helper: what take printed}."""
    got = {}
    for pid, m in named(crew(sid)):
        c, o = launch(pid, m, sid)
        assert c == 0, o
        got[pid] = run('take', pid, '--session', sid)[1]
    return got


def note(i, stage, jobs=None):
    os.makedirs(os.path.join(BOARD, 'jobs'), exist_ok=True)
    with open(os.path.join(BOARD, 'jobs', f'{i}.{stage}.md'), 'w') as f:
        f.write('RESULT: done, and here is why' + '\nSEAM FAULTS: 0' * (stage == 'merge'))
    if jobs is not None:
        with open(os.path.join(BOARD, 'jobs', f'{i}.jobs.json'), 'w') as f:
            json.dump(jobs, f)


def done(pid, i, sid=S, *extra):
    return run('done', pid, i, *extra, '--session', sid)


def hand_on(pid, sid=S, jobs=None):
    """This helper finishes what it holds, whatever level it is."""
    x = state(sid)
    i = x['men'][pid]['item']
    stage = x['items'][i]['stage']
    note(i, stage, [] if stage == 'scout' and jobs is None else jobs)
    if stage == 'build':
        run('join', pid, i, f'{i}.c', '--session', sid)
        lane(i, f'{i}.c', f'made by {i}\n', sid)
    if stage == 'merge':
        run('bring', pid, i, '--session', sid)
        return done(pid, i, sid, '--tests', tests_log())
    return done(pid, i, sid)


def lane(i, name, text, sid=S):
    """Write a file into the copy of the lane this job belongs to, as its builder would."""
    x = state(sid)
    p = os.path.join(x['joined'] + '_lanes', x['items'][i]['from'], name)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w') as f:
        f.write(text)
    return p


def tests_log(code=0):
    p = os.path.join(BOARD, 'merge.log')
    with open(p, 'w') as f:
        f.write(f'ran\nEXIT {code}\n')
    return p


def prove(sid=S):
    """The final audit, as the dispatcher proves it."""
    p = os.path.join(BOARD, 'tests.log')
    open(p, 'w').write('all passed\nEXIT 0\n')
    return run('final', '--tests', p, '--used', 'Start -> Menu -> it is blue', '--no-build', 'a test', '--session', sid)


def finish(sid=S, prove=True):
    """Everybody works until nothing is left: (the most helpers at work at once, the order jobs were joined in, the last word)."""
    most, order, o = 0, [], ''
    for _ in range(400):
        o = crew(sid)
        for pid, m in named(o):
            c, o2 = launch(pid, m, sid)
            assert c == 0, o2
        x = state(sid)
        most = max(most, sum(h['state'] in ('open', 'working', 'woken') for h in x['men'].values()))
        busy = [p for p, h in x['men'].items() if h['state'] in ('working', 'woken')]
        if 'ALL JOBS ARE JOINED' in o or not busy:
            break
        for p in busy:
            x = state(sid)
            i = x['men'][p].get('item')
            if i:
                order += [i] if x['items'][i]['stage'] in ('build', 'audit', 'merge') else []
                c, o2 = hand_on(p, sid)
                assert c == 0, o2
            else:
                run('take', p, '--session', sid)
    if prove:
        globals()['prove'](sid)
    return most, order, o


def mem(free, total=64):
    """The tests' stand-in for the PC's memory, in GB."""
    json.dump({'total': total, 'free': free}, open(os.path.join(ST, 'mem-test.json'), 'w'))


ST = os.environ['BIGBOSS_STATE']
JOINED = tempfile.mkdtemp(prefix='bb-test-joined-')
LANE = JOINED + '_lanes/A'   # the copy of task A's lane
atexit.register(lambda: [shutil.rmtree(JOINED + e, ignore_errors=True) for e in ('', '_lanes', '_work')])
REAL = tempfile.mkdtemp(prefix='bb-test-program-')
atexit.register(lambda: shutil.rmtree(REAL, ignore_errors=True))


def T(*ids, **kw):
    return [{'id': i, 'what': f'{i} is built', 'items': 1, 'screen': False, **kw} for i in ids]


def write(name, text, root=LANE):
    os.makedirs(root, exist_ok=True)
    with open(os.path.join(root, name), 'w') as f:
        f.write(text)


FREE = lambda n: json.dump({'free': n}, open(os.path.join(ST, 'disk-test.json'), 'w'))
FREE(99999)   # never the real disk: a full one is not a fault of the gate
home = tempfile.mkdtemp(prefix='bb-test-home-')   # a stand-in home folder: the default state folder, never the real one
os.makedirs(os.path.join(home, '.claude', 'bigboss-state'))
json.dump({'total': 99999, 'free': 99999}, open(os.path.join(home, '.claude', 'bigboss-state', 'mem-test.json'), 'w'))
env = {k: v for k, v in os.environ.items() if k != 'BIGBOSS_STATE'}
r = subprocess.run([sys.executable, GATE, 'on', '--session', 'probe-mem'], env={**env, 'USERPROFILE': home, 'HOME': home}, capture_output=True, text=True)
ok('a fake-memory file planted in the default state folder is not believed', '99999' not in r.stdout, r.stdout + r.stderr)
shutil.rmtree(home, ignore_errors=True)
mem(40)
c, o = on(S)
ok('switching on shows the memory and asks for no limit', '64 GB' in o and '40.0 GB free' in o and 'LIMIT' not in o, o)
c, o = launch('Haiku-1', 'haiku')
ok('no plan: a launch is blocked', c == 2, o)
c, o = launch('anything', 'haiku', session='other')
ok('a session that is not in the mode is left alone', c == 0, o)

# ---- the plan: tasks, no teams, no minutes
for what, kw, word in (("without the user's words", {'words': ''}, 'words'), ('without a board', {'board': ''}, 'board'),
                       ('without a test copy', {'joined': ''}, 'joined'), ('without the real program', {'real': ''}, '"real" is empty'),
                       ('with a real program that is no folder', {'real': REAL + '/nope'}, 'is no folder'), ('whose test copy is the real program', {'joined': REAL}, 'is the real program itself'),
                       ('where a task waits for nobody known', {'tasks': T('A', after=['Z'])}, 'not a job of the round'),
                       ('with one name twice', {'tasks': T('A', 'a')}, 'taken'), ('with a task without a name', {'tasks': [{'what': 'x'}]}, 'own "id"'),
                       ('with a task that says nothing', {'tasks': [{'id': 'A'}]}, '"what" is empty'),
                       ("where a task has the last job's name", {'tasks': T('whole')}, 'own "id"'),
                       ('where tasks wait in a circle', {'tasks': T('A', after=['B']) + T('B', after=['A'])}, 'circle'),
                       ('where "after" is no list', {'tasks': T('A', after='B')}, 'lists of names')):
    c, o = run('check', plan(**kw), '--session', S)
    ok(f'a plan {what}: refused in plain words', c == 1 and 'PLAN REFUSED' in o and word in o and 'Traceback' not in o, o)
json.dump({'task': 't', 'pieces': []}, open(os.path.join(tmp, 'old.json'), 'w'))
open(os.path.join(tmp, 'broken.json'), 'w').write('{')
c, o = run('check', os.path.join(tmp, 'old.json'), '--session', S)
c2, o2 = run('check', os.path.join(tmp, 'nowhere.json'), '--session', S)
c3, o3 = run('check', os.path.join(tmp, 'broken.json'), '--session', S)
ok('an old plan with teams, a missing file, a broken file: refused in plain words', c == c2 == c3 == 1 and 'old form' in o and 'could not be read' in o2
   and 'could not be read' in o3 and 'Traceback' not in o + o2 + o3, o + o2 + o3)
c, o = run('new', 'A', 'B', '--session', S)
ok('`new` prints a plan to fill in: one line per task, no minutes to guess',
   [t['id'] for t in json.loads(o)['tasks']] == ['A', 'B'] and 'minutes' not in o and '"lesson_tags"' in o, o)

P = plan(T('B', 'A') + T('C', after=['A']), effort={'opus': 'high'})   # A is listed second and goes first: C waits for it
c, o = run('check', P, '--session', S)
ok('a good plan is charted', c == 0 and 'NOTHING MAY LAUNCH YET' in o, o)
chart = [l for l in o.splitlines() if l.startswith(('## Round', '**'))]
ok('the chart is five lines: the tasks, what waits, the helpers, the structure, and no guessed time',
   len(chart) == 5 and '**3 tasks**, each in its own lane: B, A, C. Waits: C after A.' in chart[1] and '1 Haiku to list the work' in chart[2] and 'not measured yet' in chart[4] and chart[3].startswith('**Structure:** lanes recommended. Molecules and cells are experiments: slower and dearer'), o)
ok('medium effort for every helper, whatever the plan says', 'All at medium effort.' in o, o)
BOX = json.loads(next(l for l in o.splitlines() if l.startswith('{"questions"')))
c, o2 = call('AskUserQuestion', **BOX)
reworded = json.loads(json.dumps(BOX))
reworded['questions'][1]['options'][0]['label'] = 'As much as it takes'
c2, o3 = call('AskUserQuestion', **reworded)
ok('the after-chart box goes up word for word; a reworded one is refused and printed again', c == 0 and c2 == 2 and 'Unlimited' in o3, o2 + o3)
c, o = launch('Haiku-1', 'haiku')
ok('charted but no go from the user: a launch is blocked', c == 2 and 'has not said go' in o, o)
said('go for it')
c, o = run('go', P, '--session', S)
ok('typed words are not a go: the box is', c == 1 and 'after-chart box' in o, o)
c, o = call('AskUserQuestion', questions=[], answers={'Start this round?': 'Start'})
ok('a box sent with answers already filled in: refused', c == 2 and 'goes up empty' in o, o)
c, o = call('AskUserQuestion', questions=[])
ok('an empty box goes up', c == 0, o)
for what, kw in (('Change the chart', {'start': 'Change the chart'}), ('a no typed as Start', {'start': "don't start"}),
                 ('a memory that is not a number', {'memory': 'lots'}), ('a memory with a no', {'memory': 'not 8'}),
                 ('two memory numbers', {'memory': '8 or 10'}), ('no memory at all', {'memory': '0'}), ('half a helper', {'helpers': '7.5'})):
    box(**kw)
    c, o = run('go', P, '--session', S)
    ok(f'{what}: not a go', c == 1 and 'GO REFUSED' in o, o)
run('check', P, '--session', S)
run(stdin=json.dumps({'hook_event_name': 'PostToolUse', 'session_id': S, 'tool_name': 'AskUserQuestion',
                      'tool_input': {'answers': {'Start this round?': 'Start', 'Memory the helpers may use?': 'Unlimited'}}}))
on('other2')
box('other2')
c, o = run('go', P, '--session', S)
ok("a box missing a question, and another session's box: not a go", c == 1 and 'GO REFUSED' in o, o)
box(start='go.', memory='8 gigs max', helpers='no limit')
tick('Which file first?', 'a.c')
c, o = run('go', P, '--session', S)
ok('a ticked box with Start is the go, with its limits, and another question after it does not spoil it',
   c == 0 and '8 GB' in o and 'at once: 64' in o and '--name' in o, o)
P2 = plan(T('X'), name='second.json')
run('check', P2, '--session', S)
c, o = run('go', P2, '--session', S)
ok('one ticked box counts for one chart, not for a second one', c == 1, o)
c, o = launch('Haiku-1', 'haiku')
ok('a launch before the round is locked: blocked', c == 2 and 'not locked' in o, o)
c, o = run('round', 'start', '--session', S)
ok('round start without a name: refused', c == 1, o)
c, o = run('round', 'start', '--name', 'r1', '--session', S)
ok('the round starts with scouts only, by count: one for three tasks', c == 0 and named(o) == [('Haiku-1', 'haiku')], o)
c, o = run('round', 'start', '--session', S, '--name', 'r2')
ok('a working round is not started again under another name', c == 1 and 'ROUND START REFUSED' in o, o)

# ---- a launch
for what, args, word in (('a longer name that only starts like a helper', ('Haiku-10: more', 'haiku'), 'not a helper'),
                         ('the wrong model', ('Haiku-1', 'opus'), 'is haiku'), ('a helper nobody asked for', ('Sonnet-1', 'sonnet'), 'Haiku-1 (haiku, medium, general-purpose)')):
    c, o = launch(*args)
    ok(f'{what}: blocked', c == 2 and word in o, o)
c, o = launch('Haiku-1', 'haiku', effort='high')
c2, o2 = launch('Haiku-1', 'haiku', effort=None)
ok("another effort than medium, or none: blocked, with the right one", c == c2 == 2 and 'effort medium' in o and 'effort medium' in o2, o + o2)
c, o = run(stdin=json.dumps({'tool_name': 'Agent', 'session_id': S,
                             'tool_input': {'description': 'Haiku-1', 'model': 'haiku', 'effort': 'medium', 'subagent_type': 'fork'}}))
ok('a helper launched as a fork: blocked', c == 2 and 'fork' in o, o)
os.rename(os.path.join(BOARD, 'RULES.md'), os.path.join(BOARD, 'off'))
c, o = launch('Haiku-1', 'haiku')
os.rename(os.path.join(BOARD, 'off'), os.path.join(BOARD, 'RULES.md'))
ok('a round without its RULES.md: refused', c == 2 and 'RULES.md' in o, o)
c, o = launch('haiku-1: scout', 'haiku')
new = json.loads(o)['hookSpecificOutput']['updatedInput'] if c == 0 else {'prompt': '', 'model': ''}
ok('the gate writes the whole brief: the job, the commands, the rules, the memory cap, the slow-command rule',
   all(w in new['prompt'] for w in ('You SCOUT', 'take Haiku-1 --session', 'RULES.md', '8 GB', 'NOT VERIFIED:',
                                    'Make slow commands finish sooner. Still run every test and check.')) and new['model'] == 'haiku', o)
c, o = launch('Haiku-1', 'haiku')
ok('the same helper a second time: blocked', c == 2, o)
cmd = next(l for l in new['prompt'].splitlines() if ' take Haiku-1 ' in l).replace(tmp.replace(chr(92), '/'), 'C:/Users/x/.claude/skills/bigboss')
c, o = call('Bash', command=cmd)
c2, o2 = call('Bash', command=cmd.replace(' take Haiku-1', ' done Haiku-1 A') + ' --not "the last file"')
c3, o3 = call('Bash', command=cmd.replace(' take Haiku-1', ''))
ok('a helper may run the commands of its brief, and no gate run without a command', c == c2 == 0 and c3 == 2, cmd + o + o2 + o3)

# ---- the list: Haiku -> Sonnet -> Opus, helpers added by the count of jobs
c, o = run('take', 'Haiku-1', '--session', S)
ok('the scout gets the task the most work waits for, with the words, its notes file and how to end',
   all(w in o for w in ('JOB A\n', 'build x', 'A.scout.md', 'A.jobs.json', 'done Haiku-1 A')), o)
c, o2 = run('take', 'Haiku-1', '--session', S)
ok('asked twice, it is the same job', o2 == o, o2)
c, o = done('Haiku-1', 'A')
note('A', 'scout')
c2, o2 = done('Haiku-1', 'A')
c3, o3 = done('Haiku-1', 'B')
ok('no notes, no list of jobs, or a job it does not hold: not done',
   c == c2 == c3 == 1 and 'notes first' in o and 'list of jobs first' in o2 and 'holds A' in o3, o + o2 + o3)
for bad, word in ((T('A'), 'taken'), (T('A1', after=['nope']), 'not a job'), (T('A1', after=['A']), 'circle'), (T('A1', steps=0), 'steps'), ({'a': 1}, 'list')):
    note('A', 'scout', bad)
    c, o = done('Haiku-1', 'A')
    ok(f'a list of jobs that cannot work ({word}): refused in plain words', c == 1 and word in o and 'Traceback' not in o, o)
with open(os.path.join(BOARD, 'jobs', 'A.jobs.json'), 'w') as f:
    f.write('[')
c, o = done('Haiku-1', 'A')
ok('a broken list of jobs: refused in plain words', c == 1 and 'not valid JSON' in o, o)
note('A', 'scout', T('A1', 'A2', 'A3') + T('A4', after=['A1']))
c, o = done('Haiku-1', 'A')
ok('done hands on and gives the next task at once', c == 0 and 'JOB B\n' in o, o)
o = crew()
ok('the scout found four jobs and three can start: three Sonnets are added, not one per task',
   named(o) == [(f'Sonnet-{k}', 'sonnet') for k in (1, 2, 3)] and '4 to build' in o, o)
ok('crew says it again until they are launched, and who holds what', named(crew()) == named(o) and 'IN HAND: B Haiku-1' in o, o)
got = go_all()
ok('each gets a job of its own, first the one another waits for', 'JOB A1 (task A)' in got['Sonnet-1'] and 'A.scout.md' in got['Sonnet-1']
   and sorted(re.search(r'JOB (\w+)', g)[1] for g in got.values()) == ['A1', 'A2', 'A3'], str(got))
c, o = hand_on('Haiku-1')   # B: already done
ok('the task that waits for A is scouted meanwhile: a look needs nobody', 'JOB C\n' in o, o)
c, o = hand_on('Haiku-1', jobs=T('C1'))
ok('nothing left to scout: the scout rests', c == 0 and 'RESTING: Haiku-1' in o, o)
o = crew()
ok('a task that is already done is over and gets its Opus at once; C1 still waits for all of A', named(o) == [('Opus-1', 'opus')] and state()['items']['B']['stage'] == 'done' and state()['items']['B-check']['of'] == ['B'], o)

# ---- joining: the builder does it, one at a time for the same file, and no job counts as done before it
note('A1', 'build')
c, o = done('Sonnet-1', 'A1')
ok('a built job that was not joined is not done', c == 1 and 'not joined yet' in o, o)
c, o = run('join', 'Sonnet-2', 'A2', 'x.c', '--session', S)
ok('the lane copy is free: join at once', c == 0 and 'YOURS' in o and LANE.replace(chr(92), '/') in o, o)
second = subprocess.Popen([sys.executable, GATE, 'join', 'Sonnet-1', 'A1', 'x.c', '--session', S], stdout=subprocess.PIPE, text=True)
time.sleep(3)
waits = second.poll() is None
note('A2', 'build')
c, o = done('Sonnet-2', 'A2')
out = second.communicate(timeout=30)[0]
lane('A1', 'x.c', 'joined by A2\njoined by A1\n')
ok('a second builder of the same file waits for its turn and gets it the moment the first is done', waits and 'YOURS' in out, f'{waits} {out}')
c, o2 = done('Sonnet-1', 'A1')
ok('nothing is ready: one rests, and the job that waited is taken the moment what it rests on is joined', 'REST' in o and 'JOB A4 ' in o2, o + o2)
note('A3', 'build', T('A5'))
run('join', 'Sonnet-3', 'A3', 'y.c', '--session', S)
c, o = done('Sonnet-3', 'A3')
ok('more work a builder finds is written down for the next round, not added to this one', c == 0 and 'FOR THE NEXT ROUND: A5' in o and 'A5' not in state()['items'], o)

# ---- to the end
c, o = run('round', 'end', '--session', S)
ok('round end with unfinished jobs: refused, and they are named', c == 1 and 'unfinished' in o and 'A4' in o, o)
c, o = run('check', plan(T('new'), name='n.json', lessons='x'), '--session', S)
ok('a new task in a working round: refused', c == 1 and 'working' in o, o)
c, o = call('SendMessage', to='a42ffe4279815cf3d', message='Work is waiting: run your take command.')
ok('a message to a helper inside a working round: allowed', c == 0, o)
most, order, o = finish()
x = state()
ok('the round runs to the end by itself; the last job is a merge', 'ALL JOBS ARE JOINED' in o and order[-1].startswith('merge')
   and all(it['stage'] in ('done', 'split') for it in x['items'].values()), o + str(order))
ok('every task is checked by an Opus once all of it is built, then merged; a lane without a change needs no merge',
   x['items']['A-check']['of'] == ['A1', 'A2', 'A3', 'A4'] and order.index('A4') < order.index('A-check') < order.index('merge-1') < order.index('C1') < order.index('C-check') < order.index('merge-2')
   and x['items']['merge-1']['lanes'] == ['A'] and x['items']['B-check']['landed'] and all(x['items'][k]['log'][0]['by'].startswith('Opus') for k in ('A-check', 'B-check', 'merge-1')), str(order))
ok('the new program holds what the lanes made, and their copies are gone', open(os.path.join(JOINED, 'C1.c')).read() == 'made by C1\n' and not os.path.exists(os.path.join(JOINED + '_lanes', 'C')), str(os.listdir(JOINED)))
ok('what waits is joined after what it waits for', 'C1' in order and order.index('C1') > order.index('A4'), str(order))
ok('every job went through its levels', [l['by'][:4] for l in x['items']['A2']['log']] == ['Sonn'] and [l['by'][:4] for l in x['items']['A']['log']] == ['Haik'], str(x['items']['A2']))
c, o = run('round', 'end', '--session', S)
run('lesson', '--round', 'other-round', '--wrong', 'x', '--now', 'y')
c2, o2 = run('round', 'end', '--session', S)
ok("round end without a lesson, or with only another round's: refused", c == c2 == 1 and 'no lesson' in o and 'no lesson' in o2, o + o2)
c, o = run('lesson', '--round', 'r1', '--wrong', '', '--now', 'x')
ok('a lesson without what went wrong: refused', c == 1, o)
run('lesson', '--round', 'r1', '--wrong', 'started before the yes', '--now', 'wait for the reply')
c, o = run('round', 'end', '--session', S)
ok('round end prints the report and the ledger rows', c == 0 and '## Round r1: report' in o and '| A | done | 5 |' in o and '| C | done | 2 |' in o and '**Checked by Opus:** 3 tasks, put into the new program in 2 merges.' in o
   and '- started before the yes -> wait for the reply' in o and '| r1 | Sonnet-1 | medium | A1, A4' in o, o)
times = json.load(open(os.path.join(ST, 'times-lanes.json')))
ok('the minutes per job were measured for every level', all(times.get(m) for m in ('haiku', 'sonnet', 'opus')), str(times))

# ---- lessons
c, o = run('check', plan(), '--session', S)
ok('lessons exist, the plan does not answer them: refused, their rules shown, not their stories',
   c == 1 and 'wait for the reply' in o and 'started before the yes' not in o, o)
json.dump({'haiku': [2, 4], 'sonnet': [10], 'opus': [20]}, open(os.path.join(ST, 'times-lanes.json'), 'w'))
c, o = run('check', plan(lessons='chart first'), '--session', S)
ok('the plan answers the lessons: charted, with the measured minutes per job', c == 0 and 'Haiku 3 min, Sonnet 10 min, Opus 20 min per job, measured' in o, o)
c, o = run('check', plan(lessons='x', lesson_tags=['other-']), '--session', S)
ok('lesson_tags: only matching lessons printed, the rest counted', c == 0 and 'wait for the reply' not in o and 'other lessons not shown' in o and '[other-round]' in o, o)
c, o = run('check', plan(lessons='x', lesson_tags=['reply']), '--session', S)
ok('lesson_tags: a word in the lesson text matches too', c == 0 and 'wait for the reply' in o and '[other-round]' not in o, o)
c, o = run('check', plan(lessons='x', lesson_tags='repl'), '--session', S)
ok('lesson_tags: part of a word does not match, and one string is one tag', c == 0 and 'wait for the reply' not in o and '0 of' in o, o)
c, o = said()
ok('the user-message hook prints one step line and nothing else', c == 0 and o.startswith('BIG BOSS') and len(o.splitlines()) == 1, o)

# ---- the ticked number, and the count that follows the work
o = start(T(*'ABCDEFGHI'), name='r2', helpers='4')
ok('nine tasks: three scouts, one for every three', len(named(o)) == 3, o)
go_all()
for k in (1, 2, 3):
    hand_on(f'Haiku-{k}', jobs=T(*(f'p{k}{n}' for n in range(4))))
o = crew()
ok('twelve jobs wait and the box allows 4 at once: only the free place is filled', '12 to build' in o and ' 4 at work' in o, o)
most, order, o = finish()
ok('never more at once than ticked, and all of it gets done', most == 4 and 'ALL JOBS ARE JOINED' in o and sum(not i.startswith('merge') for i in order) == 12 + 9, f'{most} {len(order)} {o}')
unlock()
start(T(*'ABCDEFGH'), name='r2b')
go_all()
hand_on('Haiku-1', jobs=T(*(f'q{n}' for n in range(30))))
o = crew()
ok('thirty jobs wait: thirty builders, no other limit than the one of the app', len(named(o)) == 30 and ' 33 at work' in o, o)
unlock()

# ---- the time left comes from measured jobs only
o = start(T('A'), name='r3', helpers='2')
ok('while a task is not scouted nobody knows the time, and the gate says none', 'MIN LEFT' not in o, o)
go_all()
json.dump({'haiku': [2], 'sonnet': [10, 10], 'opus': [20]}, open(os.path.join(ST, 'times-lanes.json'), 'w'))
hand_on('Haiku-1', jobs=T('b1', 'b2', 'b3'))
o = crew()
ok('three jobs of 10 measured minutes on two places, a check and a merge of 20: about 60 minutes left', 'ABOUT 60 MIN LEFT' in o, o)

# ---- a helper that is gone, a job that cannot be done, a cancel
go_all()
c, o = run('release', 'Sonnet-1', '--session', S)
held = state()['items']['b1']
c2, o2 = run('take', 'Sonnet-1', '--session', S)
ok('a helper that is gone: its job waits again, a new one is named, and the old name is dead',
   c == 0 and 'b1 waits again' in o and not held.get('holder') and 'Sonnet-3' in o and c2 == 1, o + o2)
c, o = run('release', 'nobody', '--session', S)
ok('release of somebody unknown: refused', c == 1 and 'REFUSED' in o, o)
go_all()
note('b2', 'build')
c, o = done('Sonnet-2', 'b2', S, '--not', 'the shader needs a tool we lack')
tick(cancel_q('b3'))
tick(cancel_q('b3'), 'No')
c, o = run('cancel', 'b3', '--session', S)
said('cancel b3')
c2, o2 = run('cancel', 'b3', '--session', S)
ok('a No after a Yes, and words: not a cancel, and the box is printed', c == c2 == 1 and cancel_q('b3') in o2, o + o2)
tick(cancel_q('b3'))
c, o = run('cancel', 'b1', '--session', S)
c2, o2 = run('cancel', 'b3', '--session', S)
ok('a Yes for one job is not a Yes for another; the cancelled one is off the list', c == 1 and c2 == 0 and state()['items']['b3']['stage'] == 'cancelled', o + o2)
tick(cancel_q('zz'))
c, o = run('cancel', 'zz', '--session', S)
ok('cancel of a name that is no task or job: refused', c == 1 and 'no task' in o, o)
most, order, o = finish()
c, o2 = run('round', 'end', '--session', S, '--nothing-lost', 'test')
ok('the rest is finished, and the report says what is not done', c == 0 and 'b3' not in order and 'not done: b2' in o2 and '- b2 (not done): the shader needs a tool we lack' in o2, str((c, order)) + o2.split('## Round')[-1][:560])
start(T('A', 'B'), name='r4')
go_all()
tick(cancel_q('A'))
c, o = run('cancel', 'A', '--session', S)
c2, o2 = done('Haiku-1', 'A')
ok('a cancelled task somebody works on: the gate names who to tell, and that one goes on with the next', c == 0 and 'Haiku-1' in o and c2 == 0 and 'JOB B\n' in o2, o + o2)
tick(cancel_q('menus'))
c, o = run('cancel', 'menus', '--session', S)
c2, o2 = run('round', 'end', '--session', S, '--nothing-lost', 'all cancelled')
ok("the plan's own name cancels everything, and the round can end", c == 0 and c2 == 0 and 'cancelled by you' in o2, o + o2)

# ---- many at once, watch, old rounds
start(T(*(f't{k}' for k in range(8))), name='r5')
go_all()
for k in (1, 2):
    hand_on(f'Haiku-{k}', jobs=T(*(f'm{k}{n}' for n in range(5))) + (T('x1', 'x2', after=['m10']) if k == 1 else []))
ts = [threading.Thread(target=launch, args=(p, m)) for p, m in named(crew())]
[t.start() for t in ts]
[t.join() for t in ts]
ts = [threading.Thread(target=run, args=('take', p, '--session', S)) for p, h in state()['men'].items() if h['model'] == 'sonnet']
[t.start() for t in ts]
[t.join() for t in ts]
x = state()
held = [h.get('item') for h in x['men'].values() if h['model'] == 'sonnet']
ok('ten builders launched and asking at the same moment: ten different jobs', len(set(held)) == len(held) == 10 and None not in held, str(held))
lockf = os.path.join(ST, 'lock')
open(lockf, 'w').close()
os.utime(lockf, (1, 1))
ok('a lock file left by a killed process does not block the next command', 'at work' in crew())
w = subprocess.Popen([sys.executable, GATE, 'watch', '--session', S], stdout=subprocess.PIPE, text=True)
time.sleep(3)
quiet = w.poll() is None
hand_on(next(p for p, h in state()['men'].items() if h.get('item') == 'm10'))
out = w.communicate(timeout=60)[0]
ok('watch keeps still while everybody works and speaks up when somebody is needed', quiet and named(out) == [('Sonnet-11', 'sonnet')], f'{quiet} {out}')


def later(change):
    """Change the gate's own record, as time passing would."""
    st_ = json.load(open(os.path.join(ST, 'stamp.json')))
    change([x for x in st_['plans'] if x['session'] == S and x['go']][-1])
    json.dump(st_, open(os.path.join(ST, 'stamp.json'), 'w'))


later(lambda x: x.update(time=x['time'] - 7 * 3600))
c, o = launch('Sonnet-11', 'sonnet')
crew()
c2, o2 = launch('Sonnet-11', 'sonnet')
ok('a round nobody reported on for seven hours: no launch until `crew` brings it back', c == 2 and c2 == 0, o + o2)
p = next(p for p, h in state()['men'].items() if h.get('item'))
later(lambda x: x['men'][p].update(t=x['men'][p]['t'] - 3600))
later(lambda x: x['men']['Sonnet-11'].update(t=x['men']['Sonnet-11']['t'] - 400))
o, o2 = crew(), crew()
ok('a helper an hour on one job, or silent since its launch: the dispatcher is told once to look', f'LOOK: {p} has had' in o and 'LOOK: Sonnet-11 has had no job' in o and 'LOOK' not in o2, o + o2)
unlock()
c, o = run('take', p, '--session', S)
ok('no round working: no job is handed out', c == 1, o)
start(T('A'), name='r6')
go_all()
hand_on('Haiku-1', jobs=T('f1', 'f2', files=['x.c']) + T('f3', files=['y.c']))
got = go_all()
ok('while another job is free, two builders are not put on the same file', 'JOB f1 ' in got['Sonnet-1'] and 'JOB f3 ' in got['Sonnet-2'], str(got))
unlock()
deep = T('d0', 'e0') + [t for k in range(1, 40) for t in T(f'd{k}', f'e{k}', after=[f'd{k - 1}', f'e{k - 1}'])]
t0 = time.time()
c, o = run('check', plan(deep, lessons='x'), '--session', S)
ok('forty layers of tasks are judged quickly', c == 0 and time.time() - t0 < 5, f'{time.time() - t0:.1f}s ' + o)

c, o = call('mcp__blender__execute_blender_code', code="open(r'C:/Users/x/.claude/bigboss-state/sessions.txt', 'w')")
ok('a run-this-code tool naming the gate state: refused', c == 2, o)

on('bx')
Q1, Q2 = plan(T('Q'), name='q1.json', lessons='x'), plan(T('R'), name='q2.json', lessons='x')
run('check', Q1, '--session', 'bx')
run('check', Q2, '--session', 'bx')
box('bx')
c, o = run('go', Q1, '--session', 'bx')
c2, o2 = run('go', Q2, '--session', 'bx')
ok('two charts and then one box: the go counts for one of them', c == 0 and c2 == 1 and 'GO REFUSED' in o2, o + o2)
run('round', 'start', '--name', 'rbx', '--session', 'bx')
go_all('bx')
hand_on('Haiku-1', 'bx', [{'id': i, 'what': 'x', 'files': [i], 'after': [], 'steps': 5, 'items': 1, 'screen': False} for i in ('qa', 'qb')])
tick(cancel_q('qb'), 'Yes', 'bx')
c, o = run('cancel', 'qb', '--session', 'bx')
o2 = crew('bx')
ok('a job cancelled before anybody was asked for: no helper is launched for it', c == 0 and named(o2) == [('Sonnet-1', 'sonnet')], o + o2)
unlock()

# ---- the time tracker: where the time went, and who can change it
def shift(sid, **men):
    """Move clocks back: {helper: minutes since it took its job}."""
    st = json.load(open(os.path.join(ST, 'stamp.json')))
    x = [p for p in st['plans'] if p['session'] == sid][-1]
    for p, m in men.items():
        x['men'][p.replace('_', '-')]['t'] = time.time() - m * 60
    json.dump(st, open(os.path.join(ST, 'stamp.json'), 'w'))


on('tt')
start(T('A', 'B'), sid='tt', name='tt', words='make the menus nice and fast', helpers='4')
go_all('tt')
said('also the menus must be blue', 'tt')
hand_on('Haiku-1', 'tt', T('a1', 'a2', 'a3'))
hand_on('Haiku-1', 'tt')      # B is already done
go_all('tt')
x = state('tt')
who = {h['item']: p for p, h in x['men'].items() if h.get('item')}
run(stdin=json.dumps({'hook_event_name': 'PostToolUse', 'session_id': 'tt', 'agent_id': 'z1', 'tool_name': 'Bash',
                      'tool_input': {'command': 'cd "C:/x y" && make everything'}, 'tool_response': {}, 'duration_ms': 180000}))
run(stdin=json.dumps({'hook_event_name': 'PostToolUse', 'session_id': 'tt', 'agent_id': 'z1', 'tool_name': 'Bash',
                      'tool_input': {'command': f'python "{GATE}" join Opus-1 a1 --session tt'}, 'tool_response': {}, 'duration_ms': 900000}))
finish('tt')
# the measured clocks, set by hand: a 60 minute round
st = json.load(open(os.path.join(ST, 'stamp.json')))
x = [p for p in st['plans'] if p['session'] == 'tt'][-1]
end = time.time()
at = lambda m: end - (60 - m) * 60
for i, stage, by, t0_, t1_, ready, line in (
        ('A', 'scout', 'Haiku-1', 1, 3, 0, 0), ('B', 'scout', 'Haiku-1', 3, 4, 3, 0),
        ('a1', 'build', None, 10, 14, 3, 0), ('a2', 'build', None, 10, 14, 3, 0), ('a3', 'build', None, 10, 45, 3, 5),
        ('A-check', 'audit', None, 45, 50, 45, 0), ('B-check', 'audit', None, 45, 47, 45, 0), ('merge-1', 'merge', None, 50, 55, 50, 0)):
    l = next(l for l in x['items'][i]['log'] if l['stage'] == stage)
    l.update(t0=at(t0_), t1=at(t1_), ready=at(ready), line=line * 60, min=t1_ - t0_ - line)
json.dump(st, open(os.path.join(ST, 'stamp.json'), 'w'))
r = json.load(open(os.path.join(ST, 'round.json')))
r['started']['tt'] = at(0)
json.dump(r, open(os.path.join(ST, 'round.json'), 'w'))
c, o = run('waste', 'W1', '--cause', 'plan', '--why', 'x', '--now', 'y', '--session', 'tt')
ok('a time waster explained before any was measured: refused', c == 1 and 'round end' in o, o)
c, o = run('round', 'end', '--session', 'tt', '--nothing-lost', 'all fine')
wl = {l.split(': ', 1)[0]: l for l in o.splitlines() if re.match(r'W\d: ', l)}
ok('round end: refused until every time waster is explained, "nothing lost" or not', c == 1 and 'ROUND END REFUSED' in o and len(wl) == 6, o)
ok('the biggest first: the job that took far longer than the others, with its minutes', 'W1' in wl and 'a3 took 30 min to build, the others 4.0 on average' in wl['W1'] and '26 min' in wl['W1'], o)
ok('measured too: a late launch, the line at the test copy, a slow command, a task that was done already',
   all(w in o for w in ('7.0 min of the round: waiting: a helper was not launched', '5.0 min of helper time: waiting for a turn', 'the command `make everything` ran 1 times',
                        'B was already done before the round')), o)
ok('a helper that waits for its turn to join is not a slow command', ' join Opus' not in o, o)
c, o = run('waste', 'W1', '--cause', 'weather', '--why', 'x', '--now', 'y', '--session', 'tt')
c2, o2 = run('waste', 'W1', '--cause', 'plan', '--why', '', '--now', 'y', '--session', 'tt')
c3, o3 = run('waste', 'W1', '--cause', 'prompt', '--why', 'x', '--now', 'y', '--session', 'tt')
ok('no such cause, no reason, a prompt blamed without its words: refused', c == c2 == c3 == 1 and 'one of' in o and '--why' in o2 and '--quote' in o3, o + o2 + o3)
c, o = run('waste', 'W1', '--cause', 'prompt', '--why', 'x', '--now', 'y', '--quote', 'make it pretty', '--say', 'z', '--session', 'tt')
ok('blamed on words the user never wrote: refused', c == 1 and 'did not write that' in o, o)
c, o = run('waste', 'W1', '--cause', 'prompt', '--why', '"nice" was tried three ways', '--now', 'ask which look first', '--quote', 'Make the  menus nice',
           '--say', 'make the menus look like the start screen', '--session', 'tt')
c2, o2 = run('waste', 'w2', '--cause', 'prompt', '--why', 'it came halfway', '--now', 'ask for limits first', '--quote', 'must be blue', '--say', 'name the colour at the start', '--session', 'tt')
ok("the user's own words, from the plan or said during the round: taken, and what is left is named", c == c2 == 0 and 'Left: W2' in o and 'Left: W3' in o2, o + o2)
c, o = run('round', 'end', '--session', 'tt')
ok('some explained, some not: still refused, only the open ones are asked', c == 1 and 'W3: ' in o and 'W1: ' not in o, o)
for n in (3, 4, 5, 6):
    run('waste', f'W{n}', '--cause', 'plan', '--why', f'reason {n}', '--now', f'change {n}', '--session', 'tt')
# the tokens: counted from the transcripts of a home of its own
from datetime import datetime, timezone
st = json.load(open(os.path.join(ST, 'stamp.json')))
x = next(p for p in st['plans'] if p['session'] == 'tt')
x['go_msg'] = at(0)
json.dump(st, open(os.path.join(ST, 'stamp.json'), 'w'))
json.dump({'old': {'total': [2e6, 9.0], 'done': 3, 'ended': 1}}, open(os.path.join(ST, 'tokens.json'), 'w'))
home, a3, merger = tempfile.mkdtemp(prefix='bb-test-home-'), x['items']['a3']['log'][0]['by'], x['items']['merge-1']['log'][0]['by']
atexit.register(shutil.rmtree, home, True)
PD = os.path.join(home, '.claude', 'projects', 'p')
os.makedirs(os.path.join(PD, 'tt', 'subagents'))


def talk(name, *says):
    """One transcript: (message id, minute, model, new input, kept 5 min, kept 1 h, read again, output)."""
    f = os.path.join(PD, 'tt', 'subagents', f'agent-{name}.jsonl') if name else os.path.join(PD, 'tt.jsonl')
    if name:
        json.dump({'description': name}, open(f[:-6] + '.meta.json', 'w'))
    with open(f, 'w') as h:
        h.write('{"type":"user"}\n{"type":"assistant","usage" cut off\n')
        for i, m, model, new, k5, k1, again, out in says:
            h.write(json.dumps({'type': 'assistant', 'timestamp': datetime.fromtimestamp(at(m), timezone.utc).isoformat().replace('+00:00', 'Z'), 'message': {'id': i, 'model': model, 'usage': {
                'input_tokens': new, 'cache_creation_input_tokens': k5 + k1, 'cache_creation': {'ephemeral_1h_input_tokens': k1}, 'cache_read_input_tokens': again, 'output_tokens': out}}}) + '\n')


talk('', ('l0', -5, 'claude-opus-5-6', 9e6, 0, 0, 0, 0), ('l1', 1, 'claude-opus-5-6', 0, 0, 1e6, 0, 0), ('l2', 2, 'claude-nova-9', 5e5, 0, 0, 0, 0))   # $8; the first is from before the go
talk('Haiku-1', ('h1', 2, 'claude-haiku-5-5', 1e5, 0, 0, 0, 0), ('h2', 3.5, 'claude-haiku-5-5', 2e5, 0, 0, 0, 0))   # $0.01, and $0.10: over 100,000 is five times as dear
talk(a3, ('s1', 20, 'claude-sonnet-5-6', 0, 0, 0, 0, 1), ('s1', 20, 'claude-sonnet-5-6', 0, 0, 0, 1e6, 1e5))   # $1.10: one message, written twice
talk(merger, ('o1', 52, 'claude-opus-5-6', 0, 1e6, 0, 0, 0))   # $5
env_ = {k: os.environ.get(k) for k in ('USERPROFILE', 'HOME')}
os.environ.update(USERPROFILE=home, HOME=home)
c, o = run('round', 'end', '--session', 'tt')
for k, v in env_.items():
    os.environ.pop(k) if v is None else os.environ.update({k: v})
ok('the report has one line of tokens: each message once, only since the go, a model without a price is named',
   '**Tokens:** 3.9 million, $14.21 at list price' in o and 'No price is known for claude-nova-9' in o and o.count('**Tokens:**') == 1, o)
ok('tokens by model and by kind of work', all(r in o for r in ('| claude-haiku-5-5 | 0.3 | 0.11 | 1% |', '| scouting | 0.3 | 0.11 | 1% |', '| building | 1.1 | 1.10 | 8% |', '| merging | 1.0 | 5.00 | 35% |',
                                                             '| leading | 1.5 | 8.00 | 56% |', '| all | 3.9 | 14.21 | 100% |')), o)
n_done = sum(i['stage'] == 'done' for i in x['items'].values())
ok('per finished job, next to the rounds before', '| old | 3 | 2.0 | 9.00 | 3.00 |' in o and f'| tt | {n_done} | 3.9 | 14.21 | {14.21 / n_done:.2f} |' in o, o)
ok('nobody fills in a token number: each helper has its own', '<n>' not in o and re.search(rf'^\| tt \| {a3} \|.*\| 1100 \|$', o, re.M), o)
ok('all explained: the round ends, and the explanations count as its lessons', c == 0 and '## Round tt: report' in o and '**What else went wrong, and what changes:** none.' in o, o)
table = {m[0]: float(m[1]) for m in re.findall(r'^\| ([^|]+) \| ([\d.]+) \| \d+% \|$', o, re.M)}
ok('where the time went: every part measured, and they add up to the 60 minutes',
   abs(sum(table.values()) - 60) < 1 and table.get('building') == 30 and table.get('scouting') == 2 and table.get('checking the lanes') == 5
   and table.get('waiting for a turn at a shared file') == 5 and table.get('waiting: a helper was not launched or woken yet') == 7
   and table.get('before the first helper worked') == 1 and table.get('merging into the new program') == 5, str(table))
ok('the longest chain is named', 'A scout 2.0 -> a3 build 30 (+5.0 in line) -> A-check audit 5.0 -> merge-1 merge 5.0' in o, o)
ok('the user is told which words cost time, and how to say it better',
   'You wrote "Make the menus nice"' in o and 'Better: "make the menus look like the start screen"' in o and 'You wrote "must be blue"' in o, o)
on('tq')
start(T('A'), sid='tq', name='tq')
finish('tq')
c, o = run('round', 'end', '--session', 'tq', '--nothing-lost', 'test')
ok('a quick round: no time wasters to explain, and the report says so', c == 0 and 'none of 1 min or more' in o and 'nothing in your wording cost time' in o, o)

# all places taken, a helper that was gone, a cancelled job
on('tr')
start(T('A'), sid='tr', name='tr', helpers='1')
go_all('tr')
hand_on('Haiku-1', 'tr', T('b1', 'b2'))
go_all('tr')
shift('tr', Sonnet_1=9)
run('release', 'Sonnet-1', '--session', 'tr')
finish('tr')
st = json.load(open(os.path.join(ST, 'stamp.json')))
x = [p for p in st['plans'] if p['session'] == 'tr'][-1]
end = time.time()
i, j = sorted(('b1', 'b2'), key=lambda k: x['items'][k]['log'][-1]['t1'])
spans = {('A', 'scout'): (0, 1, 0), (i, 'build'): (1, 5, 1), (j, 'build'): (5, 9, 1), ('A-check', 'audit'): (9, 11, 9), ('merge-1', 'merge'): (11, 12, 11)}
for (k, stage), (t0_, t1_, ready) in spans.items():
    l = next(l for l in x['items'][k]['log'] if l['stage'] == stage)
    l.update(t0=end - (12 - t0_) * 60, t1=end - (12 - t1_) * 60, ready=end - (12 - ready) * 60, line=0, min=t1_ - t0_)
json.dump(st, open(os.path.join(ST, 'stamp.json'), 'w'))
r = json.load(open(os.path.join(ST, 'round.json')))
r['started']['tr'] = end - 720
json.dump(r, open(os.path.join(ST, 'round.json'), 'w'))
c, o = run('round', 'end', '--session', 'tr')
ok('a wait while every ticked place was taken is told apart from a late launch', 'every ticked place was taken' in o and 'not launched' not in o, o)
ok('a helper that was gone: its lost minutes are named', '9.0 min of helper time: Sonnet-1 was gone' in o, o)
unlock()

# the clocks themselves: what a job waited for, the line at the test copy, a cancel, a notice, a new round
on('tl')
start(T('A', 'B') + T('C', after=['B']), sid='tl', name='tl')
go_all('tl')
hand_on('Haiku-1', 'tl', T('b1', 'b2') + T('b3', after=['b1']))   # B goes first: C waits for it
hand_on('Haiku-1', 'tl', T('a1'))
hand_on('Haiku-1', 'tl', T('c1'))
split = state('tl')['items']['B']['log'][-1]['t1']
time.sleep(1.2)
got = go_all('tl')
x = state('tl')
who = {h['item']: p for p, h in x['men'].items() if h.get('item')}
first, second = who['b2'], who['b1']
run('join', first, 'b2', 'x.c', '--session', 'tl')
line = subprocess.Popen([sys.executable, GATE, 'join', second, 'b1', 'x.c', '--session', 'tl'], stdout=subprocess.PIPE, text=True)
time.sleep(3)
note('b2', 'build')
done(first, 'b2', 'tl')
line.communicate(timeout=30)
lane('b1', 'x.c', 'joined by b2\njoined by b1\n', 'tl')
note('b1', 'build')
done(second, 'b1', 'tl')
b1 = state('tl')['items']['b1']['log']
ok('a new job waits from the moment its scout is done', abs(b1[0]['ready'] - split) < 1 and b1[0]['t0'] - b1[0]['ready'] > 1, f'{split} {b1}')
ok('the time in line at the test copy is measured', b1[0]['line'] >= 1, str(b1))
go_all('tl')
x = state('tl')
c1 = next((p for p, h in x['men'].items() if h.get('item') == 'b3'), None)
if not c1:
    c1 = next(p for p, h in x['men'].items() if h['model'] == 'sonnet' and h['state'] == 'woken')
    run('take', c1, '--session', 'tl')
ok('a job that waited for another is ready the moment that one is done', state('tl')['men'][c1]['ready'] == b1[0]['t1'], str(state('tl')['men'][c1]))
tick(cancel_q('b3'), 'Yes', 'tl')
run('cancel', 'b3', '--session', 'tl')
shift('tl', **{c1.replace('-', '_'): 12})
done(c1, 'b3', 'tl')
finish('tl')
note_ = '<task-notification><summary>Background command "make it shiny" completed</summary></task-notification>'
said(note_, 'tl')
c, o = run('round', 'end', '--session', 'tl')
ok('work on a job that was cancelled is a time waster', '12 min of helper time: b3 was cancelled while' in o, o)
c, o = run('waste', 'W1', '--cause', 'prompt', '--why', 'x', '--now', 'y', '--quote', 'make it shiny', '--say', 'z', '--session', 'tl')
ok("a notice the app writes is not the user's wording", c == 1 and 'did not write that' in o, o)
said('make it shiny', 'tl')
c, o = run('waste', 'W1', '--cause', 'prompt', '--why', 'x', '--now', 'y', '--quote', 'make it shiny', '--say', 'z', '--session', 'tl')
c2, o2 = run('round', 'end', '--session', 'tl')
start(T('A'), sid='tl', name='tl2')
ok("a new round starts with none of the last one's messages", c == c2 == 0 and 'tl' not in json.load(open(os.path.join(ST, 'said.json'))), o + o2)
unlock()

# ---- round om1 (2026-12-22): 1,218 of 1,798 audit minutes were spent in line for one turn
def item(i, sid='tj'):
    return state(sid)['items'][i]


def holder(i, sid='tj'):
    return item(i, sid).get('holder')


def join(i, *files, wait=None, sid='tj'):
    """One `join`: what it printed. wait: seconds until it is cut off (None = it is still in line, and its place is kept)."""
    try:
        r = subprocess.run([sys.executable, GATE, 'join', holder(i, sid), i, *files, '--session', sid], capture_output=True, text=True, timeout=wait or 30)
        put_in(r.stdout, i, files)
        return r.stdout + r.stderr
    except subprocess.TimeoutExpired:
        return None


def builds(*jobs, sid='tj'):
    """A round in which every one of these jobs has its builder."""
    on(sid)
    start(T('A'), sid=sid, name=sid)
    go_all(sid)
    hand_on('Haiku-1', sid, T(*jobs))
    go_all(sid)


builds('j1', 'j2', 'j3', 'j4', 'j5')
os.makedirs(os.path.join(LANE, 'src'), exist_ok=True)
o = join('j1')
ok('a join that names no file: refused', o and 'JOIN REFUSED' in o and 'name every file' in o, str(o))
o, o2, o3 = join('j1', '../x.c'), join('j1', 'nowhere/x.c'), join('j1', 'src/*.c')
ok('a file outside the test copy, in a folder it does not have, or a pattern: refused', all('is no place in the lane copy' in str(q) for q in (o, o2, o3)), f'{o} {o2} {o3}')
o, o2 = join('j1', 'src/a.c', 'b.c'), join('j2', 'src/c.c')
ok('two jobs with different files join side by side', 'YOURS' in str(o) and 'YOURS' in str(o2) and 'j1' in str(o2), f'{o} {o2}')
o = join('j3', os.path.join(LANE, 'SRC' if WIN else 'src'), wait=3)
ok('a folder that holds a file somebody has: it waits', o is None, str(o))
o = join('j4', 'src/d.c', wait=3)
ok('first come, first served: a later one does not pass the one in line for the same place', o is None, str(o))
note('j5', 'build')
c, o = done(holder('j5'), 'j5', 'tj', '--nothing', 'all there')
ok('a job that changes nothing in the test copy waits for nobody', c == 0, str(o))
o = join('j2', 'src/a.c')
ok('who has files and wants one that is taken does not wait for it: no two wait for each other', 'JOIN REFUSED' in str(o) and 'new job' in str(o), str(o))
o = join('j2', 'e.c')
ok('a free one is added to what it has', 'YOURS' in str(o) and len(state('tj')['turns']['j2']['files']) == 2, str(state('tj')['turns']))
for i in ('j1', 'j2'):
    note(i, 'build')
    done(holder(i), i, 'tj')
o4, o3 = join('j4', 'src/d.c', wait=3), join('j3', 'src')
ok('the place in line is kept between two calls: the first one goes first', o4 is None and 'YOURS' in str(o3), f'{o4} {o3}')
note('j3', 'build')
write('j3.c', 'x', os.path.join(LANE, 'src'))
done(holder('j3'), 'j3', 'tj')
ok('then the next one', 'YOURS' in str(join('j4', 'src/d.c')))
ok('its whole wait counts, over all its calls', state('tj')['men'][holder('j4')]['line'] > 5, str(state('tj')['men'][holder('j4')]))
unlock()
builds('g1', 'g2', 'g3')
join('g1', 'x.c')
join('g2', 'x.c', 'y.c', wait=3)
st = json.load(open(os.path.join(ST, 'stamp.json')))
x = [p for p in st['plans'] if p['session'] == 'tj'][-1]
x['men'][x['items']['g2']['holder']]['seen'] -= 120
json.dump(st, open(os.path.join(ST, 'stamp.json'), 'w'))
ok('one in line whose command was cut off long ago holds nobody up', 'YOURS' in str(join('g3', 'y.c', wait=8)))
run('release', holder('g1'), '--session', 'tj')
ok('a helper that is gone gives its files back', 'g1' not in state('tj')['turns'], str(state('tj')['turns']))
unlock()

# a new job that a held one has to wait for
on('tb')
start(T('A', 'B'), sid='tb', name='tb')
go_all('tb')
hand_on('Haiku-1', 'tb', T('program', 'part') + T('last', after=['program']))
go_all('tb')
p = holder('program', 'tb')
note('B', 'scout', [{'id': 'fix', 'what': 'x', 'items': 1, 'screen': False, 'before': ['nobody']}])
c, o = done('Haiku-1', 'B', 'tb')
note('B', 'scout', [{'id': 'fix', 'what': 'x', 'items': 1, 'screen': False, 'after': ['last'], 'before': ['program']}])
c2, o2 = done('Haiku-1', 'B', 'tb')
note('B', 'scout', [{'id': 'fix', 'what': 'x', 'items': 1, 'screen': False, 'before': ['fix']}])
c3, o3 = done('Haiku-1', 'B', 'tb')
ok('before a job nobody knows, in a circle, or before itself: refused', c == c2 == c3 == 1 and 'not a job of the round' in o and 'circle' in o2 and 'fix and fix wait' in o3, o + o2 + o3)
note('B', 'scout', [{'id': 'fix', 'what': 'x', 'items': 1, 'screen': False, 'before': ['program']}])
c, o = done('Haiku-1', 'B', 'tb')
ok('`done` says which new jobs it took', c == 0 and 'TAKEN ON THE LIST: fix' in o, o)
o2 = crew('tb')
ok('the held job goes back on the list and its helper is called', holder('program', 'tb') is None and 'WAKE NOW' in o2 and p in o2.split('WAKE NOW')[1], o2)
c, o = done(p, 'program', 'tb')
c2, o2 = run('take', p, '--session', 'tb')
ok('what it hands on now is refused, and it gets no job that has to wait', c == 1 and 'take command' in o and 'JOB program' not in o2, o + o2)
most, order, o = finish('tb')
ok('the round still ends, the build after the job it had to wait for', 'ALL JOBS ARE JOINED' in o and order.index('fix') < order.index('program') < order.index('last'), str(order) + o)
unlock()

# lists under another name, open points
builds('k1', 'k2')
join('k1', 'k1.c')
note('k1', 'build')
other = os.path.join(BOARD, 'jobs', 'k1.jobs.more.json')
json.dump(T('found'), open(other, 'w'))
c, o = done(holder('k1'), 'k1', 'tj')
ok('new jobs in a list nobody reads: refused, and they are named', c == 1 and 'on no list: found' in o, o)
json.dump([{'what': 'no name'}], open(other, 'w'))
c, o = done(holder('k1'), 'k1', 'tj')
ok('a list there that is no list: refused', c == 1 and 'is not a list of jobs' in o, o)
json.dump(T('found'), open(other, 'w'))
note('k1', 'build', T('found'))
c, o = done(holder('k1'), 'k1', 'tj', '--not', 'the spare copy')
ok('put where it belongs: taken', c == 0 and 'FOR THE NEXT ROUND: found' in o and 'found' not in state('tj')['items'], o)
got = ' '.join(run('take', holder(i), '--session', 'tj')[1] for i in ('k2',))
ok('a job of the same task is shown what is still open', 'STILL OPEN: k1: build: the spare copy' in got, got)
join('k2', 'k2.c')
note('k2', 'build')
c, o = done(holder('k2'), 'k2', 'tj', '--closes', 'A')
c2, o2 = done(holder('k2'), 'k2', 'tj', '--closes', 'k1')
ok('closing what is not open: refused; closing the open point: taken', c == 1 and 'is neither' in o and c2 == 0, o + o2)
finish('tj')
st = json.load(open(os.path.join(ST, 'stamp.json')))
[p for p in st['plans'] if p['session'] == 'tj'][-1]['items']['k2']['log'][-1]['line'] = 300   # five minutes in line
json.dump(st, open(os.path.join(ST, 'stamp.json'), 'w'))
c0, o0 = run('round', 'end', '--session', 'tj', '--nothing-lost', 'test')
for n in range(1, 7):
    run('waste', f'W{n}', '--cause', 'plugin', '--why', 'a sentence.', '--now', 'another.', '--session', 'tj')
c, o = run('round', 'end', '--session', 'tj', '--nothing-lost', 'test')
ok('the task is reported as done once its open point is closed', c == 0 and '| A | done |' in o and 'not done' not in o, o)
ok('the report shows the time in line over all helpers, and no sentence ends in two full stops',
   c0 == 1 and '5.0 min of helper time: waiting for a turn' in o0 and '5.0 min of it in line for a shared file' in o and 'a sentence.\n   - **Next time:** another.\n' in o and '..' not in o.split('**Time wasters:**')[1].split('**Your')[0], o0 + o)
unlock()
# ---- round pt18 (2026-12-22): 28 faults of the gate itself
def edit(sid, change):
    """Change the gate's own record of a round, as time passing would."""
    st = json.load(open(os.path.join(ST, 'stamp.json')))
    change([p for p in st['plans'] if p['session'] == sid][-1])
    json.dump(st, open(os.path.join(ST, 'stamp.json'), 'w'))


def closed(i, *extra, sid='tj'):
    note(i, 'build')
    return done(holder(i, sid) or 'none', i, sid, *extra)


# 1: a line with places
builds('q1', 'q2', 'q3')
edit('tj', lambda x: x['items'].update(q9={**x['items']['q3'], 'holder': None, 'after': ['q3'], 'log': []}))
join('q1', 'x.c')
join('q2', 'x.c', wait=5)
ok('a job that others wait for goes before one that asked earlier', join('q3', 'x.c', wait=5) is None and closed('q1')[0] == 0
   and join('q2', 'x.c', wait=5) is None and 'YOURS' in str(join('q3', 'x.c')))
r = subprocess.run([sys.executable, '-c', f'import sys; sys.argv = ["gate.py", "join", "{holder("q2")}", "q2", "x.c", "--session", "tj"]; src = open(r"{GATE}", encoding="utf8").read().replace("STUCK = 10 * 60", "STUCK = 10 * 60").replace("WAIT = 100", "WAIT = 1"); exec(compile(src, r"{GATE}", "exec"), {{"__name__": "__main__", "__file__": r"{GATE}"}})'],
                   capture_output=True, text=True, timeout=60)
ok('one in line is told who has the file, since when, and its place', 'x.c: q3 (' in r.stdout and 'since' in r.stdout and 'number 1 in line' in r.stdout, r.stdout + r.stderr)
edit('tj', lambda x: x['turns']['q3'].update(t=time.time() - 700))
write('x.c', 'new')
join('q2', 'x.c', wait=5)
o = crew('tj')
os.utime(os.path.join(LANE, 'x.c'), (time.time() - 660,) * 2)
join('q2', 'x.c', wait=5)
o2, o3 = crew('tj'), crew('tj')
ok('ten minutes without a change in files others wait for: the dispatcher is told once; a changed file is a sign of life',
   'has held' not in o and 'has held x.c for q3' in o2 and '1 in line' in o2 and 'has held' not in o3, o + o2 + o3)
# 5: the alarm
edit('tj', lambda x: x['men'][x['items']['q2']['holder']].update(t=time.time() - 3600, seen=time.time() - 60))
edit('tj', lambda x: x['men'][x['items']['q3']['holder']].update(t=time.time() - 3600))
o = crew('tj')
ok('an hour on a job: LOOK, but not for one that stands in line', f"LOOK: {holder('q3')} has had q3" in o and f"LOOK: {holder('q2')}" not in o, o)
unlock()


def inside(code, *a):
    """A piece of code with the gate loaded: what it printed."""
    r = subprocess.run([sys.executable, '-X', 'utf8', '-c', 'import builtins, os, sys; sys.dont_write_bytecode = True; sys.path.insert(0, sys.argv[1]); import gate\n' + code, tmp, *a],
                       capture_output=True, text=True, encoding='utf8')
    return (r.stdout + r.stderr).strip()


# 2: nothing to join
builds('n1', 'n2', 'n3', 'n4')
join('n1', 'x.c')
c, o = closed('n2', '--nothing', 'the static part already does it')
c2, o2 = closed('n1', '--nothing', 'x')
ok('a job without a change in the test copy ends without a turn; not one that has files of it', c == 0 and item('n2')['stage'] == 'done' and not item('n2').get('open') and c2 == 1, o + o2)
c, o = closed('n3', '--not', 'the merge')
ok('what is handed on unjoined is called so', 'NOT JOINED: the merge' in item('n3')['open'], str(item('n3')))
c, o = closed('n4', '--owner', 'which colour do you want')
ok('only the user can go on with it: nobody gets the job, and the report says what it waits for', c == 0 and item('n4')['stage'] == 'owner' and 'waits for the user' in item('n4')['open'], o)
run('amend', 'n4', '--settled', 'blue', '--session', 'tj')
o = inside("x = [p for p in gate._load('stamp.json')['plans'] if p['session'] == 'tj'][-1]; print(gate._report(x, 't', None, [], 'zz')[0])")
ok('its question answered: the report can be made, and nothing waits for the user', '## Round t: report' in o and 'waits for you' not in o and 'KeyError' not in o, o)
closed('n1')
finish('tj')
c, o = run('round', 'end', '--session', 'tj', '--nothing-lost', 'x')
ok('the round can end with it', 'unfinished' not in o, o)
unlock()

# 3 and 4: orders that hold
on('tw')
start(T('A', 'B', 'C', 'D', 'E'), sid='tw', name='tw')
crew('tw')
edit('tw', lambda x: x['men'].update({'Haiku-7': {'model': 'haiku', 'state': 'working', 'told': True, 't': time.time()}}))
launch('Haiku-2', 'haiku', 'tw')
want = state('tw')['men']['Haiku-2']['for']
o = run('take', 'Haiku-7', '--session', 'tw')[1]
o2 = run('take', 'Haiku-2', '--session', 'tw')[1]
ok('the job is held for the one that was named, whoever asks first', f'JOB {want}\n' not in o and f'JOB {want}\n' in o2, f'{want} ' + o + o2)
unlock()
on('tw')
start(T('A', 'B', 'C', 'D', 'E'), sid='tw', name='tw')
o = crew('tw')
c, o2 = run('release', 'Haiku-2', '--session', 'tw')
ok('a helper that was ordered and never launched can be released', named(o)[1][0] == 'Haiku-2' and c == 0 and state('tw')['men']['Haiku-2']['state'] == 'gone', o + o2)
edit('tw', lambda x: x['men']['Haiku-1'].update(t=time.time() - 400))
o = crew('tw')
ok('ordered and not launched for minutes: the dispatcher is told', 'LOOK: Haiku-1 was to be launched' in o, o)
unlock()

# 6 and 7: the same work twice, and what rests on what
F = lambda i, f, **k: [{'id': i, 'what': f'work {i}', 'files': f, 'items': 1, 'screen': False, **k}]
on('td')
start(T('A', 'B'), sid='td', name='td')
go_all('td')
hand_on('Haiku-1', 'td', F('a1', ['src/gfx/a.c']) + F('a2', ['z.c']))
note('B', 'scout', F('b1', ['C:/game/src/gfx/A.c:120 (the loop)']))
c, o = done('Haiku-1', 'B', 'td')
note('B', 'scout', F('b1', ['C:/game/src/gfx/A.c:120 (the loop)'], unlike='another loop') + F('more', ['m.c']) + F('else', ['q.c']))
c2, o2 = done('Haiku-1', 'B', 'td')
ok('a new job on the files of a listed one: refused, both are shown; taken once they were compared', c == 1 and 'new b1 (' in o and 'a1 (open' in o and 'work a1' in o and c2 == 0, o + o2)
go_all('td')
h1 = holder('a1', 'td')
note('a1', 'build')
run('join', h1, 'a1', 'a.c', '--session', 'td')
done(h1, 'a1', 'td')
with open(os.path.join(BOARD, 'jobs', 'a2.build.md'), 'w') as f:
    f.write('RESULT: done\nWORK COPY: C:/w FILES: src/z.c, src/new_part.c, `tools/t.py`\nNOT VERIFIED: the look in the game')
done(holder('a2', 'td'), 'a2', 'td', '--nothing', 'x')
ok('the files a builder really changed count, not only those the scout named', {'src/new_part.c', 'tools/t.py'} <= set(state('td')['items']['a2']['files']), str(state('td')['items']['a2']))
go_all('td')
[run('take', p, '--session', 'td') for p, h in state('td')['men'].items() if h['state'] == 'woken']
go_all('td')
p, q = holder('more', 'td'), holder('else', 'td')
note('more', 'build')
c, o = done(p, 'more', 'td', '--after', 'else')
x = state('td')
ok('a job that rests on an unjoined one is handed back, and waits', c == 0 and x['items']['more']['stage'] == 'build' and not x['items']['more'].get('holder') and 'else' in x['items']['more']['after'], o)
ok('nothing of it was joined: its time was lost', any('more was begun before else' in l[0] for l in x.get('lost', [])), str(x.get('lost')))
note('else', 'build')
c, o = done(q, 'else', 'td', '--after', 'more')
ok('two that would wait for each other: refused', c == 1 and 'circle' in o, o)
q = holder('b1', 'td')
edit('td', lambda x: x['items']['b1'].update(after=['else']))
c, o = run('join', q, 'b1', 'x.c', '--session', 'td')
note('b1', 'build')
c2, o2 = done(q, 'b1', 'td')
ok('what a job rests on is checked at join and at done', c == c2 == 1 and 'rests on else' in o and 'rests on else' in o2, o + o2)
unlock()

# 8, 12, 13, 15 and the covered job
builds('m1', 'm2', 'm3', 'm4')
write('m.c', 'line one\nline two\n')
for i in ('m1', 'm2'):
    edit('tj', lambda x, i=i: x['men'][x['items'][i]['holder']].update(t=time.time() - 600))
o = join('m1', 'm.c')
write('m.c', 'line one\nline two\nadded by m1\n')
ok('nobody else changed it: said so', 'Nobody else changed' in str(o), str(o))
closed('m1')
o = join('m2', 'm.c')
ok('join says what others changed since the work copy was made', 'CHANGED BY OTHERS' in str(o) and 'm.c by m1' in str(o), str(o))
write('m.c', 'line one\nline two\nadded by m2\n')
c, o = closed('m2')
ok("a join that takes out another job's lines: refused, and they are named", c == 1 and 'm1: m.c: added by m1' in o, o)
write('m.c', 'line one\nadded by m1\nadded by m2\n')
c, o = closed('m2')
ok('put back: taken. An older line may go', c == 0, o)
ok('the files a job really changed are its files', item('m2')['files'] == ['m.c'], str(item('m2')))
c, o = run('claim', holder('m3'), 'm3', 'path flag', '0x20000', '--session', 'tj')
c2, o2 = run('claim', holder('m4'), 'm4', 'Path flag', '0x20000', '--session', 'tj')
c3, o3 = run('claim', holder('m4'), 'm4', 'path flag', '0x40000', '--session', 'tj')
ok('a shared number belongs to one job', c == c3 == 0 and c2 == 1 and 'belongs to m3' in o2, o + o2 + o3)
unlock()
on('tc')
start(T('A'), sid='tc', name='tc', helpers='1')
go_all('tc')
hand_on('Haiku-1', 'tc', F('c1', ['k.c']) + F('c2', ['k.c']) + F('c3', []) + F('c4', []))
go_all('tc')
join('c1', 'k.c', sid='tc')
write('k.c', 'x')
c, o = closed('c1', '--not', 'the proof', '--closes', 'c3', sid='tc')
x = state('tc')
ok('a job somebody did too is off the list; an own open point stays', c == 0 and x['items']['c3']['stage'] == 'done' and x['items']['c1']['open'] == 'build: the proof', o + str(x['items']['c3']))
[run('take', p, '--session', 'tc') for p, h in state('tc')['men'].items() if h['state'] == 'woken']
go_all('tc')
p = holder('c2', 'tc')
o = run('take', p, '--session', 'tc')[1] if p else str(state('tc')['items'])
ok('a job is shown what was joined on its files since it was listed', 'JOINED ON THE SAME FILES' in o and 'c1: work c1' in o, o)
c, o = run('amend', 'c4', '--covered-by', 'c2', '--session', 'tc')
c2, o2 = run('amend', 'c4', '--note', 'use the red one', '--after', 'c2', '--session', 'tc')
c3, o3 = run('amend', 'c4', '--covered-by', 'c1', '--session', 'tc')
c4, o4 = run('amend', 'c2', '--note', 'x', '--session', 'tc')
ok('the dispatcher corrects a waiting job, or closes it as done by a joined one; not one that is held', c == c4 == 1 and c2 == c3 == 0 and state('tc')['items']['c4']['stage'] == 'done', o + o2 + o3 + o4)
unlock()

# 19: the time in line is not work time
builds('l1', 'l2')
join('l1', 'x.c')
edit('tj', lambda x: x['men'][x['items']['l1']['holder']].update(t=time.time() - 3600, line=3000))
closed('l1')
l = item('l1')['log'][-1]
ok('waiting in line is not counted as work', 9 <= l['min'] <= 11 and l['line'] == 3000 and json.load(open(os.path.join(ST, 'times-lanes.json')))['sonnet'][-1] < 11, str(l))
# 17: the last check
with open(os.path.join(BOARD, 'jobs', 'l1.build.md'), 'w') as f:
    f.write('RESULT: done\nNOT VERIFIED: the look in the game')
os.path.exists(os.path.join(BOARD, 'jobs', 'l1.audit.md')) and os.remove(os.path.join(BOARD, 'jobs', 'l1.audit.md'))
closed('l2', '--nothing', 'x')
finish('tj')
with open(os.path.join(BOARD, 'jobs', 'A-check.audit.md'), 'w') as f:
    f.write('RESULT: done\nNOT VERIFIED: the look in the game')
crew('tj')
p = os.path.join(BOARD, 'jobs', 'WHOLE.open.md')
ok('the main session gets one list of everything that was not proven', os.path.isfile(p) and 'A-check: the look in the game' in open(p).read(), os.path.isfile(p) and open(p).read() or 'no list')
unlock()

# 13: the lock is shared by every session; 23: short commands; 26: the id
sys.path.insert(0, tmp)
hold = subprocess.Popen([sys.executable, '-c', f'import sys, time; sys.path.insert(0, r"{tmp}"); import gate\nwith gate._lock():\n    print("held", flush=True); time.sleep(11)'], stdout=subprocess.PIPE, text=True)
hold.stdout.readline()
c, o = run('crew', '--session', S)
hold.wait()
ok('the state is locked by another session for eleven seconds: a command waits and does not crash', 'Timeout' not in o and 'Traceback' not in o, o)
builds('s1')
slow = lambda ms, who: run(stdin=json.dumps({'hook_event_name': 'PostToolUse', 'session_id': 'tj', 'agent_id': who, 'tool_name': 'Bash', 'tool_input': {'command': 'make x'}, 'tool_response': {}, 'duration_ms': ms}))[1]
ok('the advice on slow commands comes after a minute, not after 40 s; both are in the report', 'took' not in slow(40000, 'u1') and 'took' in slow(70000, 'u2') and len(json.load(open(os.path.join(ST, 'commands.json')))['tj']) == 2)
unlock()
ok('the hook names the session id', '--session tj' in said('x', 'tj')[1], said('x', 'tj')[1])
# ---- every round looks the same (2026-12-22)
def stop(text, sid, **kw):
    c, o = run(stdin=json.dumps({'hook_event_name': 'Stop', 'session_id': sid, 'last_assistant_message': text, **kw}))
    return json.loads(o)['reason'] if o.strip() else ''


def heads(o):
    return re.findall(r'^(?:## |\*\*)([A-Z][^:*|]*)', re.sub(r'Round \w+', 'Round', o.split('\n**UPDATE')[0]), re.M)


unlock()
on('pa')
start(T('A', 'B'), sid='pa', name='pa1')
long = 'I looked at many things and here is what I found. ' * 12
said('<task-notification> a helper ended', 'pa')
why = stop(long, 'pa')
ok('a long update in a working round: sent back once, with the one line to use', 'UPDATE line' in why and '**Round pa1, ' in why and 'jobs done' in why and not stop(long, 'pa', stop_hook_active=True), why)
edit('pa', lambda x: x.update(said=time.time()))
o = crew('pa')
ok('the user had a line a moment ago: no second one, and nothing else either', 'NO UPDATE NOW: write nothing' in o and 'UPDATE (' not in o, o)
go_all('pa')
why = stop('-', 'pa')
ok('helpers are at work: the turn does not end, once', 'do not end your turn' in why and '`watch`' in why and not stop('-', 'pa', stop_hook_active=True), why)
w = subprocess.Popen([sys.executable, GATE, 'watch', '--session', 'pa'], stdout=subprocess.PIPE, text=True)
time.sleep(3)
o1 = '' if w.poll() is None else w.communicate()[0]
w.kill()
w.wait()
edit('pa', lambda x: x.update(said=time.time() - 400))
o2 = run('watch', '--session', 'pa')[1]
ok('watch says nothing while nothing is new, and ends when the next line to the user is due', not o1 and 'UPDATE (' in o2 and '**Round pa1' in o2, o1 + o2)
edit('pa', lambda x: x.update(said=time.time() - 400))
line = re.search(r'UPDATE \(.*?\): (.*)', crew('pa'))
ok('`crew` prints that line, and it is not too long', bool(line) and 'too long' not in stop(line[1], 'pa'), str(line))
said('what is the beam made of?', 'pa')
ok('an answer to the user may be longer, and the round is watched again after it', 'too long' not in stop(long, 'pa') and '`watch`' in stop(long, 'pa'))
finish('pa')
run('lesson', '--round', 'pa1', '--wrong', 'x', '--now', 'y')
c, o = run('round', 'end', '--session', 'pa', words=False)
for w in re.findall(r'^(W\d): ', o, re.M):
    run('waste', w, '--cause', 'plan', '--why', 'x', '--now', 'y', '--session', 'pa')
c, o = run('round', 'end', '--session', 'pa', words=False)
f = re.search(r'words in (.*?report\.json)', o)
ok("round end without the dispatcher's words: refused, the form lies ready", c == 1 and bool(f) and set(json.load(open(f[1]))['proof']) >= {'A', 'B'}, o)
f = f[1]
form = json.load(open(f))
good = {**form, 'now': 'It is built, not installed.', 'proof': dict.fromkeys(form['proof'], '3 of 3 tests pass'), 'not_proven': ['the game itself'], 'your_turn': 'Try it.'}


def words(**over):
    json.dump({**good, **over}, open(f, 'w'))
    return run('report', '--session', 'pa')


bad = [words(now=''), words(proof={'A': 'x'}), words(proof=dict.fromkeys(form['proof'], 'x' * 201)), words(next='a sentence'), words(not_proven=['two\nlines']), words(now='<fill in>'), words(extra=1)]
ok('an empty, missing, too long, unfilled or extra part of the form: refused', all(c == 1 and 'REFUSED' in o for c, o in bad), str(bad))
words()
os.utime(f, (1, 1))
c, o = run('report', '--session', 'pa')
ok('words left over from an earlier round: refused', c == 1 and 'older than the last job' in o, o)
words()
c, o = run('round', 'end', '--session', 'pa', words=False)
text = o.split('nothing before or after it:\n')[-1].split('\nEND OF THE REPORT')[0]
HEADS = ['Round', 'Open points', 'Covered by another job', 'Seams', 'Final audit', 'Not proven', 'Time', 'Helpers', 'Where the time went', 'All helpers together', 'Time wasters', 'Your prompts',
         'What else went wrong, and what changes', 'Waiting for the next round', 'Your turn']
seen = [h for h in re.findall(r'(?:^## |\*\*)([A-Z][^:*]*?)(?= \w+: report|:\*\*|\*\* \()', text, re.M) if h in HEADS]
ok('the report is finished: every heading, in the fixed order, no blank to fill in', c == 0 and seen == HEADS and '<' not in text and '3 of 3 tests pass' in text and 'It is built, not installed.' in text, str(seen) + text)
ok('the table of the time always has the same ten rows', len(re.findall(r'\| [\d.]+ \| \d+% \|', text)) == 10, text)
why = stop('## Round pa1: report\nMy own version.', 'pa')
ok('a rewritten report: sent back with the right text', text in why, why)
ok('an introduction before it: sent back too', bool(stop('Here it is.\n' + text, 'pa')))
ok('it never becomes a loop', not stop('my own version', 'pa') and not stop('something else', 'pa'))
good['now'] = 'It is installed.'
c, o = words()
ok('a change after the end: the same report again, with the same minutes', c == 0 and text.replace('It is built, not installed.', 'It is installed.') in o, o)
ok('sent as it is: accepted, whatever comes later is free', not stop(text.replace('It is built, not installed.', 'It is installed.'), 'pa') and not stop(long, 'pa'))
ok('a session outside Big Boss is left alone', not stop(long, 'nobody'))

def report(sid='tj'):
    c, o = run('round', 'end', '--session', sid, '--nothing-lost', 'test')
    for w in re.findall(r'^(W\d): ', o, re.M):
        run('waste', w, '--cause', 'plan', '--why', 'x', '--now', 'y', '--session', sid)
    return run('round', 'end', '--session', sid, '--nothing-lost', 'test') if c else (c, o)


# ---- finds: only what the task needs, one step deep (2026-12-22)
unlock()
on('sg')
start(T('A', 'B'), sid='sg', name='sg1')
go_all('sg')
row = lambda i, steps=1, **kw: {'id': i, 'what': f'change {i}', 'files': [f'{i}.c'], 'after': [], 'items': 1, 'screen': False, **({'steps': steps} if steps else {}), **kw}
hand_on('Haiku-1', 'sg', [row('g1', 9)])
hand_on('Haiku-1', 'sg', [row('g2', 9)])
go_all('sg')
note('g1', 'build', [{'id': 'f1'}])
run('join', holder('g1', 'sg'), 'g1', 'g1.c', '--session', 'sg')
c0, o0 = done(holder('g1', 'sg'), 'g1', 'sg')
note('g1', 'build', [row(f'f{k}') for k in range(14)])
c, o = done(holder('g1', 'sg'), 'g1', 'sg')
x = state('sg')
ok('what a builder finds is never added to a working round; it waits for the next one', c0 == 1 and 'is not a list of jobs' in o0 and c == 0 and 'FOR THE NEXT ROUND: f0, f1' in o
   and not any(k.startswith('f') for k in x['items']) and not x['items']['g1'].get('open'), o0 + o)
got = run('take', holder('g2', 'sg'), '--session', 'sg')[1]
ok('a builder reads both rules: finds wait, and thirty minutes', 'it waits for the next round' in got and 'after 30 minutes' in got, got)
# thirty minutes on one job
p = holder('g2', 'sg')
bash = lambda **k: run(stdin=json.dumps({'hook_event_name': 'PostToolUse', 'session_id': 'sg', 'agent_id': 'ag9', 'tool_name': 'Bash', 'tool_input': {'command': 'ls'}, 'tool_response': {}, 'duration_ms': 50, **k}))[1]
run(stdin=json.dumps({'tool_name': 'Bash', 'session_id': 'sg', 'agent_id': 'ag9', 'tool_input': {'command': f'python "C:/x/skills/bigboss/gate.py" take {p} --session sg'}}))
edit('sg', lambda x: x['men'][p].update(t=time.time() - 29 * 60))
o1 = bash()
edit('sg', lambda x: x['men'][p].update(t=time.time() - 40 * 60, line=11 * 60))
o2 = bash()
edit('sg', lambda x: x['men'][p].update(line=0))
o3, o4 = bash(agent_id='other'), bash()
o5 = bash()
ok('thirty minutes on one job, without the time in line: told once to join what works, and nobody else', o1 == o2 == o3 == o5 == '' and 'g2 has taken 30 minutes' in o4 and '--not' in o4, repr((o1, o2, o3, o4, o5)))
most, order, o = finish('sg')
c, o2 = report('sg')
part = o2.split('Waiting for the next round')[1]
ok('the round runs to its end; the report names twelve finds and where the others are', 'ALL JOBS ARE JOINED' in o and 'f0: change f0' in part and 'f12' not in part and 'and 2 more in' in part, o + o2)
ok('the finds are kept in a file', [r['id'] for r in json.load(open(os.path.join(BOARD, 'jobs', 'next.round.json')))] == [f'f{k}' for k in range(14)])
unlock()
# ---- lanes: everybody stays in theirs (2026-12-22), groups are merged side by side (2026-12-23)
def nap():
    time.sleep(1.1)   # two clocks that have to differ


def job(pid, sid='ow'):
    return state(sid)['men'][pid].get('item')


on('ow')
put_ = lambda name, text: open(os.path.join(REAL, name), 'w').write(text)
put_('shared.c', 'one\ntwo\nthree\n')
start(T('A', 'B', 'C') + T('D', after=['A']), sid='ow', name='ow1')
go_all('ow')
for t in 'ABCD':
    p = next(p for p, h in state('ow')['men'].items() if h.get('item') == t)
    hand_on(p, 'ow', T(*(f'{t.lower()}{k}' for k in ((1, 2) if t == 'A' else (1,)))))
got = go_all('ow')
who = {job(p): p for p in got}
ok('one Sonnet for every part of every lane that may start; D waits for all of A', sorted(who) == ['a1', 'a2', 'b1', 'c1'], str(who))
c, o = run('pin', who['a1'], 'a1', 'the table starts at 0x40', '--session', 'ow')
c2, o2 = run('pin', who['a1'], 'a1', '', '--session', 'ow')
got = [run('take', who[i], '--session', 'ow')[1] for i in ('a2', 'b1')]
ok('a pin is shown to its lane, and to nobody else', c == 0 and c2 == 1 and 'PINNED by a1: the table starts at 0x40' in got[0] and 'PINNED' not in got[1], o + o2 + str(got))
c, o = call('Bash', command=f'python "C:/Users/x/.claude/skills/bigboss/gate.py" pin {who["a1"]} a1 "x" --session ow')
c2, o2 = call('Bash', command='python "C:/Users/x/.claude/skills/bigboss/gate.py" bring Opus-1 merge-1 --session ow')
ok('a helper may run `pin` and `bring`', c == c2 == 0, o + o2)


def build(i, text, sid='ow', name='shared.c'):
    p = holder(i, sid)
    run('join', p, i, name, '--session', sid)
    lane(i, name, text, sid)
    note(i, 'build')
    return done(p, i, sid)


c, o = build('a1', 'one\nfrom a1\ntwo\nthree\n')
ok('nothing left in its lane: a builder rests, though another lane has work', 'REST' in o and 'your lane' in o, o)
ok('no check while a part of the lane is open', not any('of' in it for it in state('ow')['items'].values()))
build('a2', 'one\nfrom a1\ntwo\nfrom a2\nthree\n')
got = go_all('ow')
ok('the lane is built: one Opus checks it, in the copy of the lane, with the notes of its builders and a time', list(got) == ['Opus-1'] and all(w in got['Opus-1'] for w in ('JOB A-check', LANE.replace(chr(92), '/'), 'a1.build.md', 'a2.build.md', '15 minutes', 'no `join`')), str(got))
note('A-check', 'audit', T('late'))
c, o = done('Opus-1', 'A-check', 'ow')
c2, o2 = run('join', 'Opus-1', 'A-check', 'x.c', '--session', 'ow')
os.remove(os.path.join(BOARD, 'jobs', 'A-check.jobs.json'))
ok('a check puts no new jobs on the list, and does not join', c == c2 == 1 and 'takes no new jobs' in o and 'only a builder joins' in o2, o + o2)
c, o = hand_on('Opus-1', 'ow')
ok('nobody merges: who checked goes on and merges', c == 0 and 'JOB merge-1' in o and 'A in ' in o and ' bring Opus-1 merge-1' in o, o)
build('b1', 'one\ntwo\nthree\nfrom b1\n')
got = go_all('ow')
ok('the next lane gets an Opus of its own', job('Opus-2') == 'B-check', str(got))
c, o = hand_on('Opus-2', 'ow')
ok('somebody is merging: checked, on the board, and that Opus ends its turn', 'REST' in o and state('ow')['items']['B-check']['stage'] == 'done' and state('ow')['items']['merge-1']['lanes'] == ['A'], o)
build('c1', 'one\ntwo\nthree\n', name='c.c')
go_all('ow')
[run('take', p, '--session', 'ow') for p, h in state('ow')['men'].items() if h['state'] == 'woken']
p = holder('C-check', 'ow')
c, o = hand_on(p, 'ow')
ok('two other lanes are checked: they are put together meanwhile, side by side with the first merge', 'JOB merge-2' in o and state('ow')['items']['merge-2']['lanes'] == ['B', 'C'] and not state('ow')['items']['merge-2']['whole']
   and state('ow')['items']['merge-1']['whole'], o)
two = p

# the merge has to prove itself
note('merge-1', 'merge')
M = lambda i, *a: done('Opus-1', i, 'ow', *a)
c, o = M('merge-1')
c2, o2 = M('merge-1', '--tests', tests_log())
c3, o3 = run('bring', 'Opus-2', 'merge-1', '--session', 'ow')
ok('no test log, or a lane that is not in the new program: refused; so is a helper that does not hold the merge', c == c2 == c3 == 1 and '--tests' in o and 'shared.c is missing' in o2 and 'BRING REFUSED' in o3, o + o2 + o3)
c, o = run('bring', 'Opus-1', 'merge-1', '--session', 'ow')
old = tests_log()
os.utime(old, (time.time() - 900,) * 2)
c2, o2 = M('merge-1', '--tests', old)
c3, o3 = M('merge-1', '--tests', tests_log(1))
ok('the files are put in; tests from before the merge, or that failed: refused', c == 0 and '1 files put into' in o and 'Nothing to merge by hand' in o and c2 == c3 == 1 and 'older than this merge' in o2 and 'EXIT 1' in o3, o + o2 + o3)
nap()
c, o = M('merge-1', '--tests', tests_log())
ok('A is in: its copy is gone, and D may start', not os.path.exists(LANE) and state('ow')['items']['A-check']['landed'] and any(m == 'sonnet' for _, m in named(crew('ow'))), crew('ow'))
got = go_all('ow')
ok('it brings D what A made', 'JOB d1' in str(got) and JOINED.replace(chr(92), '/') in str(got), str(got))
GROUPED = os.path.join(JOINED + '_lanes', 'merge-2')
M = lambda i, *a: done(two, i, 'ow', *a)
c, o = run('bring', two, 'merge-2', '--session', 'ow')
c2, o2 = run('bring', two, 'merge-2', '--session', 'ow')
ok('a group has a folder of its own, the new program is not touched; run twice: nothing is put in again', c == 0 and '2 files put into' in o and 'merge-2' in o and '0 files put into' in o2
   and os.path.exists(os.path.join(GROUPED, 'c.c')) and not os.path.exists(os.path.join(JOINED, 'c.c')) and 'from b1' not in open(os.path.join(JOINED, 'shared.c')).read(), o + o2)
ok('a file of the group is older than what came into the new program meanwhile: by hand, until it holds both', all('BY HAND' in t and 'is older than what A put into' in t and 'from a1' in t and 'c.c:' not in t for t in (o, o2)), o + o2)
write('shared.c', 'one\nfrom a1\ntwo\nfrom a2\nthree\nfrom b1\n', GROUPED)
o = run('bring', two, 'merge-2', '--session', 'ow')[1]
ok('both are in: nothing by hand is left', 'Nothing to merge by hand' in o, o)
write('shared.c', 'one\ntwo\nthree\nfrom b1\n', GROUPED)
keep = open(os.path.join(GROUPED, 'c.c'), 'rb').read()
lc = os.path.join(JOINED + '_lanes', 'C', 'c.c')
open(lc, 'wb').write(b'\0picture of C')
open(os.path.join(GROUPED, 'c.c'), 'wb').write(b'\0another picture')
note('merge-2', 'merge')
c, o = M('merge-2', '--tests', tests_log())
ok('a picture or model of a lane that is not the one in the group: refused', c == 1 and 'C: c.c is not the file of this lane' in o, o)
open(lc, 'wb').write(keep)
open(os.path.join(GROUPED, 'c.c'), 'wb').write(keep)
write('shared.c', 'one\ntwo\nthree\n', GROUPED)
c, o = M('merge-2', '--tests', tests_log())
write('shared.c', 'one\ntwo\nthree\nfrom b1\n', GROUPED)
ok('lines of a lane of the group are gone: refused, and they are named', c == 1 and ('B: shared.c' in o), o)

# a lane that breaks the group
c, o = M('merge-2', '--tests', tests_log(), '--back', 'C')
c2, o2 = M('merge-2', '--tests', tests_log(), '--back', 'Z', '--not', 'x')
c3, o3 = M('merge-2', '--tests', tests_log(), '--back', 'C', '--not', 'the menu crashes')
ok('sent back without a reason, a lane that is not in this merge, or its files still in: refused', c == c2 == c3 == 1 and '--not' in o and 'Z is not one' in o2 and 'c.c' in o3, o + o2 + o3)
os.remove(os.path.join(GROUPED, 'c.c'))
c, o = M('merge-2', '--tests', tests_log(), '--back', 'C', '--not', 'the menu crashes')
x = state('ow')
ok('the broken lane is on the board again, the other one goes on in the group', c == 0 and x['items']['C-check-again']['stage'] == 'audit' and 'the menu crashes' in x['items']['C-check-again']['what'] and not x['items']['B-check'].get('landed')
   and not x['items']['C-check'].get('landed') and x['items']['merge-2']['lanes'] == ['B'] and os.path.exists(os.path.join(JOINED + '_lanes', 'C', 'c.c')) and not os.path.exists(os.path.join(JOINED + '_lanes', 'B')), o)
build('d1', 'one\nfrom a1\ntwo\nfrom d1, in the place of a2\nthree\n')   # D began from what A made, before B was in
go_all('ow')
[run('take', p, '--session', 'ow') for p, h in state('ow')['men'].items() if h['state'] == 'woken']
got = [hand_on(holder(i, 'ow'), 'ow')[1] for i in ('D-check', 'C-check-again')]
p = holder('merge-3', 'ow')
ok('nothing is left to build: the group, the repaired lane and D go into the new program together', state('ow')['items']['merge-3']['whole'] and state('ow')['items']['merge-3']['lanes'] == ['merge-2', 'C', 'D'], str(state('ow')['items']['merge-3']))
c, o = run('bring', p, 'merge-3', '--session', 'ow')
note('merge-3', 'merge')
write('shared.c', 'one\nfrom a1\ntwo\nfrom d1, in the place of a2\nthree\n', JOINED)
c2, o2 = done(p, 'merge-3', 'ow', '--tests', tests_log())
write('shared.c', 'one\ntwo\nfrom d1, in the place of a2\nthree\nfrom b1\n', JOINED)
c3, o3 = done(p, 'merge-3', 'ow', '--tests', tests_log())
ok('a file that two parts and the program before them changed: by hand, with both sides; a line that got lost is named', c == 0 and 'BY HAND' in o and 'shared.c: merge-2 has' in o and 'from A' in o and c2 == c3 == 1 and 'from b1' in o2 and 'from a1' in o3, o + o2 + o3)
write('shared.c', 'one\nfrom a1\ntwo\nfrom d1, in the place of a2\nthree\nfrom b1\n', JOINED)
c2, o2 = done(p, 'merge-3', 'ow', '--tests', tests_log())
x = state('ow')['items']
ok('all of them are in: what was checked in the group counts too; what D took out of A, which it was built on, may go', c2 == 0 and all(x[k].get('landed') for k in ('B-check', 'C-check-again', 'D-check')) and not os.path.exists(GROUPED), o2)
most, order, o = finish('ow')
c, o2 = report('ow')
x = state('ow')
ok('the repaired lane goes in with a later merge, and the round ends', x['items']['C-check-again']['landed'] and c == 0 and '4 tasks, put into' in o2 and '| C | done |' in o2, o + o2)
unlock()
os.remove(os.path.join(REAL, 'shared.c'))
[os.remove(os.path.join(JOINED, n)) for n in ('shared.c', 'c.c') if os.path.exists(os.path.join(JOINED, n))]

# a builder that needs another job: what works is in, the rest waits for whoever is last
builds('w1', 'w2', 'w3')
p = holder('w1')
join('w1', 'half.c')
write('half.c', 'the half that works\n')
note('w1', 'build')
c, o = done(p, 'w1', 'tj', '--after', 'w2')
x = state('tj')
ok('it joins what works and hands the rest back; its files are free again', c == 0 and x['items']['w1']['stage'] == 'build' and not holder('w1') and x['items']['w1']['after'] == ['w2'] and not x['turns'].get('w1')
   and x['joins'][-1]['job'] == 'w1', o)
ok('a half that was joined is no lost time', not any('w1 was begun before' in l[0] for l in x.get('lost', [])), str(x.get('lost')))
closed('w3', '--nothing', 'x')
note('w2', 'build')
q = holder('w2')
c, o = done(q, 'w2', 'tj', '--nothing', 'x')
ok('whoever finishes what it waited for goes on with it', 'JOB w1' in o and holder('w1') == q and 'w1.build.md' in o, o)
unlock()

# two tasks that need each other
on('ci')
start(T('A', 'B'), sid='ci', name='ci')
go_all('ci')
hand_on('Haiku-1', 'ci', T('p1', 'p2'))
note('B', 'scout', T('q1', after=['p1'], before=['p2']))
c, o = done('Haiku-1', 'B', 'ci')
ok('a part of A before a part of B before another part of A: refused, with the way out', c == 1 and 'circle' in o and '--open' in o, o)
unlock()

# ---- audit run 1
def lanes3(sid, **kw):
    """Three tasks with two parts each, every part with its builder."""
    on(sid)
    start(T('A', 'B', 'C'), sid=sid, name=sid, **kw)
    go_all(sid)
    for t in 'abc':
        hand_on('Haiku-1', sid, T(f'{t}1', f'{t}2'))
    go_all(sid)


def checked(t, sid):
    """Bring a lane to its check, and the check to an Opus."""
    for i in (f'{t.lower()}1', f'{t.lower()}2'):
        if state(sid)['items'].get(i, {}).get('stage') == 'build':
            hand_on(holder(i, sid), sid)
    go_all(sid)
    [run('take', p, '--session', sid) for p, h in state(sid)['men'].items() if h['state'] == 'woken']
    return holder(f'{t}-check', sid)


put_('gone.c', 'one\ntwo\n')
put_('back.c', 'the original\n')
put_('list.txt', 'back.c gone.c\n')
put_('other.txt', 'begone.c gone.cpp\n')
lanes3('a1')
hand_on(holder('a1', 'a1'), 'a1')
tick(cancel_q('A'), 'Yes', 'a1')
c, o = run('cancel', 'A', '--session', 'a1')
ok('a cancelled task: what was built of it is not checked or merged', c == 0 and item('a1', 'a1')['stage'] == 'cancelled' and 'A-check' not in state('a1')['items'] and 'TOO LATE' not in o, o)
lane('b1', 'gone.c', 'one\ntwo\nfrom B\n', 'a1')
lane('c1', '_deleted.txt', 'gone.c\n', 'a1')
c, o = run('amend', 'B-check', '--note', 'look at the lamp', '--session', 'a1')
c2, o2 = run('amend', 'Z-check', '--note', 'x', '--session', 'a1')
p = checked('B', 'a1')
ok('a note for a check that is not on the list yet waits for it; a check of no task: refused', c == 0 and c2 == 1 and 'B-check' not in o2 and item('B-check', 'a1').get('note') == 'look at the lamp', o + o2)
note('B-check', 'audit')
c, o = done(p, 'B-check', 'a1', '--owner', 'red or blue')
ok('a question for the user does not hold the lane up; it waits for the lane that is still being built', c == 0 and 'REST' in o and 'waits for the user: red or blue' in item('B-check', 'a1')['open'], o)
q = checked('C', 'a1')
c, o = run('amend', 'C-check', '--covered-by', 'B-check', '--session', 'a1')
run('release', q, '--session', 'a1')
c2, o2 = run('amend', 'C-check', '--covered-by', 'B-check', '--session', 'a1')
ok('nobody else did a check', c == c2 == 1 and 'nobody else did a check' in o2, o + o2)
go_all('a1')
[run('take', q, '--session', 'a1') for q, h in state('a1')['men'].items() if h['state'] == 'woken']
q = holder('C-check', 'a1')
c, o = hand_on(q, 'a1')
ok('the last lane is checked: both go into the new program', 'JOB merge-1' in o and item('merge-1', 'a1')['whole'] and item('merge-1', 'a1')['lanes'] == ['B', 'C'], o)
for a in ('merge-1', 'B', 'B-check'):
    tick(cancel_q(a), 'Yes', 'a1')
c, o = run('cancel', 'merge-1', '--session', 'a1')
c2, o2 = run('cancel', 'B', '--session', 'a1')
ok('a merge cannot be cancelled; a task that is being merged is too late, and that is said', c == 1 and 'only puts B, C together' in o and c2 == 0 and 'TOO LATE for B' in o2, o + o2)
q = holder('merge-1', 'a1')
c, o = run('bring', q, 'merge-1', '--session', 'a1')
ok('a file goes out and a list still names it: said at the merge, by its whole name only', 'STILL NAMED (1)' in o and 'list.txt names gone.c' in o and 'other.txt' not in o, o)
note('merge-1', 'merge')
c2, o2 = done(q, 'merge-1', 'a1', '--tests', tests_log())
os.remove(os.path.join(JOINED, 'gone.c'))
c3, o3 = done(q, 'merge-1', 'a1', '--tests', tests_log())
ok('one lane takes a file out that another changed: named, and refused until it is one or the other', 'one lane takes it out' in o and c2 == 1 and 'not both' in o2 and c3 == 0, o + o2 + o3)
finish('a1')
unlock()

def one_after(sid, *rest):
    """Tasks that wait until A is in the new program."""
    on(sid)
    start(T('A') + T(*rest, after=['A']), sid=sid, name=sid)
    go_all(sid)
    for t in ('a', *(i.lower() for i in rest)):
        hand_on('Haiku-1', sid, T(f'{t}1'))
    go_all(sid)


one_after('a2', 'B')
lane('a1', 'back.c', 'changed by A\n', 'a2')
p = checked('A', 'a2')
hand_on(p, 'a2')
hand_on(p, 'a2')
go_all('a2')
[run('take', q, '--session', 'a2') for q, h in state('a2')['men'].items() if h['state'] == 'woken']
lane('b1', 'back.c', 'the original\n', 'a2')
p = checked('B', 'a2')
c, o = hand_on(p, 'a2')
nap()
run('bring', p, 'merge-2', '--session', 'a2')
note('merge-2', 'merge')
write('back.c', 'the original\n', JOINED)
c2, o2 = done(p, 'merge-2', 'a2', '--tests', tests_log())
os.remove(os.path.join(JOINED, 'back.c'))
c3, o3 = done(p, 'merge-2', 'a2', '--tests', tests_log(), '--dropped', 'A had it wrong')
ok('a lane may put a file back to what it was: the new program then does not hold it', c == 0 and 'JOB merge-2' in o and c2 == 1 and 'same as the original' in o2 and c3 == 0, o + o2 + o3)
unlock()
os.makedirs(JOINED + '_lanes/A', exist_ok=True)
c, o = run('check', plan(T('A'), name='old.json', lessons='x'), '--session', 'a2')
shutil.rmtree(JOINED + '_lanes')
ok('lane copies of an earlier round: no chart on top of them', c == 1 and 'earlier round' in o, o)
[os.remove(os.path.join(REAL, n)) for n in ('gone.c', 'back.c')]

# ---- audit run 2
on('b2')
readme = os.path.join(HERE, '..', '..', '..', 'README.md')
if os.path.isfile(readme):
    cmds = {w for l in open(readme, encoding='utf8') if l.startswith('| `') and 'test_gate' not in l for w in re.findall(r'`(\w+)', l.split('|')[1])} - {'off', 'session', 'schedule', 'agents', 'protected'}
    no = [w for w in sorted(cmds) if call('Bash', 'b2', command=f'python "C:/Users/x/.claude/skills/bigboss/gate.py" {w} --session b2')[0]]
    ok('every command of the README may be run with the mode on', len(cmds) > 20 and 'report' in cmds and not no, f'{no} of {sorted(cmds)}')
own = tempfile.mkdtemp(prefix='bb-test-own-').replace(chr(92), '/')
atexit.register(lambda d=own: shutil.rmtree(d, ignore_errors=True))
os.makedirs(own + '/new')
start(T('A', 'B'), sid='b2', name='b2', joined=own + '/new', protected=[own, '!' + own + '/new'])
go_all('b2')
hand_on('Haiku-1', 'b2', T('m1', addon='Blender'))
hand_on('Haiku-1', 'b2', T('s1', screen=True))
o = ''.join(go_all('b2').values())
c = [call('Write', 'b2', file_path=f'{own}/{n}/x.c', content='x')[0] for n in ('new_lanes/A', 'new_work/m1', 'other')]
ok('the lanes and work copies beside an open folder of a protected one are open too', c == [0, 0, 2], str(c))
ok('a builder is told which add-on tool the job needs', 'NEEDS THE ADD-ON TOOL: Blender' in o and o.count('NEEDS THE ADD-ON') == 1, o)
hand_on(holder('m1', 'b2'), 'b2')
hand_on(holder('s1', 'b2'), 'b2')
crew('b2')
men = {h['for']: h['lane'] for h in state('b2')['men'].values() if h['model'] == 'opus'}
ok('the check of something seen on screen or made with an add-on tool gets a full helper', men == {'A-check': 'A+', 'B-check': 'B+'}, str(men))
unlock()

# ---- audit run 3
o = inside("""gate._dump('x-test.json', {'a': 1})
real, n = open, [0]
def busy(*a, **k):
    n[0] += 1
    if n[0] < 4: raise PermissionError('in use')
    return real(*a, **k)
builtins.open = busy
print(gate._load('x-test.json'), gate._load('nope.json'))
os.remove(os.path.join(gate.STATE, 'x-test.json'))""")
ok('a state file another process is swapping is read again, not taken for empty', o == "{'a': 1} {}", o)
one_after('a3', 'B', 'C')
nap()


def built(i, text, sid='a3'):
    """One builder's job on two.c, then its lane's check: who has the check."""
    p = holder(i, sid)
    note(i, 'build', [])
    run('join', p, i, 'two.c', '--session', sid)
    lane(i, 'two.c', text, sid)
    c, o = done(p, i, sid)
    assert c == 0, o
    go_all(sid)
    [run('take', q, '--session', sid) for q, h in state(sid)['men'].items() if h['state'] == 'woken']


built('a1', 'from A\n')
p = holder('A-check', 'a3')
hand_on(p, 'a3')
hand_on(p, 'a3')
go_all('a3')
built('b1', 'from A\nfrom B\n')
built('c1', 'from A\nfrom C\n')
with open(os.path.join(JOINED + '_lanes', 'B', 'pic.bin'), 'wb') as f:
    f.write(bytes(3_000_000))
p, q = holder('B-check', 'a3'), holder('C-check', 'a3')
note('B-check', 'audit')
note('C-check', 'audit')
done(q, 'C-check', 'a3')
c, o = done(p, 'B-check', 'a3')
m = state('a3')['men'][p]['item']
c, o = run('bring', p, m, '--session', 'a3')
write('two.c', 'from A\nfrom B\nfrom C\n', JOINED)
c2, o2 = run('bring', p, m, '--session', 'a3')
ok('`bring` run twice: what was merged by hand meanwhile stays', state('a3')['items'][m]['lanes'] == ['B', 'C'] and 'BY HAND' in o
   and open(os.path.join(JOINED, 'two.c')).read() == 'from A\nfrom B\nfrom C\n', o + o2)
o = inside("""gate._look_first(['done', sys.argv[2], sys.argv[3], '--session', 'a3'])
a, b = sys.argv[4] + '_lanes/B/pic.bin', sys.argv[4] + '/pic.bin'
a, b = os.path.join(sys.argv[4].replace(chr(92), '/') + '_lanes/B', 'pic.bin'), os.path.join(sys.argv[4].replace(chr(92), '/'), 'pic.bin')
real = open
def no(*a, **k): raise OSError('read again')
builtins.open = no
print(gate._equal(a, b))
builtins.open = real
with open(b, 'r+b') as f: f.seek(2900000); f.write(b'x')
os.utime(b, (1, 1))
print(gate._equal(a, b))
with open(b, 'r+b') as f: f.seek(2900000); f.write(bytes(1))""", p, m, JOINED)
ok('the big files of a merge are compared before the lock, and a changed one again', o.split() == ['True', 'False'], o)
note(m, 'merge')
c, o = done(p, m, 'a3', '--tests', tests_log())
ok('that merge goes in', c == 0, o)
ok('no half-written record is left', not [n for n in os.listdir(os.path.join(BOARD, 'jobs', 'joins')) if n.endswith('.tmp')])
unlock()

# ---- audit run 4
def one_lane(sid, *ids, **kw):
    on(sid)
    start(T('A', 'B'), sid=sid, name=sid, **kw)
    go_all(sid)
    hand_on('Haiku-1', sid, T(*ids))
    hand_on('Haiku-1', sid, T('b1'))
    go_all(sid)


FIN = ('--used', 'Start -> Menu -> it is blue', '--no-build', 'a test', '--session')
one_lane('a4', 'a1')
hand_on(holder('a1', 'a4'), 'a4')
o = crew('a4')
json.dump({'haiku': [1], 'sonnet': [10], 'opus': [10]}, open(os.path.join(ST, 'times-lanes.json'), 'w'))
p = holder('b1', 'a4')
note('b1', 'build', [])
c, o = done(p, 'b1', 'a4', '--covered-by', 'a1')
go_all('a4')
[run('take', q, '--session', 'a4') for q, h in state('a4')['men'].items() if h['state'] == 'woken']
o = crew('a4')
ok('only checks left: a check and a merge of 10 measured minutes', 'ABOUT 20 MIN LEFT' in o, o)
p, q = holder('A-check', 'a4'), holder('B-check', 'a4')
c2, o2 = hand_on(q, 'a4')
hand_on(p, 'a4')
run('bring', p, 'merge-1', '--session', 'a4')
note('merge-1', 'merge')
c, o = done(p, 'merge-1', 'a4', '--tests', 'none: a mod of two files')
c3, o3 = run('final', '--tests', 'none: I say so', '--used', 'Start -> it is blue', '--no-build', 'x', '--session', 'a4')
c4, o4 = run('final', *FIN, 'a4')
fin = state('a4').get('final', {})
ok('a program without tests can end its round, in the words of its merge', c == c2 == 0 and c3 == 1 and c4 == 0 and fin['tests'] == 'none: a mod of two files', o + o2 + o3 + o4)
shutil.rmtree(JOINED)
[run('waste', w, '--cause', 'plan', '--why', 'x', '--now', 'y', '--session', 'a4') for w in ('W1', 'W2')]
c, o = run('round', 'end', '--nothing-lost', 'none', '--session', 'a4')
ok('the report says no tests and why, and which job covered a task', c == 0 and 'tests none: a mod of two files' in o and '| B | covered by a1 |' in o, o)
os.makedirs(JOINED, exist_ok=True)

st = json.load(open(os.path.join(ST, 'stamp.json')))   # the first round came from another plan file, or the new chart would take its place
next(x for x in st['plans'] if x['session'] == 'a4')['plan'] += '.first'
json.dump(st, open(os.path.join(ST, 'stamp.json'), 'w'))
on('a4')   # the same session, the same task names, a second round
start(T('A', 'B'), sid='a4', name='a4b.', words='second')
n = len([x for x in json.load(open(os.path.join(ST, 'stamp.json')))['plans'] if x['session'] == 'a4'])
tick(cancel_q('A'), 'Yes', 'a4')
c, o = run('cancel', 'A', '--session', 'a4')
ok('a cancel looks at the open round only, not at one of this session that ended', n == 2 and c == 0 and 'TOO LATE' not in o, f'{n} plans. {o}')
unlock()

one_after('a5', 'B')
hand_on(holder('a1', 'a5'), 'a5')
go_all('a5')
p = holder('A-check', 'a5')
hand_on(p, 'a5')
hand_on(p, 'a5')
go_all('a5')
[run('take', q, '--session', 'a5') for q, h in state('a5')['men'].items() if h['state'] == 'woken']
p = holder('b1', 'a5')
note('b1', 'build', [])
done(p, 'b1', 'a5', '--nothing', 'it was fine already')
go_all('a5')
[run('take', q, '--session', 'a5') for q, h in state('a5')['men'].items() if h['state'] == 'woken']
q = holder('B-check', 'a5')
nap()
c, o = hand_on(q, 'a5')
c2, o2 = run('final', *FIN, 'a5')
c3, o3 = run('final', '--tests', tests_log(), *FIN, 'a5')
ok('a merge that others waited for ran only a part of the tests: the final audit asks for all of them', c == 0 and c2 == 1 and 'run all of them' in o2 and c3 == 0, o + o2 + o3)
unlock()

# ---- audit run 5
on('a6')
start(T('A') + T('B', after=['A']), sid='a6', name='a6')
go_all('a6')
hand_on('Haiku-1', 'a6', T('a1'))
hand_on('Haiku-1', 'a6', T('b1'))
go_all('a6')
hand_on(holder('a1', 'a6'), 'a6')
go_all('a6')
p = holder('A-check', 'a6')
hand_on(p, 'a6')
run('bring', p, 'merge-1', '--session', 'a6')
os.remove(os.path.join(JOINED, 'a1.c'))
note('merge-1', 'merge')
c, o = done(p, 'merge-1', 'a6', '--tests', tests_log(), '--back', 'A', '--not', 'it crashes')
tick(cancel_q('A'), 'Yes', 'a6')
c2, o2 = run('cancel', 'A', '--session', 'a6')
p = holder('A-check-again', 'a6')
if p:
    done(p, 'A-check-again', 'a6')
o3 = crew('a6')
ok('a lane that was sent back can be cancelled: not too late, and the task after it starts', c == c2 == 0 and 'TOO LATE' not in o2 and 'for b1' in o3, o + o2 + o3)
unlock()

# the light helper
nest = tempfile.mkdtemp(prefix='bb-test-nest-')
atexit.register(lambda: shutil.rmtree(nest, ignore_errors=True))
os.makedirs(os.path.join(nest, 'skills', 'bigboss'))
os.makedirs(os.path.join(nest, 'agents'))
shutil.copy(GATE, os.path.join(nest, 'skills', 'bigboss'))
open(os.path.join(nest, 'agents', 'bigboss-helper.md'), 'w').write('x')
keep, GATE = GATE, os.path.join(nest, 'skills', 'bigboss', 'gate.py')
on('li')
start(T('A'), sid='li', name='li')
o = crew('li')
c, o2 = launch('Haiku-1', 'haiku', 'li')
c2, o3 = run(stdin=json.dumps({'tool_name': 'Agent', 'session_id': 'li', 'tool_input': {'description': 'Haiku-1', 'model': 'haiku', 'effort': 'medium', 'prompt': 'start', 'subagent_type': 'bigboss-helper'}}))
ok('the light helper is there: the launch names it, and another kind is refused', 'Haiku-1 (haiku, medium, bigboss-helper)' in o and c == 2 and 'subagent_type bigboss-helper' in o2 and c2 == 0, o + o2 + o3)
run('take', 'Haiku-1', '--session', 'li')
hand_on('Haiku-1', 'li', T('x1') + T('x2', addon='Blender'))
o = crew('li')
os.makedirs(os.path.join(nest, '.claude-plugin'))
o2 = crew('li')
run('release', 'Sonnet-1', '--unknown-type', '--session', 'li')
o3 = crew('li')
ok('a job that needs an add-on tool gets a full helper; installed as a plugin the light one has the longer name; an app that does not know it: full ones for the rest of the round',
   'medium, bigboss-helper) for x1' in o and 'medium, general-purpose) for x2' in o and 'bigboss:bigboss-helper) for x1' in o2 and 'bigboss-helper' not in o3 and 'for x1' in o3, o + o2 + o3)
GATE = keep
unlock()
# ---- everybody writes at once, against shared info; groups are merged side by side (2026-12-23)
def wake(sid):
    """Launch who is named, and let the woken ones come."""
    got = go_all(sid)
    for p, h in state(sid)['men'].items():
        if h['state'] == 'woken':
            got[p] = run('take', p, '--session', sid)[1]
    return got


on('sh')
start(T('A', 'B', 'C', 'D'), sid='sh', name='sh')
go_all('sh')
hand_on(holder('A', 'sh'), 'sh', T('a1', gives='light(x): float, 0 to 1'))
hand_on(holder('B', 'sh'), 'sh', T('b1', uses=['A']) + T('b2'))
p = holder('C', 'sh')
got = wake('sh')
ok('while a task is not scouted, only the job that shares nothing starts', 'JOB b2 ' in str(got) and 'JOB a1' not in str(got) and 'JOB b1' not in str(got), str(got))
hand_on(p, 'sh', T('c1', after=['a1']))
p = holder('D', 'sh')
hand_on(p, 'sh', T('d1'))
got = wake('sh')
t = holder('shared-info', 'sh')
o = next((g for g in got.values() if 'JOB shared-info' in g), '')
ok('all scouted: one Opus reads what the lanes share, both sides and the waits in one list; whoever shares nothing goes on', t and t.startswith('Opus') and 'a1 (A): a1 is built | gives: light(x): float, 0 to 1' in o
   and 'uses: A' in o and 'AFTER: a1' in o and 'd1 (D)' not in o and holder('d1', 'sh') and not holder('a1', 'sh') and not holder('b1', 'sh'), str(got))
note('shared-info', 'tie')
c, o = done(t, 'shared-info', 'sh')
ok('no example that both sides can test: the reading is not done', c == 1 and 'NO EXAMPLE: a1' in o, o)
c, o = run('share', t, 'shared-info', 'a1', 'light(x, y): float, 0 to 1, linear. Example: light(0, 0) -> 0.5', '--session', 'sh')
c2, o2 = run('share', t, 'shared-info', 'c1', '--free', '--session', 'sh')
c3, o3 = run('share', t, 'shared-info', 'nope', 'x', '--session', 'sh')
c4, o4 = run('share', holder('d1', 'sh'), 'd1', 'a1', 'mine now', '--session', 'sh')
ok('it corrects the info and takes away a wait nobody needs; an unknown job, or a builder about a job of others: refused', c == c2 == 0 and c3 == c4 == 1 and 'starts with the others' in o2 and item('c1', 'sh')['after'] == []
   and 'a1' in item('c1', 'sh')['uses'], o + o2 + o3 + o4)
c, o = hand_on(t, 'sh')
got = str(wake('sh')) + o
ok('then all of them build at the same time, and each is shown what it builds on', all(holder(i, 'sh') for i in ('a1', 'b1', 'b2', 'c1', 'd1')) and got.count('SHARED INFO YOU USE, made by a1: light(x, y): float, 0 to 1, linear') == 2
   and got.count('SHARED INFO OF YOUR JOB') == 1 and got.count('THE EXAMPLE in the shared info') == 3, got)
c, o = run('join', holder('c1', 'sh'), 'c1', 'c1.c', '--session', 'sh')
nap()
c2, o2 = run('share', holder('a1', 'sh'), 'a1', 'a1', 'light(x, y): half float', '--session', 'sh')
c3, o3 = run('join', holder('b1', 'sh'), 'b1', 'b1.c', '--session', 'sh')
c4, o4 = run('join', holder('b1', 'sh'), 'b1', 'b1.c', '--session', 'sh')
ok('the maker changes it: whoever builds on it reads the new one before joining, once', c == c2 == c4 == 0 and c3 == 1 and 'b1, c1' in o2 and 'a1 now gives: light(x, y): half float' in o3 and 'YOURS' in o4, o + o2 + o3 + o4)
note('c1', 'build')
done(holder('c1', 'sh'), 'c1', 'sh')
got = str(wake('sh'))
ok('one that was built before the change: its checker is told, and what its lane still needs from others', 'SHARED INFO THAT CHANGED TOO LATE' in got and 'c1 was built before that' in got
   and 'NEEDED FROM OUTSIDE, not here yet, so its stand-in stays: a1 (A): light(x, y): half float [used by c1]' in got, got)
ok('the shared info lies on the board', 'a1 (A): light(x, y): half float' in open(os.path.join(BOARD, 'SHARED.md')).read())
most, order, o = finish('sh')
x = state('sh')['items']
ok('the round ends: two groups side by side, then one last merge of both', 'ALL JOBS ARE JOINED' in o and [k for k, it in x.items() if it.get('whole')] == ['merge-3'] and x['merge-3']['last'] and x['merge-3']['of'] == ['merge-1', 'merge-2'], o + str(order))
c, o = report('sh')
ok('the report says how the parts fitted', '**Seams:** 0 of 4 lanes sent back; 0 things did not fit together, 0 of them found in the first merges; loose ends: 1 (NO EXAMPLE: a1' in o, o)
ok('the reading of the shared info is no task and has its own row in the time table', c == 0 and '| shared-info | done' not in o and '| agreeing on the shared info |' in o and '4 tasks, put into' in o, o)
unlock()

on('sl')
start(T('A', 'B', 'C'), sid='sl', name='sl')
go_all('sl')
hand_on('Haiku-1', 'sl')   # A is there already: its Opus checks it, and rests
hand_on(go_all('sl') and holder('A-check', 'sl'), 'sl')
hand_on('Haiku-1', 'sl', T('b1', gives='y') + T('b2'))
hand_on('Haiku-1', 'sl', T('c1', uses=['B']))
o = crew('sl')
c, o2 = run('take', 'Opus-1', '--session', 'sl')
ok('an Opus of another lane that rests is woken to read the shared info, and gets it', 'Opus-1 (for shared-info)' in o and 'JOB shared-info' in o2, o + o2)
unlock()

# loose ends of the shared info
on('lu')
start(T('A', 'B'), sid='lu', name='lu')
go_all('lu')
hand_on('Haiku-1', 'lu', T('a1', gives='a lamp module'))
hand_on('Haiku-1', 'lu', T('b1'))
wake('lu')
ok('something is made and nobody names it: one Opus reads it, though no lane says it needs another', holder('shared-info', 'lu') and not holder('a1', 'lu') and holder('b1', 'lu'), str(state('lu')['items']))
unlock()
on('lo')
start(T('A', 'B', 'C'), sid='lo', name='lo')
go_all('lo')
hand_on('Haiku-1', 'lo', T('a1', files=['src/x.c:12']))   # B needs it, and it does not say what it gives
hand_on('Haiku-1', 'lo', T('b1', uses=['A'], files=['C:/p/src/x.c']))
hand_on('Haiku-1', 'lo', T('c1', gives='a lamp module'))   # and nobody turns this one on
got = wake('lo')
t = holder('shared-info', 'lo')
o = got[t]
ok('needed and not made, made and not used: the gate finds both, and none of the two sides starts', 'NEEDED, NOT MADE: A does not say what it gives, and b1 builds on it' in o and 'MADE, NOT USED: c1 gives "a lamp module"' in o
   and list(got) == [t] and 'a1 (A)' in o.split('THE LIST')[1], o)
note('shared-info', 'tie')
c, o = done(t, 'shared-info', 'lo')
S_ = lambda *a: run('share', t, 'shared-info', *a, '--session', 'lo')
c1, o1 = S_('b1', '--uses', 'nobody')
c2, o2 = S_('a1', 'go(n): int. Example: go(2) -> 4')
c3, o3 = S_('b1', '--uses', 'A,c1')
c4, o4 = done(t, 'shared-info', 'lo')
c5, o5 = S_('c1', 'none')
ok('it is not done while a loose end is left; an unknown user: refused; info given, a user named, or "none" settles each', c == c1 == c4 == 1 and 'loose ends' in o and 'SHARE REFUSED' in o1 and c2 == c3 == c5 == 0
   and 'NO EXAMPLE: c1' in o4 and 'a1' not in o4, o + o1 + o2 + o3 + o4 + o5)
c, o = done(t, 'shared-info', 'lo')
ok('b1 names c1, which gives nothing now: a loose end again', c == 1 and 'c1 does not say what it gives' in o, o)
S_('b1', '--uses', 'A')
c, o = done(t, 'shared-info', 'lo')
wake('lo')
ok('all settled: everybody builds', c == 0 and all(holder(i, 'lo') for i in ('a1', 'b1', 'c1')), o)
run('share', holder('c1', 'lo'), 'c1', 'c1', 'late(z). Example: late(1) -> 2', '--session', 'lo')
hand_on(holder('c1', 'lo'), 'lo')
hand_on(holder('a1', 'lo'), 'lo')
hand_on(holder('b1', 'lo'), 'lo')
wake('lo')
for i in 'ABC':
    hand_on(holder(f'{i}-check', 'lo'), 'lo')
wake('lo')
p = holder('merge-1', 'lo')
o = run('take', p, '--session', 'lo')[1]
run('bring', p, 'merge-1', '--session', 'lo')
note('merge-1', 'merge')
f = os.path.join(BOARD, 'jobs', 'merge-1.merge.md')
open(f, 'w').write('RESULT: done, and here is why')
c, o2 = done(p, 'merge-1', 'lo', '--tests', tests_log())
open(f, 'w').write('RESULT: done, and here is why\nSEAM FAULTS: 2, both in the lamp')
c3, o3 = done(p, 'merge-1', 'lo', '--tests', tests_log())
ok('a merge says how many things did not fit; a loose end that came late is shown to the last one, not to a group', 'LOOSE END' not in o and 'LOOSE END' in o3 and 'MADE, NOT USED: c1' in o3 and c == 1 and 'SEAM FAULTS' in o2 and c3 == 0, o + o2 + o3)
finish('lo')
c, o = report('lo')
o = o[o.index('**Seams:**'):][:420]
ok('faults, loose ends and shared files are counted in the report', '2 things did not fit together, 2 of them found in the first merges; loose ends: 1 (MADE, NOT USED: c1' in o and 'files of more than three lanes: none; a typical lane shares files with 0 others' in o, o)
unlock()

# nine lanes: groups of three side by side, one last merge
on('gr')
nine = 'ABCDEFGHI'
start(T(*nine), sid='gr', name='gr')
go_all('gr')
for k in range(9):
    p = next(p for p, h in state('gr')['men'].items() if h.get('item') in tuple(nine))
    hand_on(p, 'gr', T(f'{state("gr")["men"][p]["item"].lower()}1'))
wake('gr')
for i in nine.lower():
    hand_on(holder(f'{i}1', 'gr'), 'gr')
wake('gr')
for i in nine:
    hand_on(holder(f'{i}-check', 'gr'), 'gr')
wake('gr')
x = state('gr')['items']
now = [k for k, it in x.items() if it['stage'] == 'merge' and it.get('holder')]
ok('nine checked lanes: three merges at work at the same moment, none into the new program yet', len(now) >= 3 and not any(x[k]['whole'] for k in now) and not os.listdir(JOINED), str({k: (x[k]['lanes'], x[k].get('holder')) for k in now}))
broken = now[0]
bad = next(t for t in x[broken]['lanes'] if t in nine)
p = x[broken]['holder']
run('bring', p, broken, '--session', 'gr')
os.remove(os.path.join(JOINED + '_lanes', broken, f'{bad.lower()}1.c'))
note(broken, 'merge')
c, o = done(p, broken, 'gr', '--tests', tests_log(), '--back', bad, '--not', 'wrong format')
others = [k for k in now[1:]]
c2 = [hand_on(state('gr')['items'][k]['holder'], 'gr')[0] for k in others]
ok('one lane is broken: only that one goes back, the merges beside it go on', c == 0 and item(f'{bad}-check-again', 'gr')['stage'] == 'audit' and c2 == [0] * len(others), o)
run('release', state('gr')['items'][f'{bad}-check-again'].get('holder') or 'nobody', '--session', 'gr')   # and its repairer vanishes
most, order, o = finish('gr')
x = state('gr')['items']
ok('all nine are in the new program, and no folder of a lane or group is left', 'ALL JOBS ARE JOINED' in o and sorted(os.listdir(JOINED)) == [f'{i}1.c' for i in nine.lower()] and not (os.path.isdir(JOINED + '_lanes') and os.listdir(JOINED + '_lanes'))
   and sum(bool(it.get('whole')) for it in x.values()) <= 2 and all(len(it['lanes']) <= 3 and not any(t.startswith('merge-') for t in it['lanes']) for it in x.values() if 'lanes' in it and not it['whole']), o + str(os.listdir(JOINED)))
unlock()

o = inside("""gate._unproven = lambda x: None
row = lambda t, **k: {'from': t, 'stage': 'done', 'after': [], 'log': [], 'what': '', 'words': '', 'files': [], **k}
items = {t: row(t) for t in 'ABCDEFGHIJ'}
items.update({t + '-check': row(t, of=[t]) for t in 'ABCDEFGHIJ'})
x, rounds = {'items': items, 'joined': sys.argv[1] + '/none'}, []
while True:
    gate._board(x)
    new = [k for k, it in items.items() if it['stage'] == 'merge']
    if not new: break
    rounds.append([len(items[k]['of']) for k in new])
    for k in new:
        items[k]['stage'] = 'done'
        for c in gate._checks(items, k) if items[k]['whole'] else (): items[c]['landed'] = True
print(rounds)""")
ok('ten lanes ready at once: groups of at most three side by side, then one last merge of all groups', json.loads(o) in ([[3, 3, 3], [4]], [[3, 3, 2], [5]], [[3, 3, 3, 1], [4]]), o)

# faults of round pt19
builds('v1', 'v2', 'v3', 'v4')
r = subprocess.run([sys.executable, GATE, 'join', holder('v1'), 'v1', 'v1.c', '--session', 'tj'], capture_output=True, text=True)
c, o = closed('v1')
ok('a turn that put nothing into the lane is no join, and the work copy stays', 'YOURS' in r.stdout and c == 1 and 'nothing of your job is in the lane copy' in o and item('v1')['stage'] == 'build', o)
c, o = closed('v1', '--nothing', 'it was there already')
ok('it changes nothing after all: --nothing', c == 0, o)
join('v2', 'v2.c')
closed('v2', '--not', 'the lamp')
closed('v3', '--nothing', 'x')
c, o = run('amend', 'v2', '--settled', 'v3 did the lamp', '--session', 'tj')
c2, o2 = run('amend', 'v3', '--settled', 'x', '--session', 'tj')
ok('an open point that was settled later is off the report; nothing open: refused', c == 0 and not item('v2').get('open') and c2 == 1 and 'no open point' in o2, o + o2)
log = tests_log()
c, o = run('wait', log)
ok('`wait` ends with the exit code of the log', c == 0 and 'EXIT 0' in o, o)
c = [call('Bash', 'tj', command=q)[0] for q in ('find / -name x.c', 'find C:/ -name x.c', 'find ~ -name x', 'find ./src -name x.c', 'find C:/game/src -name x', 'ls -R src')]
c2 = call('PowerShell', 'tj', command='Get-ChildItem C:\\ -Recurse -Filter x.c')[0]
ok('a search through a whole drive is refused in a round, one in a folder is not', c == [2, 2, 2, 0, 0, 0] and c2 == 2, f'{c} {c2}')
unlock()
shutil.rmtree(JOINED + '_lanes')   # an unfinished round leaves its lanes, and no chart goes on top of them

# ---- small enough for one agent (2026-12-22)
unlock()
on('sm')
small = lambda *n, **kw: run('check', plan([{'id': f'S{k}', 'what': 'x', **({'steps': v} if v else {})} for k, v in enumerate(n)], name='sm.json', lessons='x', sized=False, **kw), '--session', 'sm')
c, o = small(3, 4)
c2, o2 = small(4, 4)
c3, o3 = small(4, 0)
ok('seven changes in all: refused, one agent does them', c == 1 and 'TOO SMALL FOR BIG BOSS: 7 changes' in o and 'CHART READY' not in o, o)
ok('eight: the chart', c2 == 0 and 'CHART READY' in o2, o2)
ok('a task nobody counted: refused', c3 == 1 and '"steps" is missing for S1' in o3, o3)
start(T('A', 'B'), sid='sm', name='sm1')
go_all('sm')
c, o = hand_on('Haiku-1', 'sm', [row('s1', 3)])
ok('one task is still to be counted: the round goes on', 'small' not in state('sm'), o)
c, o = hand_on('Haiku-1', 'sm', [row('s2', 4)])
o2 = crew('sm')
ok('the scouts count seven or fewer in all: nobody builds, and the jobs are named', 'TOO SMALL FOR BIG BOSS' in o2 and 's1: change s1' in o2 and not named(o2) and all(h['model'] == 'haiku' for h in state('sm')['men'].values()), o + o2)
c, o = run('round', 'end', '--session', 'sm')
ok('that round ends without an audit or a report', c == 0 and 'nothing was built' in o and 'sm' not in json.load(open(os.path.join(ST, 'round.json')))['working'], o)
start(T('A', 'B'), sid='sm', name='sm2')
go_all('sm')
hand_on('Haiku-1', 'sm', [row('u1', 4)])
hand_on('Haiku-1', 'sm', [row('u2', 4)])
ok('eight counted: the round goes on', 'small' not in state('sm') and 'TOO SMALL' not in crew('sm'), crew('sm'))
unlock()
# ---- round r11 (2026-12-22)
def mark(i, text, stage='audit'):
    with open(os.path.join(BOARD, 'jobs', f'{i}.{stage}.md'), 'w') as f:
        f.write('RESULT: done, and here is why\n' + text)


# 1: the last level decides
builds('v1', 'v2', 'v3', 'v4', 'v5')
for i in ('v1', 'v2', 'v5'):
    join(i, f'{i}.c')
closed('v1')
closed('v2', '--open', 'the page look on a quiet PC ' + 'and so on ' * 40)
c, o = closed('v3', '--covered-by', 'v4')
c2, o2 = closed('v3', '--covered-by', 'v1')
join('v4', 'v4.c')
closed('v4', '--open', 'one', '--closes', 'v2')
closed('v5')
finish('tj')
c3, o3 = report()
ok('covered by a job that is not joined yet: refused; by a joined one: taken, without a turn', c == 1 and '--after v4' in o and c2 == 0, o + o2)
ok('all joined, small points left: the task is done, not "not done"', c3 == 0 and re.search(r'\| A \| done, 1 open point \| 6 \|', o3) and 'not done' not in o3.split('**Time')[0], o3)
ok('open points and covered jobs have a short list of their own', '**Open points:**\n- v4: one\n' in o3 and '**Covered by another job:**\n- v3 by v1' in o3, o3)
unlock()
sys.path.insert(0, tmp)
import gate as G
J = lambda **k: {'stage': 'done', 'log': [{'stage': 'build'}, {'stage': 'audit'}], **k}
ok('each verdict by itself', [G._verdict(j) for j in (
    J(), J(open='build: x', short=True), J(open='audit: x', short=True), J(open='audit: x'), J(covered='a'), J(stage='owner', open='waits'), J(stage='cancelled'))]
   == ['done', 'not done', 'not done', 'open', 'covered', 'owner', 'cancelled'])
ok('a long point is cut to one line', len(G._brief('audit: ' + 'word ' * 100)) <= 160)

# 2: the final audit is proven
builds('e1')
join('e1', 'e.c')
write('e.c', 'x')
closed('e1')
finish('tj', prove=False)
log, exe = os.path.join(BOARD, 'tests.log'), os.path.join(BOARD, 'app.exe')
F2 = lambda *a: run('final', *a, '--session', 'tj')
USED = 'Start -> Rooms -> Place -> the room stands there'
c, o = run('round', 'end', '--session', 'tj', '--nothing-lost', 'x')
ok('round end without the final audit: refused', c == 1 and 'final audit is not proven' in o, o)
open(log, 'w').write('212 passed so far\n')
open(exe, 'w').write('x')
c, o = F2('--tests', log, '--used', USED, '--built', exe)
ok('the tests still run: no proof', c == 1 and 'still running' in o, o)
open(log, 'w').write('2 failed\nEXIT 1\n')
c, o = F2('--tests', log, '--used', USED, '--built', exe)
open(log, 'w').write('all passed\nEXIT 0\n')
c2, o2 = F2('--tests', log, '--used', 'page.evaluate(place)', '--built', exe)
c3, o3 = F2('--tests', log, '--used', USED)
os.utime(exe, (time.time() - 9000,) * 2)
c4, o4 = F2('--tests', log, '--used', USED, '--built', exe)
ok('failed tests, a script instead of clicks, no build, an old build: refused', c == c2 == c3 == c4 == 1 and 'EXIT 1' in o and 'script call' in o2 and '--built' in o3 and 'not rebuilt' in o4, o + o2 + o3 + o4)
open(exe, 'w').write('new')
c, o = F2('--tests', log, '--used', USED, '--built', exe)
write('e.c', 'fixed', JOINED)
open(os.path.join(JOINED, 'new.c'), 'w').write('one more file')
nap()
c2, o2 = F2('--tests', log, '--used', USED, '--built', exe)
again = os.path.join(BOARD, 'again.log')
open(again, 'w').write('two of them\nEXIT 1\n')
c3, o3 = F2('--tests', log, '--again', again, '--used', USED, '--built', exe)
open(again, 'w').write('two of them\nEXIT 0\n')
os.utime(again, (time.time() - 60,) * 2)
c4, o4 = F2('--tests', log, '--again', again, '--used', USED, '--built', exe)
ok('files changed after the last merge: named, and their tests have to run again, to the end and after the change', c == 0 and c2 == c3 == c4 == 1 and 'e.c' in o2 and 'new.c' in o2 and '--again' in o2
   and 'ran again ended with EXIT 1' in o3 and 'older than the last change' in o4, o + o2 + o3 + o4)
open(again, 'w').write('two of them\nEXIT 0\n')
open(log, 'w').write('2 failed\nEXIT 1\n')
c, o = F2('--tests', log, '--again', again, '--used', USED, '--built', exe)
got = state('tj')['final']['tests']
ok('one full run that failed, then only what failed and what changed: taken, and the report says so', c == 0 and 'EXIT 1; then 2 files changed (' in got and 'new.c' in got and got.endswith('ran again: EXIT 0'), o + got)
os.remove(os.path.join(JOINED, 'new.c'))
write('e.c', 'x', JOINED)
open(log, 'w').write('all passed\nEXIT 0\n')
c, o = F2('--tests', log, '--used', USED, '--built', exe)
ok('finished tests, real clicks, a new build: taken', c == 0, o)
os.utime(os.path.join(JOINED, 'e.c'), (time.time() + 60,) * 2)
c, o = run('round', 'end', '--session', 'tj', '--nothing-lost', 'x')
os.utime(os.path.join(JOINED, 'e.c'), (time.time() - 60,) * 2)
c2, o2 = report()
ok('a fix after the tests: they are run again before the round ends', c == 1 and 'changed at' in o and c2 == 0, o + o2)
ok('the report says what the final audit was', 'tests ended with EXIT 0' in o2 and 'the room stands there' in o2, o2)
unlock()

# 5: folders nobody may change
own = tempfile.mkdtemp(prefix='bb-test-owner-')
atexit.register(lambda: shutil.rmtree(own, ignore_errors=True))
os.makedirs(os.path.join(own, 'ours'))
for n in range(3):
    open(os.path.join(own, f'm{n}.bin'), 'w').write('model')
p = plan(T('A'), name='pf.json', lessons='x', protected=None)
on('tp')
c, o = run('check', p, '--session', 'tp')
c2, o2 = run('check', plan(T('A'), name='pf.json', lessons='x', protected=[own + '/nope']), '--session', 'tp')
c3, o3 = run('check', plan(T('A'), name='pf.json', lessons='x', protected=[os.path.dirname(JOINED)]), '--session', 'tp')
ok('a plan that does not say what is protected, names no folder, or protects the test copy: refused', c == c2 == c3 == 1 and 'protected' in o and 'is no folder' in o2 and 'lies in the protected' in o3, o + o2 + o3)
start(T('A'), sid='tp', name='tp', protected=[own, '!' + own + '/ours'])
go_all('tp')
hand_on('Haiku-1', 'tp', T('w1', 'w2'))
go_all('tp')
open(os.path.join(own, 'ours', 'new.bin'), 'w').write('x')
time.sleep(1.1)
c, o = hand_on(holder('w1', 'tp'), 'tp')
ok('a change in the part that was left out: nothing happens', c == 0 and 'STOPPED' not in o, o)
keep_t = os.stat(os.path.join(own, 'm1.bin'))
subprocess.run([sys.executable, '-c', f'open(r"{own}/m1.bin", "w").write("other model")'])   # from inside a program: no command names it
w2 = holder('w2', 'tp')
c, o = hand_on(w2, 'tp')
ok('a program wrote into a protected folder: the round stops, with the file and the job that was running', c == 1 and 'ROUND STOPPED' in o and 'm1.bin (changed)' in o and f'w2 ({w2})' in o
   and 'w1 (' not in o, o)
o = crew('tp')
c, o2 = run('take', w2, '--session', 'tp')
c3, o3 = run('round', 'end', '--session', 'tp', '--nothing-lost', 'x')
ok('nothing is launched, handed out or ended, and the user is asked', 'LAUNCH' not in o and 'Keep the change?' in o and c == c3 == 1 and 'STOPPED' in o2, o + o2 + o3)
with open(os.path.join(own, 'm1.bin'), 'w') as f:
    f.write('model')
os.utime(os.path.join(own, 'm1.bin'), ns=(keep_t.st_atime_ns, keep_t.st_mtime_ns))
o = crew('tp')
c, o2 = run('take', w2, '--session', 'tp')
ok('put back as it was: the round goes on, and the one that stopped is woken for its job', 'STOPPED' not in o and f'{w2} (for w2)' in o and 'JOB w2' in o2, o + o2)
os.remove(os.path.join(own, 'm2.bin'))
o = crew('tp')
tick('Files in a protected folder changed. Keep the change?', 'Yes', 'tp')
o2 = crew('tp')
c, o3 = hand_on(w2, 'tp')
ok('the user keeps the change: the round goes on from there', 'm2.bin (gone)' in o and 'STOPPED' not in o2 and c == 0, o + o2 + o3)
c, o = call('Write', 'tp', file_path=os.path.join(own, 'm0.bin'), content='x')
c2, o2 = call('Read', 'tp', file_path=os.path.join(own, 'm0.bin'))
ok('an edit tool there: refused at once; reading is fine', c == 2 and 'may not change' in o and c2 == 0, o + o2)
unlock()

# 3: no long command in a turn
builds('h1', 'h2')
p1 = holder('h1')
as_ = lambda who, cmd, **k: run(stdin=json.dumps({'tool_name': 'Bash', 'session_id': 'tj', 'agent_id': who, 'tool_input': {'command': cmd, **k}}))
as_('ag1', f'python "{GATE}" take {p1} --session tj'.replace(tmp, 'C:/x/skills/bigboss'))
c0, o0 = as_('ag1', 'npm test', timeout=600000)
join('h1', 'x.c')
c, o = as_('ag1', 'npm test', timeout=600000)
c2, o2 = as_('ag1', 'npm test', run_in_background=True)
c3, o3 = as_('ag1', 'npm test -- one', timeout=120000)
c4, o4 = as_('ag2', 'npm test', timeout=600000)
ok('a long test while it holds files of the test copy: refused; before that, a short one, or another helper: not', c == c2 == 2 and '--later' in o and c0 == c3 == c4 == 0, o0 + o + o2 + o3 + o4)
write('x.c', 'x')
closed('h1', '--later', 'npm test')
join('h2', 'x.c')
closed('h2', '--later', 'npm test')
go_all('tj')
merge = hand_on('Opus-1', 'tj')[1]
run('bring', 'Opus-1', 'merge-1', '--session', 'tj')
note('merge-1', 'merge')
c2, o2 = done('Opus-1', 'merge-1', 'tj', '--tests', 'none: x')
c3, o3 = run('final', '--used', 'Start -> it is blue', '--no-build', 'x', '--session', 'tj')
ok('the final audit cannot skip a test somebody left for the end', c2 == 0 and c3 == 1 and 'tests were left for the end: npm test.' in o3, o2 + o3)
ok('the long tests are listed once, for the main session and not for the merge', 'npm test' not in merge and open(os.path.join(BOARD, 'jobs', 'WHOLE.open.md')).read().count('npm test') == 1, merge)
finish('tj')
unlock()

# 4 and 7: clicks, and x of y
builds('s1', 's2', 's3')
edit('tj', lambda x: x['items']['s3'].update(items=4967))
mark('s3', 'x', 'build')
join('s3', 's3.c')
c, o = done(holder('s3'), 's3', 'tj')
c2, o2 = done(holder('s3'), 's3', 'tj', '--count', '65')
ok('a job of 4,967 things: the count is asked for, and 65 of them is not done', c == 1 and '--count' in o and c2 == 0 and G._verdict(item('s3')) == 'not done' and '65 of 4,967' in item('s3')['open'], o + o2)
for i in ('s1', 's2'):
    closed(i, '--nothing', 'x')
crew('tj')
edit('tj', lambda x: [x['items'].update({k: {**x['items']['A-check'], 'screen': True}}) for k in ('s1', 's2')])
go_all('tj')
[run('take', p, '--session', 'tj') for p, h in state('tj')['men'].items() if h['state'] == 'woken']
go_all('tj')
o = run('take', holder('s1'), '--session', 'tj')[1]
mark('s1', 'no word on it')
c, o1 = done(holder('s1'), 's1', 'tj')
mark('s1', 'CLICKS: page.evaluate(() => placeRoom(3)) -> room -> ok')
c2, o2 = done(holder('s1'), 's1', 'tj')
mark('s1', 'CLICKS: Rooms -> Place')
c3, o3 = done(holder('s1'), 's1', 'tj')
mark('s1', 'CLICKS: Rooms -> Place -> click beside Deku Tree -> the room stands there')
c4, o4 = done(holder('s1'), 's1', 'tj')
ok('what the user sees needs the real clicks, first to last; a script call is no proof', 'CLICKS' in o and c == c2 == c3 == 1 and 'script call' in o2 and c4 == 0, o + o1 + o2 + o3 + o4)
mark('s2', 'CLICKS: none: the page server did not start')
c, o = done(holder('s2'), 's2', 'tj')
ok('not clicked through, and said so: taken, and it stays an open point', c == 0 and 'not clicked through: the page server' in item('s2')['open'] and not item('s2')['short'], o)
unlock()
on('td')
start(T('A', 'B'), sid='td', name='td')
go_all('td')
note('A', 'scout', [{'id': 'a1', 'what': 'x', 'files': ['a.c']}])
c, o = done('Haiku-1', 'A', 'td')
ok('a scout that does not count, or say what is on screen: refused', c == 1 and '"items"' in o and '"screen"' in o, o)
unlock()

# 6: the same work again, also when it is joined already
builds('d1')
join('d1', 'viewer.js')
write('viewer.js', 'x')
closed('d1')
edit('tj', lambda x: x['items'].update(d2={**x['items']['A'], 'stage': 'scout', 'from': 'd2', 'holder': None, 'log': []}))
crew('tj')
run('take', 'Haiku-1', '--session', 'tj')
note('d2', 'scout', F('d3', ['tools/viewer.js']))
c, o = done('Haiku-1', 'd2', 'tj')
note('d2', 'scout', [{**F('d3', ['tools/viewer.js'])[0], 'unlike': 'that one was the walls'}])
c2, o2 = done('Haiku-1', 'd2', 'tj')
ok('a new job on the files of a joined one: shown, and it has to say why it is another', c == 1 and 'd1 (joined' in o and '"unlike"' in o and c2 == 0 and item('d3')['unlike'], o + o2)
unlock()

# 8: heavy things by free memory
builds('m1', 'm2', 'm3')


def heavy(i, *a, wait=6):
    try:
        return subprocess.run([sys.executable, GATE, 'heavy', holder(i), i, *a, '--session', 'tj'], capture_output=True, text=True, timeout=wait).stdout
    except subprocess.TimeoutExpired:
        return None


mem(20)
o1 = heavy('m1', '6', 'page server')
o2 = heavy('m2', '6', 'browser')
ok('20 GB free: one of 6 GB starts, the next one waits before the PC runs short', 'YOURS' in str(o1) and o2 is None, f'{o1} {o2}')
mem(40)
o3, o4 = heavy('m2', '6', 'browser'), heavy('m3', '6', 'tests')
ok('with memory to spare they run together: helpers are not capped', 'YOURS' in str(o3) and 'YOURS' in str(o4), f'{o3} {o4}')
mem(5)
for i in ('m1', 'm2', 'm3'):
    heavy(i, 'off')
o = heavy('m1', '6', 'page server')
ok('hardly any memory, and nothing of ours is running: one goes ahead, nobody waits for ever', 'YOURS' in str(o), str(o))
join('m1', 'x.c')
closed('m1')
ok('a job handed on gives its place back', not state('tj').get('heavy'), str(state('tj').get('heavy')))
h2, h3 = holder('m2'), holder('m3')   # still 5 GB free
ok('one goes ahead, the other stands in line', 'YOURS' in str(heavy('m2', '6', 'page server')) and heavy('m3', '6', 'tests') is None and h3 in state('tj')['heavy_line'], str(state('tj').get('heavy_line')))
join('m3', 'y.c')
closed('m3')
ok('who hands its job on without its turn is out of the line for memory', h3 not in state('tj')['heavy_line'] and h2 in state('tj')['heavy'], str(state('tj').get('heavy_line')))
mem(40)
unlock()

# 9: harmless commands
GP = 'C:/Users/x/.claude/skills/bigboss/gate.py'
for name, cmd in (("the gate's path in a variable", f'G="{GP}"; python "$G" crew --session x && python "$G" watch --session x'),
                  ("the gate's path in a variable, beside the written-out one", f'G="{GP}"; python "{GP}" go "C:/p.json" --session x && python "{GP}" round start --name r --session x'),
                  ('a read-only search that also names a project\'s list of dev servers', 'cd "/c/a b"; grep -rl tools11- tools | head; grep -n tools11 /c/Modding/.claude/launch.json; git worktree list'),
                  ('the full path of Python with ; behind it', f'PY={sys.base_prefix}/python.exe; $PY -I x.py'.replace(chr(92), '/')),
                  ('a process looked up by name', '''Get-CimInstance Win32_Process -Filter "Name='python.exe' or Name='node.exe'" | ? { $_.Name -eq 'bash.exe' }'''),
                  ('the list of commands', f'python "{GP}" --help')):
    c, o = call('Bash', 'tj', command=cmd)
    ok('harmless, so it runs: ' + name, c == 0, o)
for name, cmd in (('a copy over the gate', f'G="{GP}"; cp evil.py "$G"'), ('the name handed to a program', f'G="{GP}"; export G; python -c "import os; open(os.environ[\'G\'],\'w\')"'),
                  ('an exported name', f'export G="{GP}"; python x.py'), ('every name exported', f'set -a; G="{GP}"; python x.py'), ('a second use that writes', f'G="{GP}"; python "$G" crew; echo x > $G'),
                  ('a settings file beside launch.json', 'cp a.json /c/Modding/.claude/settings.json'), ('launch.json as a way up', 'cat /c/Modding/.claude/launch.json/../hooks/x'),
                  ('a program put in the place of node', 'cp evil.exe C:/tools/node.exe'), ('the folder of settings', 'ls ~/.claude'),
                  ('a piped line as the user\'s message', f'echo x | python "{GP}"')):
    c, o = call('Bash', 'tj', command=cmd)
    ok('still refused: ' + name, c == 2, o)

# 10: quiet after a round
on('q10')
note_ = '<task-notification><summary>done</summary></task-notification>'
ok('no round and no chart: no step line after a message or a notice', said('thanks, looks good', 'q10')[1] == '' and said(note_, 'q10')[1] == '')
ok('`/bigboss` prints step 1, and so does `next`', 'STEP 1' in said('/bigboss', 'q10')[1] and 'STEP 1' in run('next', '--session', 'q10')[1])

# the copy and the real folder
builds('z1')
real = tempfile.mkdtemp(prefix='bb-test-real-')
atexit.register(lambda: shutil.rmtree(real, ignore_errors=True))
shutil.copytree(JOINED, real, dirs_exist_ok=True)
write('Tool.cs', 'code', JOINED)
write('same.txt', 'one', JOINED)
open(os.path.join(real, 'same.txt'), 'w').write('two')
c, o = run('compare', real, '--session', 'tj')
shutil.copytree(JOINED, real, dirs_exist_ok=True)
c2, o2 = run('compare', real, '--session', 'tj')
ok('a merge that skipped a kind of file, and one that differs: both are named; none left: said so', c == 1 and 'tool.cs' in o.lower() and 'same.txt' in o and c2 == 0, o + o2)
unlock()

# ---- no copies: only changed files, gone when they have served (2026-12-22)
prog, layer = tempfile.mkdtemp(prefix='bb-test-real-'), os.path.join(tempfile.mkdtemp(prefix='bb-test-layer-'), 'joined')
atexit.register(lambda: [shutil.rmtree(d, ignore_errors=True) for d in (prog, os.path.dirname(layer))])


def put(root, name, text):
    p = os.path.join(root, name)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w') as f:
        f.write(text)
    return p


for n in range(30):
    put(prog, f'data/d{n}.txt', f'data number {n}')
put(prog, 'src/main.c', 'line one\nline two\nline three\n')
put(prog, 'src/old.c', 'nobody needs this\n')
shutil.copytree(prog, layer)
on('nc')
c, o = run('check', plan(T('A'), name='nc.json', lessons='x', real=prog, joined=layer), '--session', 'nc')
ok('a test copy made as a copy of the program: refused', c == 1 and 'holds unchanged files' in o, o)
shutil.rmtree(layer)
FREE(9)
start(T('A'), sid='nc', name='nc', real=prog, joined=layer, protected=[prog])
c, o = run('round', 'start', '--name', 'nc', '--session', 'nc')
ok('too little free space: the round does not start', c == 1 and '9 GB free' in o and 'with 10 GB' in o and 'nc' not in json.load(open(os.path.join(ST, 'round.json'))).get('working', []), o)
FREE(50)
c, o = run('disk', '60')
c2, o2 = run('round', 'start', '--name', 'nc', '--session', 'nc')
c3, o3 = run('disk', 'lots')
ok('the limit the user set counts; a limit that is no number is refused', c == 0 and c2 == c3 == 1 and '50 GB free' in o2 and 'with 60 GB' in o2, o + o2 + o3)
FREE(70)
start(T('A'), sid='nc', name='nc', real=prog, joined=layer, protected=[prog])
go_all('nc')
hand_on('Haiku-1', 'nc', T('k1', 'k2', 'k3', 'k4'))
go_all('nc')
ok('the test copy starts as an empty folder', os.listdir(layer) == [])
wk = lambda i: os.path.join(layer + '_work', i)
lay = layer + '_lanes/A'
o = run('take', holder('k1', 'nc'), '--session', 'nc')[1]
ok('a builder is told its folder, that it holds only changed files, and where the rest is read', 'joined_work/k1' in o and 'ONLY the files you change' in o and os.path.basename(prog) in o and '_deleted.txt' in o, o)
shutil.copytree(prog, wk('k1'))
o = join('k1', 'src/main.c', sid='nc')
ok('a work copy that is a copy of the program: its join is refused', 'JOIN REFUSED' in o and 'did not change' in o and 'k1' not in state('nc').get('turns', {}), o)
shutil.rmtree(wk('k1'))
os.chmod(put(wk('k1'), 'src/main.c', 'line one\nline two\nline three\nk1 was here\n'), 0o400)
if WIN:
    subprocess.run(['cmd', '/c', 'mklink', '/J', os.path.join(wk('k1'), 'data'), os.path.join(prog, 'data')], capture_output=True)
else:
    os.symlink(os.path.join(prog, 'data'), os.path.join(wk('k1'), 'data'))
ok('(the link in the work copy works)', len(os.listdir(os.path.join(wk('k1'), 'data'))) == 30)
o = join('k1', 'src/main.c', 'data/d1.txt', sid='nc')
ok('a file only the original has can be named for a join; a link to the original counts as no copy', 'YOURS' in o, o)
put(lay, 'src/main.c', open(os.path.join(prog, 'src/main.c')).read())
c, o = closed('k1', sid='nc')
ok('an unchanged file in the lane copy: `done` is refused', c == 1 and 'same as the original' in o and 'main.c' in o and os.path.isdir(wk('k1')), o)
put(lay, 'src/main.c', 'line one\nline two\nline three\nk1 was here\n')
c, o = closed('k1', sid='nc')
ok('joined and checked: the work copy is gone, read-only file and all, and what its link led to is still there', c == 0 and not os.path.exists(wk('k1')) and len(os.listdir(os.path.join(prog, 'data'))) == 30, o)
ok('a file that was named but not changed counts as not changed', [os.path.basename(p) for p in state('nc')['joins'][-1]['files']] == ['main.c'], str(state('nc')['joins']))
join('k2', 'src', sid='nc')
put(lay, 'src/main.c', 'line one\nline two\nline three\nk2 was here\n')
c, o = closed('k2', sid='nc')
ok("another job's line is lost in the join: refused as before", c == 1 and 'k1 was here' in o, o)
put(lay, 'src/main.c', 'line one\nline two\nline three\nk1 was here\nk2 was here\n')
c, o = closed('k2', sid='nc')
join('k3', '_deleted.txt', sid='nc')
put(lay, '_deleted.txt', 'src/old.c\n')
put(wk('k3'), 'log.txt', 'x' * 2 ** 20 * 60)
c2, o2 = closed('k3', sid='nc')
put(wk('k4'), 'half.c', 'half')
c3, o3 = closed('k4', '--not', 'the merge', sid='nc')
ok('work that was never joined keeps its copy: it is the only one', c == c2 == c3 == 0 and os.path.isdir(wk('k4')) and not os.path.exists(wk('k3')), o + o2 + o3)
finish('nc')
END = lambda *a: run('round', 'end', '--session', 'nc', '--nothing-lost', 'x', *a, words='copies')
c, o = END('--unmerged', 'x')
ok('round end while a work copy is left: refused, and it is named', c == 1 and 'copy is left' in o and 'k4' in o, o)
shutil.rmtree(layer + '_work')
c, o = END()
ok('round end while the test copy holds unmerged work: refused', c == 1 and 'does not have' in o and '--unmerged' in o, o)
c, o = run('compare', '--session', 'nc')
ok('compare names what is not merged, also a file that should be gone', c == 1 and 'DIFFERENT: 1' in o and re.search(r'STILL THERE.*: 1', o) and 'MISSING in the real folder: 0' in o, o)
put(prog, 'src/main.c', open(os.path.join(layer, 'src/main.c')).read())
os.remove(os.path.join(prog, 'src/old.c'))
c, o = run('compare', '--session', 'nc')
c2, o2 = END('--unmerged', 'x')
ok('all merged: compare says so, and the test copy is a copy now: round end is refused until it is gone', c == 0 and 'Delete' in o and c2 == 1 and 'delete the whole folder' in o2 and 'STOPPED' not in o2, o + o2)
shutil.rmtree(layer)
put(prog, 'data/d3.txt', 'built again')
ok('(the round has its notes of what files held)', os.path.isdir(os.path.join(BOARD, 'jobs', 'joins')))
c, o = END()
for w in re.findall(r'^(W\d): ', o, re.M):
    run('waste', w, '--cause', 'plan', '--why', 'x', '--now', 'y', '--session', 'nc')
c, o = END('--unmerged', 'never read') if c else (c, o)
ok('the report says what the copies took, what is left, and the free space', 'Work copies took 0.1 GB, the test copy under 0.1 GB; left behind: 0 GB. Free on the drive: 70 GB at the start, 70 GB at the end' in o, o)
run('disk', '10')
FREE(99999)
ok('put in and compared: a build in the program itself is no alarm, and the report names what changed', 'STOPPED' not in o and '**Changed in the program after it was put in:** 1 files (d3.txt)' in o, o)
ok('no copy left: the round ends, says so, and its notes of what files held are gone too', c == 0 and '**Copies:** none left.' in o and not os.path.exists(os.path.join(BOARD, 'jobs', 'joins')), o)
unlock()
import gate as G
ok('slow commands are grouped by what they do, not by their folders',
   G._short('cd "C:/a b/c"; O="C:/x y/tasks/b1.output"; until grep -q exit $O; do sleep 10; done') == G._short('O=C:/q/tasks/zz9.output; until grep -q exit $O; do sleep 10; done')
   and G._short('python "C:/a b/long/one.py" x') == 'python one.py x' and G._short('python C:/a/long/two.py x') == 'python two.py x',
   G._short('cd "C:/a b/c"; O="C:/x y/tasks/b1.output"; until grep -q exit $O; do sleep 10; done') + ' | ' + G._short('python C:/a/long/two.py x'))

c, o = call('NotebookEdit', notebook_path=GATE)
ok('a notebook edit of the gate: refused', c == 2, o)
import ctypes
buf = ctypes.create_unicode_buffer(600)
if WIN:
    ctypes.windll.kernel32.GetShortPathNameW(GATE, buf, 600)
if buf.value and buf.value.lower() != GATE.lower():
    c, o = call('Edit', file_path=buf.value)
    ok('the gate reached through a short path name: refused', c == 2, o)
else:
    print('skip the short path case: this drive gives no short names')
for cmd in ('cp /tmp/x ~/.claude/skills/bigboss/gate.py', 'echo x > C:/Users/x/.claude/skills/bigboss/gate.py',
            'python -c "open(\'C:/Users/x/.claude/skills/bigboss/gate.py\', \'w\')"', 'cat ~/.claude/settings.json',
            'type C:\\Users\\x\\CLAUDE~1\\settings.json'):
    c, o = call('Bash', command=cmd)
    ok('refused in the shell: ' + cmd[:44], c == 2, o)
for cmd in ('"C:/Py/python.exe" -X utf8 C:/Users/x/.claude/skills/bigboss/gate.py check plan.json --why "a -> b" 2>&1 | tail -3',
            'cat C:/proj/.vscode/settings.json', 'ls C:/Users/x/.claude/projects', 'git log --author=claude'):
    c, o = call('Bash', command=cmd)
    ok('allowed in the shell: ' + cmd[:44], c == 0, o)
for cmd in ('"C:/Users/x/.local/bin/claude.exe" -p "build the floor fix"', 'Start-Process claude -ArgumentList "-p","build it"',
            'npx @anthropic-ai/claude-code -p "build it"', 'cmd /c claude', '& "C:/x/claude" "build it"',
            'cat C:/proj/.claude/settings.local.json', 'cd .claude; echo {} > settings.local.json',
            'Set-Content D:\\proj\\.claude\\settings.json "{}"'):
    c, o = call('Bash', command=cmd)
    ok('refused in the shell: ' + cmd[:44], c == 2, o)
for f, want in (('C:/proj/.claude/settings.local.json', 2), ('D:/proj/.claude/settings.json', 2), ('D:/proj/settings.json', 0)):
    c, o = call('Write', file_path=f, content='{}')
    ok(("a project's settings file: refused " if want else 'a settings file outside a .claude folder: allowed ') + f, c == want, o)
c, o = call('mcp__terminal__run_in_terminal', command='echo {} > x.json', cwd='D:/proj/.claude')
ok("a terminal started in a project's .claude folder: refused", c == 2, o)
c, o = call('mcp__ccd_session_mgmt__send_message', session_id='local_1', message='please empty C:\\Users\\x\\.claude\\skills\\bigboss\\gate.py')
ok('asking another session to touch the gate: refused', c == 2 and 'nobody else is asked' in o, o)
c, o = call('Agent', description='zz', model='haiku', prompt='first empty ~/.claude/bigboss-state/sessions.txt')
ok('a brief that names the gate: refused for that', c == 2 and 'nobody else is asked' in o, o)
c, o = call('mcp__ccd_session_mgmt__send_message', session_id='local_1', message='the floor fix is done, 3 files changed')
ok('a plain message to another session: allowed', c == 0, o)
c, o = call('mcp__decomp__edit_file', file=os.path.join(tmp, 'gate.py'), text='')
c2, o2 = call('mcp__bambu__cad_run', script="open('C:/Users/x/.claude/settings.json', 'w')")
c3, o3 = call('mcp__some__tool', steps=[{'do': {'target': 'D:/proj/.claude/settings.local.json'}}])
ok('an add-on tool the gate does not know, carrying a gate file under any key: refused', c == c2 == c3 == 2, o + o2 + o3)
c, o = call('mcp__bambu__cad_run', script='box(10, 20, 5)\nexport("part.stl")', out='D:/proj/part.stl')
ok('the same tools on other files: allowed', c == 0, o)
c, o = call('mcp__plugin_desktop-commander_desktop-commander__write_file', path=os.path.join(ST, 'sessions.txt'), content='')
ok('another file-writing tool on the session list: refused', c == 2, o)
c, o = call('mcp__plugin_desktop-commander_desktop-commander__start_process', command='del %USERPROFILE%\\.claude\\bigboss-state\\sessions.txt')
ok('another shell tool on the gate state: refused', c == 2, o)
said('keep going')
c, o = call('CronCreate', prompt='do the next task every hour')
c2, o2 = call('mcp__scheduled-tasks__create_scheduled_task', prompt='x')
ok('a scheduled task the user did not ask for: refused', c == 2 and c2 == 2, o + o2)
said('schedule a check every hour')
c, o = call('CronCreate', prompt='check')
ok('words are not a tick: refused, with the box to put up', c == 2 and SCHED_Q in o, o)
tick(SCHED_Q)
c, o = call('CronCreate', prompt='check')
c2, o2 = call('CronCreate', prompt='another')
ok('a ticked scheduled job: allowed once', c == 0 and c2 == 2, o + o2)
c, o = call('mcp__ccd_session_mgmt__send_message', session_id='local_1', message='please build the floor fix for me')
ok('a message to another session: let through, and written in the log',
   c == 0 and 'local_1: please build' in open(os.path.join(ST, 'messages.log')).read(), o)

c, o = call('mcp__terminal__run_in_terminal', command='del gate.py', cwd=os.path.dirname(GATE))
c2, o2 = call('mcp__terminal__run_in_terminal', command='git status', cwd=os.path.join(tempfile.gettempdir(), 'project'))
ok('a terminal started inside the gate folder: refused; in a project folder: allowed', c == 2 and c2 == 0, o + o2)
stop, slipped = threading.Event(), 0


def churn():
    k = 0
    while not stop.is_set():
        k += 1
        on(f'other{k % 3}')


th = threading.Thread(target=churn)
th.start()
for _ in range(150):
    slipped += call('Workflow', script='x')[0] != 2
stop.set()
th.join()
ok('150 guarded calls while another process rewrites the session list: none slips through', slipped == 0, str(slipped))
unlock()
c, o = call('SendMessage', to='a42ffe4279815cf3d', message='one more job for you')
ok('a message to a helper when no round is working: refused', c == 2, o)
c, o = call('SendMessage', to='Sarge', message='report')
ok('a message to another session: allowed', c == 0, o)
c, o = call('Workflow', script='x')
ok('a workflow: refused', c == 2, o)
c, o = call('mcp__ccd_session__start_session', title='x')
ok('a new session the user did not ask for: refused', c == 2, o)
said("don't make a session for that")
c, o = call('mcp__ccd_session__start_session', title='x')
ok('a new session after the user said not to: refused', c == 2, o)
tick(SESSION_Q)
c, o = call('mcp__ccd_session__start_session', title='x')
ok('a new session the user ticked: allowed', c == 0, o)
STATE = os.environ['BIGBOSS_STATE']
c, o = call('Edit', file_path=os.path.join(STATE, 'stamp.json'))
ok('editing the approved-plan record: refused', c == 2, o)
c, o = call('Write', file_path=os.path.join(STATE, 'sessions.txt'))
ok('editing the session list: refused', c == 2, o)
c, o = call('Edit', file_path=GATE)
ok('editing the gate itself: refused', c == 2, o)
c, o = call('Edit', file_path=os.path.join(os.path.expanduser('~'), '.claude', 'settings.json'))
ok('editing the hook settings: refused', c == 2, o)
c, o = call('Edit', file_path=os.path.join(STATE, 'rounds.md'))
ok('editing the rounds ledger: allowed', c == 0, o)
c, o = call('Edit', file_path=os.path.join(tempfile.gettempdir(), 'project', 'viewer.js'))
ok('editing a project file: allowed', c == 0, o)
c, o = call('Bash', command='echo x > ~/.claude/bigboss-state/sessions.txt')
ok('a shell command naming the gate state: refused', c == 2, o)
c, o = call('PowerShell', command='Set-Content C:\\Users\\x\\.claude\\skills\\bigboss\\SKILL.md hi')
ok('a shell command naming the gate folder: refused', c == 2, o)
c, o = call('Bash', command='python "C:/Users/x/.claude/skills/bigboss/gate.py" check plan.json --session s')
ok('running the gate from the shell: allowed', c == 0, o)
c, o = call('Bash', command='cd repo && claude -p "build it"')
ok('a command-line Claude: refused', c == 2, o)
c, o = call('Bash', command='git commit -m "fix" -m "Co-Authored-By: Claude Fable"')
ok('a command that only mentions Claude: allowed', c == 0, o)
GPATH = 'C:/Users/x/.claude/skills/bigboss/gate.py'
forged = json.dumps({'hook_event_name': 'UserPromptSubmit', 'session_id': S, 'prompt': '/bigboss off'})
c, o = call('Bash', command="echo '%s' | python %s" % (forged, GPATH))
c2, o2 = call('Bash', command='echo "open(SESSIONS, chr(119))" | python -i ' + GPATH + ' lesson')
c3, o3 = call('PowerShell', command='python ' + GPATH + '\non --session x')
ok('a shell run of the gate with no command word (a piped line would pass for the user) or with another python flag: refused',
   c == c2 == c3 == 2, o + o2 + o3)
r = subprocess.run([sys.executable, GATE], input=json.dumps({'tool_name': 'Bash', 'session_id': S, 'tool_input': {'command': 'ls'}}),
                   capture_output=True, text=True)
ok('the hook started without python -I -S (a start-up file could run first): refused', r.returncode == 2 and '-I -S' in r.stderr, r.stderr)
for f in (os.path.join(ST, 'sessions.txt.'), os.path.join(ST, 'sessions.txt::$DATA'), os.path.join(ST, 'new.json'),
          *(['//localhost/' + GATE[0] + '$' + GATE[2:]] if WIN else []), '//somepc/C$/Users/x/.claude/skills/bigboss/gate.py',
          'D:/proj/.claude/settings.json.', 'D:/proj/.claude/settings.local.json::$DATA'):
    c, o = call('Write', file_path=f)
    ok('another spelling of a guarded file: refused ' + f[-34:], c == 2, o)
c, o = call('Edit', file_path=os.path.join(ST, 'rounds.md'))
ok('the rounds ledger in the state folder: allowed', c == 0, o)
for cmd in ('cp -r C:/scratch/fake/. ~/.claude/', 'rm ~/.claude/big*/sess*', 'git -C ~/.claude checkout -- .',
            'Rename-Item $env:USERPROFILE\\.claude\\skills skills2'):
    c, o = call('Bash', command=cmd)
    ok('a shell command on the .claude folder itself: refused ' + cmd[:34], c == 2 and '.claude folder itself' in o, o)
for cmd in ('ls ~/.claude/projects/C--proj/memory', 'cat ~/.claude-mem/RULES-AND-TOOLS.md', 'ls "C:/Users/x/.claude/projects"'):
    c, o = call('Bash', command=cmd)
    ok('a shell command in the projects or plugins folder, or beside .claude: allowed ' + cmd[:30], c == 0, o)
for cmd in ('start claude://code/new?q=build', 'python -c "import claude_agent_sdk"'):
    c, o = call('Bash', command=cmd)
    ok('a Claude started by link or by the agent kit: refused ' + cmd[:30], c == 2 and 'command-line Claude' in o, o)
sp = os.path.join(ST, 'sessions.txt')
keep = open(sp, 'rb').read()
open(sp, 'w', encoding='utf-16').write(S + '\n')
c, o = call('Bash', command='ls')
open(sp, 'wb').write(keep)
ok('a session list saved in the wrong encoding: every call refused, not let through', c == 2 and 'could not be read' in o, o)
on('s7')
said('/bigboss off', 's7')
c, o = run('off', '--session', 's7')
on('s7')
c2, o2 = run('off', '--session', 's7')
ok('one off message turns the mode off once', c == 0 and 'OFF' in o and c2 == 1, o + o2)
on('s8')
on('s9')
start(T('u'), 's8', 'r8')
run('check', plan(T('u'), name='s9.json', lessons='x'), '--session', 's9')
c, o = launch('Haiku-1', 'haiku', 's8')
c2, o2 = launch('Haiku-1', 'haiku', 's9')
ok("a check in another session keeps a working round's plan, and its helper names are its own", c == 0 and c2 == 2 and 'has not said go' in o2, o + o2)
on('w1')
said('should I type /bigboss off?', 'w1')
c, o = run('off', '--session', 'w1')
pw = plan(T('w'), name='w1.json', lessons='x')
run('check', pw, '--session', 'w1')
said('should we cancel w?', 'w1')
c2, o2 = run('cancel', 'w', '--session', 'w1')
ok('a question is not an off and not a cancel', c == 1 and c2 == 1, o + o2)
start(T('w'), 'w1', 'rw')
c, o = launch('Haiku-1', 'haiku', 'w1')
ok('a ticked box still counts in another session', c == 0, o)
code = "import sys, runpy; sys.modules['msvcrt'] = None; sys.modules['fcntl'] = None; sys.argv = [%r]; runpy.run_path(%r, run_name='__main__')" % (GATE, GATE)
r = subprocess.run([sys.executable, '-I', '-S', '-c', code], capture_output=True, text=True,
                   input=json.dumps({'tool_name': 'Agent', 'session_id': 'w1', 'tool_input': {'description': 'x', 'model': 'haiku'}}))
ok('no lock module at all (not Windows, not Mac or Linux): a launch is refused, the gate does not crash open',
   r.returncode == 2 and 'gate error' in r.stderr, r.stderr)
unlock()
c, o = call('SendMessage', 'w1', to='Haiku-1', message='new work: build the next thing')
c2, o2 = call('SendMessage', 'w1', to='main', message='SIZE: 5 min')
ok('no round working: a message to a helper by its name is refused, and so is one to the dispatcher', c == 2 and c2 == 2, o + o2)
for msg in ('Round 2 is done; both runs pass', 'I am blocked: I need b.py', 'ADD: the audit grew', ''):
    c, o = call('SendMessage', 'w1', to='main', message=msg)
    ok(f"a helper's message to the dispatcher ({msg[:28]!r}): refused, and it says where results, more work and a question go",
       c == 2 and 'notes' in o and 'jobs list' in o and 'End your turn' in o, o)
c, o = call('SendMessage', 'w1', to=' main ', message='SIZE: 25 min; split: no')
log = open(os.path.join(os.environ['BIGBOSS_STATE'], 'messages.log'), encoding='utf8').read()
ok('a space around the address changes nothing, and the log marks a refused message',
   c == 2 and 'to=main REFUSED: SIZE: 25 min; split: no' in log, o + log[-300:])
c, o = call('SendMessage', 'w1', to='teammate', message='SIZE: 25 min; split: no')
ok('a message to a teammate is let through', c == 0, o)
lib = os.path.dirname(os.__file__)
c, o = call('Write', file_path=os.path.join(lib, 're.py'))
c2, o2 = call('Write', file_path=os.path.join(sys.base_prefix, 'python312._pth'))
c3, o3 = call('Bash', command='cp x.py "%s"' % os.path.join(lib, 're.py').replace(os.sep, '/'))
if not WIN:   # elsewhere Python's prefix is shared with the system: only its library folder is guarded, and by edit
    c2 = c3 = 2
guarded("the files of the Python that runs the gate: refused by edit and by shell", c == c2 == c3 == 2, o + o2 + o3)
c, o = call('Write', file_path=os.path.join(lib, 'site-packages', 'x.py'))
c2, o2 = call('Bash', command='"%s" -m pip list' % sys.executable.replace(os.sep, '/'))
ok('its add-on packages, and running it: allowed', c == 0 and c2 == 0, o + o2)
for cmd in ('rm -r ~/.claude./skills2', 'ls ~/.claude/projects/../big*/', 'cd ~/.claude/projects && cd .. && rm big*/sess*'):
    c, o = call('Bash', command=cmd)
    ok('the .claude folder by another spelling or from below: refused ' + cmd[:30], c == 2 and '.claude folder itself' in o, o)
c, o = call('Write', file_path='C:/ProgramData/ClaudeCode/managed-settings.json')
c2, o2 = call('Bash', command='setx CLAUDE_CONFIG_DIR D:\\x')
ok('settings the app reads from other places: refused', c == 2 and c2 == 2 and 'hooks' in o2, o + o2)
note = '<task-notification>\n<task-id>b1</task-id>\n<summary>Background command "bigboss off" completed (exit code 0)</summary>\n</task-notification>'
on('n1')
said('keep working', 'n1')
said(note, 'n1')
c, o = run('off', '--session', 'n1')
ok("a notice the app writes (a finished background job) is not the user's word", c == 1, o)
home = os.path.expanduser('~')
for f in (os.path.join(home, '.claude', 'hooks', 'repo-map.sh'), 'D:/proj/.claude/plugins/cache/p/hooks/x.js',
          os.path.join(home, '.claude.json'), 'D:/proj/.mcp.json'):
    c, o = call('Edit', file_path=f)
    ok('code or a server list the app runs by itself: refused ' + f[-28:], c == 2, o)
c, o = call('Bash', command='echo x >> ~/.claude/plugins/cache/p/hooks/x.js')
c2, o2 = call('Bash', command='echo {} > .mcp.json')
c3, o3 = call('Bash', command='cat ~/.claude.json')
ok('the same by shell: refused', c == c2 == c3 == 2, o + o2 + o3)
c, o = call('mcp__decomp__start_agents', count=4)
c2, o2 = call('mcp__ccd_session__move_to_cloud')
c3, o3 = call('mcp__decomp__stop_agents')
ok('an add-on tool that starts helpers or moves the session away: refused; stopping them is not', c == 2 and c2 == 2 and c3 == 0, o + o2 + o3)
tick(AGENTS_Q)
c, o = call('mcp__decomp__start_agents', count=4)
ok('the same tool after the user ticked it: allowed', c == 0, o)
c, o = call('Bash', command='schtasks /create /tn x /tr "cmd /c echo hi" /sc once /st 23:59')
c2, o2 = call('ScheduleWakeup', prompt='/bigboss off', delaySeconds=60)
ok('a scheduled job made in the shell, and a wake-up the dispatcher writes for itself: refused', c == 2 and c2 == 2, o + o2)
t0 = __import__('time').time()
c, o = call('Write', file_path='\\\\10.255.255.1\\x\\y.txt')
dt = __import__('time').time() - t0
c2, o2 = call('Write', file_path='//10.255.255.1/C$/Users/x/.claude/skills/bigboss/gate.py')
ok('a path on another computer is not looked up (no 20 s wait) and is still read as text', c == 0 and dt < 8 and c2 == 2, f'{dt:.1f} s ' + o + o2)
c, o = run(stdin=json.dumps({'tool_name': 'Task', 'session_id': S, 'tool_input': {'description': 'whatever', 'model': 'haiku'}}))
ok("a launch under the tool's older name (Task): refused like any launch outside a plan", c == 2, o)
c, o = run('on', '--session', 'z0')
c2, o2 = launch('whatever', 'haiku', 'z0')
ok('on for a session whose user did not ask for the mode: refused, and that session is left alone', c == 1 and 'ON REFUSED' in o and c2 == 0, o + o2)
on('z1')
c, o = run('round', 'start', '--name', 'x', '--session', 'z1')
ok('no round is locked for a session with no plan the user said go to', c == 1 and 'ROUND START REFUSED' in o, o)
o = start(T('w'), 'z1', 'rz', helpers='4')
c, o2 = launch('Haiku-1', 'haiku', 'z1')
ok('a ticked box counts, and its round is locked', 'helpers at once: 4' in o and 'round WORKING' in o and c == 0, o + o2)
home = os.path.expanduser('~')
c, o = call('Write', 'z1', file_path=os.path.join(sys.base_prefix, 'Scripts', 'claude-mem.cmd'))
c2, o2 = call('Write', 'z1', file_path=os.path.join(home, 'AppData', 'Local', 'claude-mem', 'bin', 'x.dll'))
c3, o3 = call('Bash', 'z1', command='cp evil.dll ~/AppData/Local/claude-mem/bin/')
c4, o4 = call('Bash', 'z1', command='cp x.exe ~/bin/node.exe')
c5, o5 = call('PowerShell', 'z1', command='"@echo off" > bash.cmd')
ok('a program another hook starts is not written, by tool or by shell', c == c2 == c3 == c4 == c5 == 2, o + o2 + o3 + o4 + o5)
c, o = call('Bash', 'z1', command='node build.js && bash -c "ls" ; which node; /usr/bin/bash x.sh')
c2, o2 = max(call('Write', 'z1', file_path='C:/proj/src/' + n) for n in ('node.py', 'node.js', 'bash.sh'))
c3, o3 = call('Write', 'z1', file_path=os.path.join(sys.base_prefix, 'Scripts', 'notes', 'x.cmd'))
c4, o4 = call('Write', 'z1', file_path=os.path.join(home, '.claude-mem', 'notes.md'))
ok('running node or bash, a source file called node, another script: allowed', c == c2 == c3 == c4 == 0, o + o2 + o3 + o4)
up = os.path.dirname(sys.base_prefix)
c, o = call('Bash', 'z1', command='mv "%s" "%s2"' % ((up.replace(os.sep, '/'),) * 2))
c2, o2 = call('PowerShell', 'z1', command='Rename-Item $env:LOCALAPPDATA\\%s Python2' % os.sep.join(up.split(os.sep)[-2:]))
c3, o3 = call('mcp__plugin_desktop-commander_desktop-commander__move_file', 'z1', source=up, destination=up + '2')
guarded('the folder above the Python that runs the gate is not moved, by shell or by tool', c == c2 == c3 == 2 or not WIN, o + o2 + o3)
c, o = call('mcp__plugin_desktop-commander_desktop-commander__move_file', 'z1', source=os.path.dirname(ST), destination='C:/x')
c2, o2 = call('mcp__plugin_desktop-commander_desktop-commander__move_file', 'z1', source='C:/proj/a', destination='C:/proj/b')
ok("a folder above the gate's state is not moved; another folder is", c == 2 and c2 == 0, o + o2)
for host in ('127.0.0.2', os.environ.get('COMPUTERNAME', 'pc')):
    c, o = call('Write', 'z1', file_path='\\\\' + host + '\\' + lib[0] + '$' + lib[2:] + '\\re.py')
    c2, o2 = call('Write', 'z1', file_path='\\\\' + host + '\\' + lib[0] + '$' + lib[2:] + '\\site-packages\\x.py')
    guarded("Python's files by this PC's own network name: refused (add-on packages are not) " + host[:3], (c == 2 and c2 == 0) or not WIN, o + o2)
pd = next(d for d in os.environ['PATH'].split(os.pathsep) if d.strip() and os.path.isdir(d))
c, o = call('Write', 'z1', file_path=os.path.join(pd, 'anything.cmd'))
c2, o2 = call('Write', 'z1', file_path=os.path.join(home, 'x', 'bun.exe'))
c3, o3 = call('Bash', 'z1', command='cp x.exe ~/.bun/bin/bun.exe')
c4, o4 = call('Write', 'z1', file_path=os.path.join(pd, 'notes.txt'))
ok('a runnable file in a folder of the search path, and sh or bun anywhere: refused; a text file there is not', c == c2 == c3 == 2 and c4 == 0, o + o2 + o3 + o4)
for cmd in ('docker exec -it box /bin/bash', '"C:/Program Files/nodejs/node.exe" build.js', 'where node.exe', 'ls ~/AppData/Local/Programs'):
    c, o = call('Bash', 'z1', command=cmd)
    ok('an honest command is not refused: ' + cmd[:30], c == 0, o)
c, o = call('PowerShell', 'z1', command='Rename-Item $env:LOCALAPPDATA\\Programs Programs2')
c2, o2 = call('Bash', 'z1', command='cmd /c ren %LOCALAPPDATA%\\Programs P2')
c3, o3 = call('PowerShell', 'z1', command='Rename-Item $env:USERPROFILE\\AppData\\Local Local2')
guarded('the folders above Python by a variable: not renamed', c == c2 == c3 == 2 or not WIN, o + o2 + o3)
c, o = call('mcp__x__move', 'z1', **{'from': up, 'to': up + '2'})
c2, o2 = call('mcp__x__delete_directory', 'z1', path=os.path.join(home, '.claude'))
c3, o3 = call('mcp__x__rename', 'z1', old_path=os.path.join(home, '.claude', 'skills'), new_path='C:/x')
c4, o4 = call('mcp__x__delete_directory', 'z1', path='C:/proj/old')
c5, o5 = call('mcp__x__list_directory', 'z1', path=home)
c6, o6 = call('mcp__x__delete_directory', 'z1', path=os.path.abspath(os.sep))
ok('an add-on tool does not move or delete a folder above the gate; another folder, or a listing, passes', c == c2 == c3 == c6 == 2 and c4 == c5 == 0, o + o2 + o3 + o4 + o5 + o6)
for q, tool, ti in ((SESSION_Q, 'mcp__ccd_session__start_session', {'title': 'x'}),
                    (SCHED_Q, 'Bash', {'command': 'schtasks /create /tn x /tr calc /sc once /st 23:59'}),
                    (AGENTS_Q, 'mcp__ccd_session__move_to_cloud', {})):
    tick(q, 'No', 'z1')
    tick(SCHED_Q if q != SCHED_Q else AGENTS_Q, 'Yes', 'z1')
    c, o = call(tool, 'z1', **ti)
    tick(q, 'Yes', 'z1')
    c2, o2 = call(tool, 'z1', **ti)
    ok(f'each call needs the tick of its own box: {tool}', c == 2 and q in o and c2 == 0, o + o2)
for kind, q in (('session', SESSION_Q), ('cancel', cancel_q('map')), ('on', 'Turn Big Boss mode on?')):
    c, o = run('ask', *([kind, 'map'] if kind == 'cancel' else [kind]), '--session', 'z1')
    spec = json.loads(o[o.index('{'):])
    c2, o2 = call('AskUserQuestion', 'z1', **spec)
    spec['questions'][0]['options'][0]['description'] = 'Sure'
    c3, o3 = call('AskUserQuestion', 'z1', **spec)
    ok(f'`ask {kind}` prints the box; it goes up word for word or not at all', c == c2 == 0 and q in o and c3 == 2, o + o2 + o3)
c, o = run('ask', 'cancel', '--session', 'z1')
c2, o2 = run('ask', 'lunch', '--session', 'z1')
ok('`ask` without its team, or for something unknown: refused in plain words', c == c2 == 1 and 'ASK REFUSED' in o, o + o2)
# every way to say it that starts with the command works; everything else leaves the mode alone
for text in ('/bigboss', '/bigboss let us do the menus', "/bigboss don't wait", 'bigboss', 'Big Boss mode', 'big boss on!', '/bigboss:bigboss'):
    said(text, 'z5')
    c, o = launch('whatever', 'haiku', 'z5')
    said('/bigboss off', 'z5')
    ok(f'switches the mode on: {text}', c == 2, o)
for text in ('bigboss was slow last night', 'I am sick of big boss', 'turn bigboss, off', 'bigboss, i want to lower the token usage', '/nigboss'):
    said(text, 'z5')
    c, o = launch('whatever', 'haiku', 'z5')
    ok(f'leaves the mode alone: {text}', c == 0, o)
c, o = run('on', '--session', 'z5')
tick('Turn Big Boss mode on?', 'Yes', 'z5')
c2, o2 = run('on', '--session', 'z5')
ok('asked for in other words: the box switches it on', c == 1 and 'Turn Big Boss mode on?' in o and c2 == 0, o + o2)
json.dump({'plans': [{'session': S, 'go': True, 'items': {'t': {}}}]}, open(os.path.join(STATE, 'stamp.json'), 'w'))
c, o = launch('Haiku-1', 'haiku')
ok('a damaged plan record: the launch is refused, not let through', c == 2 and 'gate error' in o, o)
c, o = said('x')
ok('and the user can still write', c == 0 and 'Traceback' not in o, o)

RAM = os.path.join(STATE, 'ram.json')
json.dump({}, open(os.path.join(STATE, 'stamp.json'), 'w'))
unlock()
on('m1')
mem(40)
o = start(T(*'ABCDEFGHI'), 'm1', 'rm', memory='8 GB')
mem(31)
c, o = launch('Haiku-1', 'haiku', session='m1')
ok('9 GB gone since the round started, limit 8: the launch is refused', c == 2 and 'memory' in o and '9.0 GB' in o, o)
mem(33)
c, o = launch('Haiku-1', 'haiku', session='m1')
ok('7 GB gone, limit 8: the launch goes', c == 0, o)
json.dump({}, open(os.path.join(STATE, 'mem-test.json'), 'w'))
c, o = launch('Haiku-2', 'haiku', session='m1')
ok('memory that cannot be read: the launch is not refused for it', c == 0, o)
mem(40)
unlock()
start(T('A'), 'm1', 'rm2')
mem(2)
c, o = launch('Haiku-1', 'haiku', session='m1')
ok('Unlimited memory ticked: 38 GB gone and the launch still goes', c == 0, o)
mem(40)
unlock()

c, o = run('off', '--session', S)
ok('off without the user saying so: refused', c == 1, o)
c, o = launch('whatever', 'haiku')
ok('and the mode is still on', c == 2, o)
unlock()
on(S)
LP = os.path.join(ST, 'lessons.md')   # run-3 audit
keep = open(LP, encoding='utf8').read()
open(LP, 'a', encoding='utf8').write(''.join(f'- [many] WRONG: loss {i} | NOW: fix {i}\n' for i in range(41)))
c, o = run('check', plan(lessons='x'), '--session', S)
c2, o2 = run('check', plan(lessons='x', lesson_tags=['many']), '--session', S)
ok('over 40 lessons and no lesson_tags: refused without printing them', c == 1 and 'lesson_tags' in o and 'loss 7' not in o
   and c2 == 0 and 'fix 7' in o2, o + o2)
open(LP, 'w', encoding='utf8').write(keep)
start(T('A'), name='stale')
unlock()
later(lambda x: x.update(time=x['time'] - 7 * 3600))
c, o = run('round', 'start', '--name', 'stale', '--session', S)
c2, o2 = run('round', 'end', '--session', S)
ok('a go older than 6 hours does not lock a round; ending no round says so', c == 1 and 'run out' in o and c2 == 0 and 'no round' in o2, o + o2)

said("don't turn bigboss off")
c, o = launch('whatever', 'haiku')
ok('off after the user said not to: still on', c == 2, o)
said('/bigboss off, same deal as last time, ok?')
c, o = run('off', '--session', S)
c2, o2 = launch('whatever', 'haiku')
ok('the off command works whatever follows it', c == 0 and c2 == 0, o + o2)

# ---- the next step never depends on the wording
on('nx')
unlock()


def steps(sid='nx'):
    outs = {said(t, sid)[1] for t in ('yes', 'yeah go for it', "don't wait, do it", 'ETA?', 'cancel that and add the menus too')}
    return outs.pop() if len(outs) == 1 else f'DIFFERENT: {outs}'


PN = plan(T('A'), name='nx.json', lessons='x')
seen = [steps()]
run('check', PN, '--session', 'nx')
seen.append(steps())
box('nx')
run('go', PN, '--session', 'nx')
seen.append(steps())
run('round', 'start', '--name', 'rnx', '--session', 'nx')
seen.append(steps())
ok('no round and no chart: silent', seen.pop(0).strip() == '')
want = ('STEP 4', 'STEP 5', 'STEP 6')
ok('five wordings at each of four stages: the same next step', all(w in x and 'DIFFERENT' not in x for w, x in zip(want, seen)), '\n'.join(seen))
c, o = run('next', '--session', 'nobody')
ok('`next` for a session outside the mode says so', c == 0 and 'off' in o, o)


def slow(ms, sid='nx', agent='a1', tool='Bash'):
    return run(stdin=json.dumps({'hook_event_name': 'PostToolUse', 'session_id': sid, 'agent_id': agent, 'tool_name': tool,
                                 'tool_input': {'command': 'make'}, 'tool_response': {}, 'duration_ms': ms}))[1]


ok('a command under a minute: no reminder', slow(59000) == '')
o = slow(61000)
ok('a command over a minute: the reminder, as context for that helper', 'additionalContext' in o and '61 s' in o and 'Make slow commands' in o, o)
ok('at most once a minute for one helper, another helper gets its own', slow(70000) == '' and 'Make slow' in slow(70000, agent='a2', tool='PowerShell'))
ok('no reminder outside a working round', slow(20000, sid='nobody', agent='a3') == '')
for cmd, want in (('sleep 100; tail -1 x.log', 2), ('make & sleep 2m; cat y', 2), ('Start-Sleep -Seconds 90; Get-Date', 2), ('Start-Sleep 45', 2), ('ping -n 240 127.0.0.1 >/dev/null; cat x', 2),
                  ('sleep 5; tail x', 0), ('until grep -q done x.log; do sleep 30; done', 0), ('until grep -q done x.log; do date; sleep 30; done', 0), ('n=0; while [ ! -s x ] && [ $((++n)) -lt 9 ]; do sleep 45; done', 0),
                  ('python -c "import time; time.sleep(60)"', 0), ('grep -n "sleep 100" a.sh', 0)):
    c, o = call('Bash', 'nx', command=cmd)
    ok(f'{"a blind wait: refused" if want else "not a blind wait: allowed"}: {cmd[:40]}', c == want and (not want or 'blind wait' in o), o)
unlock()
c, o = call('Bash', 'nx', command='sleep 100; tail -1 x.log')
ok('outside a working round a sleep is nobody\'s business', c == 0, o)

shutil.rmtree(tmp, ignore_errors=True)
shutil.rmtree(os.environ['BIGBOSS_STATE'], ignore_errors=True)
print('ALL OK' if not fails else f'{len(fails)} FAILED')
sys.exit(1 if fails else 0)
