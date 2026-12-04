"""Critical path of a round: which pieces set the finish time, and how many agents run at once.

    python critical_path.py plan.json [--target 60]        (or:  python critical_path.py --selftest)

plan.json: a list of pieces. Each: {"id": "check.sonnet-a", "model": "sonnet", "minutes": 5, "after": ["check.haiku-1"]}
"minutes" may be one number or three guesses [best, likely, worst] (PERT: (best + 4*likely + worst) / 6).
Prints the round's shortest possible time, the critical path (CPM), each piece's start, finish and slack (how long it
could slip without delaying the round), the peak number of agents alive at once, a Gantt chart of the round, and the
Amdahl's-law line: how much running side by side gains and the share of the work that caps it.
"""
import json
import sys

TARGET = 0.0   # minutes the user has; --target sets it (0: the plan's own shortest time)


def minutes(m):
    return (m[0] + 4 * m[1] + m[2]) / 6 if isinstance(m, list) else float(m)


def solve(pieces):
    by = {p['id']: p for p in pieces}
    assert len(by) == len(pieces), 'two pieces share an id'
    start, finish = {}, {}

    def end(i, seen=()):
        assert i in by, f'unknown piece {i!r} in an "after" list'
        assert i not in seen, 'pieces wait on each other in a circle: ' + ' -> '.join(seen + (i,))
        if i not in finish:
            start[i] = max((end(a, seen + (i,)) for a in by[i].get('after', [])), default=0.0)
            finish[i] = start[i] + minutes(by[i]['minutes'])
        return finish[i]

    total = max(end(i) for i in by)
    late = {}   # latest finish that does not delay the round
    for i in sorted(by, key=lambda i: -finish[i]):
        late[i] = min((late[j] - minutes(by[j]['minutes']) for j in by if i in by[j].get('after', [])), default=total)
    slack = {i: late[i] - finish[i] for i in by}
    path = [i for i in sorted(by, key=lambda i: start[i]) if slack[i] < 1e-9]
    marks = sorted({start[i] for i in by})
    peak = max(sum(1 for i in by if start[i] <= t < finish[i]) for t in marks)
    work = sum(minutes(p['minutes']) for p in pieces)
    return {'total': total, 'path': path, 'start': start, 'finish': finish, 'slack': slack, 'peak': peak,
            'work': work, 'speedup': work / total, 'serial': total / work}


def report(pieces):
    r = solve(pieces)
    print(f"shortest possible round: {r['total']:.1f} min; peak agents alive at once: {r['peak']}")
    print('critical path (only these shorten the round): ' + ' -> '.join(r['path']))
    for p in sorted(pieces, key=lambda p: r['start'][p['id']]):
        i = p['id']
        print(f"  {i:28} {p.get('model', ''):7} start {r['start'][i]:5.1f}  end {r['finish'][i]:5.1f}  slack {r['slack'][i]:5.1f}")
    # Gantt chart: one bar per piece on a shared timeline ('#' on the critical path, '=' off it)
    w = 60 / r['total']
    print('timeline, 0 to %.0f min:' % r['total'])
    for p in sorted(pieces, key=lambda p: r['start'][p['id']]):
        i = p['id']
        a0, b0 = round(r['start'][i] * w), max(round(r['finish'][i] * w), round(r['start'][i] * w) + 1)
        print(f"  {i:28} |{' ' * a0}{('#' if r['slack'][i] < 1e-9 else '=') * (b0 - a0)}{' ' * (60 - b0)}|")
    # Amdahl's law: the part that cannot run side by side (the critical path) caps the gain from more agents
    print(f"work in the round: {r['work']:.0f} agent-minutes; one agent alone would need that long; "
          f"speed-up from running side by side: {r['speedup']:.1f}x (the most this plan allows: the critical path is "
          f"{100 * r['serial']:.0f}% of the work, and no number of agents beats 1 / that share)")
    # how many workers the plan needs: at least work / target (nobody idle), at most the peak (everything side by side)
    import math
    target = TARGET if TARGET else r['total']
    least = math.ceil(r['work'] / target)
    print(f"workers: to finish in {target:.0f} min this plan needs at least {least} at once (work / time) and can use at most "
          f"{r['peak']} (its widest point)" + ('' if r['total'] <= target + 1e-9 else
          f"; it CANNOT finish in {target:.0f} min: its critical path alone is {r['total']:.1f} min, so split a piece on that path"))
    # hand-offs: what must start the moment each piece ends, so nobody waits on the dispatcher
    by = {p['id']: p for p in pieces}
    print('hand-offs (start these the moment the piece on the left reports):')
    for p in sorted(pieces, key=lambda p: r['finish'][p['id']]):
        nxt = [q['id'] for q in pieces if q.get('after') and max(q['after'], key=lambda a: r['finish'][a]) == p['id']]
        if nxt:
            print(f"  at {r['finish'][p['id']]:5.1f} min, {p['id']} -> " + ', '.join(nxt))
    idle = [(i, sl) for i, sl in r['slack'].items() if sl > 5 and not any(i in q.get('after', []) for q in pieces if r['slack'][q['id']] < 1e-9)]
    if idle:
        print('room to spare (these end early and nothing on the critical path waits for them: give them more, or start them later): '
              + ', '.join(f"{i} ({sl:.0f} min)" for i, sl in sorted(idle, key=lambda t: -t[1])))
    levels = {}
    for p in pieces:
        levels[p.get('model', '?')] = levels.get(p.get('model', '?'), 0) + 1
    print('pyramid: ' + ', '.join(f"{n} {m}" for m, n in sorted(levels.items(), key=lambda kv: -kv[1])))
    return r


def selftest():
    plan = [{'id': 'h1', 'model': 'haiku', 'minutes': 1}, {'id': 'h2', 'model': 'haiku', 'minutes': 2},
            {'id': 'a', 'model': 'sonnet', 'minutes': 5, 'after': ['h1', 'h2']},
            {'id': 'b', 'model': 'sonnet', 'minutes': [10, 14, 24], 'after': ['h2']},
            {'id': 'lead', 'model': 'opus', 'minutes': 13, 'after': ['a', 'b']},
            {'id': 'solo', 'model': 'opus', 'minutes': 20}]
    r = solve(plan)
    assert abs(r['total'] - 30) < 1e-9 and r['path'] == ['h2', 'b', 'lead'], r   # b: (10+56+24)/6 = 15
    assert abs(r['slack']['a'] - 10) < 1e-9 and abs(r['slack']['solo'] - 10) < 1e-9 and r['peak'] == 3, r
    assert abs(r['work'] - 56) < 1e-9 and abs(r['speedup'] - 56 / 30) < 1e-9 and abs(r['serial'] - 30 / 56) < 1e-9, r
    report(plan)   # (the printout must not crash)
    for bad in ([{'id': 'x', 'minutes': 1, 'after': ['y']}, {'id': 'y', 'minutes': 1, 'after': ['x']}], [{'id': 'x', 'minutes': 1, 'after': ['nope']}]):
        try:
            solve(bad)
            raise SystemExit('a bad plan was accepted')
        except AssertionError:
            pass
    print('selftest ok')


if __name__ == '__main__':
    args = sys.argv[1:]
    if '--target' in args:
        TARGET = float(args.pop(args.index('--target') + 1))
        args.remove('--target')
    selftest() if args == ['--selftest'] else report(json.load(open(args[0], encoding='utf8')))
