"""python test_viewer.py: the shape of a small round, and that a round stays after the plugin cleared it away."""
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
print('ALL OK')
