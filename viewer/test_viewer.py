"""python test_viewer.py: the shape of a small round, that a round stays after the plugin cleared it away, and the atoms of a team run before and after it is scored."""
import json
import os
import tempfile

with tempfile.TemporaryDirectory() as T:
    os.environ.update(BIGBOSS_VIEWER_KEPT=T + '/kept', BIGBOSS_STATE=T + '/state')
    import viewer
    log = lambda s, by, a, b: {'stage': s, 'by': by, 't0': a, 't1': b}
    job = lambda lane, **k: {'from': lane, 'stage': 'build', 'what': '', 'files': [], 'after': [], 'log': [], **k}
    items = {'A': job('A', stage='split', log=[log('scout', 'Haiku-1', 1, 5)]), 'B': job('B', stage='split', log=[log('scout', 'Haiku-1', 5, 9)]),
             'a1': job('A', files=['C:\\p\\src\\x.c:12'], log=[log('build', 'Sonnet-1', 10, 20)], stage='done'), 'a2': job('A', holder='Sonnet-2', after=['a1']),
             'b1': job('B', files=['src/X.c (new)', 'only.c'], uses=['A', 'gone']), 'x1': job('B', stage='cancelled'),
             'shared-info': job('shared-info', stage='done', tie=True), 'A-check': job('A', of=['a1', 'a2'], stage='done'), 'B-check': job('B', of=['b1'], stage='audit'),
             'merge-1': job('merge-1', of=['A-check', 'B-check'], lanes=['A', 'B'], whole=False, stage='done', born=30),
             'merge-2': job('merge-2', of=['merge-1'], lanes=['A', 'B'], whole=True, stage='merge', born=40)}
    x = {'session': 's', 'board': 'C:/r/t1', 'go': True, 'go_msg': 1, 'items': items, 'men': {'Sonnet-2': {'model': 'sonnet', 't': 21}}}
    r = viewer.shape(x)
    n = {k['id']: k for k in r['nodes']}
    assert set(n) == {'j:a1', 'j:a2', 'j:b1', 'l:A', 'l:B', 'm:merge-1', 'm:merge-2', 'program', 'f:src/x.c'}, set(n)
    assert n['j:a1']['born'] == 5 and n['j:b1']['born'] == 9 and n['f:src/x.c']['born'] == 9 and n['j:a2']['now'] == [21, 'Sonnet-2', 'sonnet']
    b = {tuple(k) for k in r['bonds']}
    assert {('j:b1', 'l:A', 'uses'), ('j:a2', 'j:a1', 'after'), ('l:A', 'm:merge-1', 'merge'), ('m:merge-1', 'm:merge-2', 'merge'), ('m:merge-2', 'program', 'merge')} <= b
    assert ('m:merge-1', 'program', 'merge') not in b and len(b) == 11, b
    assert all(p in n and q in n for p, q, _ in b)
    os.makedirs(T + '/state')
    put = lambda d: open(T + '/state/stamp.json', 'w').write(json.dumps(d))
    R = viewer.Rounds([])
    put({'plans': [{**x, 'go': False, 'go_msg': None}]})
    R.look()
    assert [q['state'] for q in R.list()] == ['not started']
    put({'plans': [x, {'broken': 1}]})
    R.look()
    assert [q['state'] for q in R.list()] == ['running']
    os.utime(T + '/state/stamp.json', (1, 1))
    R.all[R.list()[0]['key']]['v'] = 0
    R.look()
    assert [q['state'] for q in R.list()] == ['quiet']
    put({'plans': []})
    R.look()
    assert [q['state'] for q in R.list()] == ['stopped'] == [q['state'] for q in viewer.Rounds([]).list()]
    # a run of a team structure
    at = lambda place, stage='done', on=(), log=((1, 2),), **k: {'place': place, 'what': '', 'level': 'haiku', 'stage': stage, 'on': list(on), 'log': [{'by': 'h', 't0': a, 't1': b} for a, b in log], **k}
    run = {'session': 'r', 'go': True, 'go_msg': 1, 'ended': 60, 'items': {'a0': at('nucleus', landed=3), 'a1': at('x.py:A', 'cancelled', ['a0'], [(4, 6)], open='no'), 'a2': at('x.py:A', on=['a0'], log=[(7, 9)], landed=10),
           'a3': at('x.py:B', on=['a0'], log=[(4, 9)], landed=11), 'a4': at('y.py:C', on=['a0'], log=[(4, 8)], landed=12), 'a5': at('gone', 'cancelled', ['a0'], [])}}
    top = T + '/tests'
    for n in ('state/molecules-lib-run2', 'state/compound-lib-run1', 'runs/molecules-lib-run2', 'runs/compound-lib-run1', 'fake/state'):
        os.makedirs(f'{top}/{n}')
    save = lambda p, d: open(f'{top}/{p}', 'w').write(json.dumps(d))
    R = viewer.Rounds([top])
    save('fake/state/stamp.json', {'plans': [{**x, 'session': 'free test'}]})
    save('state/molecules-lib-run2/stamp.json', {'plans': [run]})
    R.look()
    new = [q for q in R.list() if q['group']]
    assert [(q['name'], q['how'], q['state']) for q in new] == [('Molecular, run 2', 'molecules', 'finished')] and not any(q['source'] == 'state' for q in R.all.values()), R.list()
    r = R.all[new[0]['key']]
    n = {k['id']: k for k in r['nodes']}
    assert list(n) == ['a0', 'a1', 'a2', 'a3', 'a4'] and n['a2']['again'] == 'a1' and n['a1']['wrong'] == [[6, 'no']] and n['a3']['born'] == 3 and n['a2']['born'] == 7 and r['bonds'] == [] and r['result'] is None
    save('runs/molecules-lib-run2/run.json', {'teams': [['x.py:A', 'x.py:B', 'y.py:C']]})
    save('runs/molecules-lib-run2/result.json', {'molecules': [[9, 1, [[1, 1]]], [10, 2, [[1, 2]]], [12, 2, [[2, 1], [1, 1]]], [20, 1, [[3, 1]]]], 'contacts': [{'atom': 'a3', 'fits': False, 'why': 'late'}], 'hidden_passed': 1, 'hidden_n': 2})
    R.look()
    r = R.all[new[0]['key']]
    assert r['bonds'][0] == ['a2', 'a3', 13, True] and len(r['bonds']) == 2 and r['bonds'][1][2:] == [21, True] and r['nodes'][3]['wrong'] == [[9, 'late']] and r['guess'], r
    save('state/compound-lib-run1/stamp.json', {'plans': [{**run, 'session': 'c'}]})
    save('runs/compound-lib-run1/result.json', {'bonds': [{'a': 'x.py:A.method', 'b': 'y.py:C', 't': 5, 'fits': False}, {'a': 'z.py:Nobody', 'b': 'y.py:C', 't': 5, 'fits': True}]})
    R.look()
    assert [q['bonds'] for q in R.all.values() if q['source'].startswith('compound')] == [[['a2', 'a4', 6, False]]]
    assert viewer.label('compound_late-simpy-run3', '')[0] == 'Compound (joined at the end), run 3' and viewer.label('seedless-simpy-run1', '')[:2] == ('Crystal without a nucleus, run 1', 'lattice') and viewer.label('living_word-a-b-run1', '')[1:] == ('living', 'a-b') and viewer.label('layout-pt19-crystal', '')[2] == 'layout'
print('ALL OK')
