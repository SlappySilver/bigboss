"""Big Boss viewer: the structure of a round in 3D, live, in the browser. It only reads the rounds; it never writes to them.

    python viewer.py [folder ...]     folders with more rounds: test setups with a state folder of their own, or saved rounds

A round is gone from the plugin's state when the next one starts. So the viewer keeps the shape of each round it saw (a few KB) in ~/.claude/bigboss-viewer.
"""
import hashlib
import http.server
import json
import os
import re
import sys
import threading
import time
import webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))
HOME = os.path.join(os.path.expanduser('~'), '.claude')
KEPT = os.environ.get('BIGBOSS_VIEWER_KEPT') or os.path.join(HOME, 'bigboss-viewer')
STATE = os.environ.get('BIGBOSS_STATE') or os.path.join(HOME, 'bigboss-state')
PORT = int(os.environ.get('BIGBOSS_VIEWER_PORT', 8765))
QUIET = 1800   # seconds without any change: the round hangs or was left
SKIP = {'.git', 'node_modules', 'venv', '.venv', '__pycache__', 'commit0', 'site-packages'}
FILES = {'/': ('index.html', 'text/html'), '/three.js': ('three/three.module.min.js', 'text/javascript'), '/orbit.js': ('three/OrbitControls.js', 'text/javascript')}


def _file(f):
    """One name for a file, however a helper wrote it: its last folder and its name."""
    f = re.sub(r'(:\d.*|\s*\(.*)$', '', str(f).replace(chr(92), '/').strip().lower())
    return '/'.join(f.strip('/').split('/')[-2:])


def shape(x, source=''):
    """A round of the plugin as things and bonds. Works for 3.0, 3.1 and the test versions, which lack some fields."""
    items, men = x['items'], x.get('men', {})
    model = lambda by: men.get(by, {}).get('model') or by.split('-')[0].lower()
    runs = lambda it: [[l['t0'], l['t1'], l['by'], model(l['by']), l['stage']] for l in it.get('log', ())]
    start = x.get('go_msg') or min((l['t0'] for it in items.values() for l in it.get('log', ())), default=x.get('time', 0))
    listed = {i: r[1] for i, it in items.items() for r in runs(it) if r[4] == 'scout'}   # when a task's jobs were on the board
    live = {i: it for i, it in items.items() if it['stage'] not in ('split', 'cancelled')}
    jobs = {i: it for i, it in live.items() if not {'of', 'tie'} & {*it} and it['stage'] != 'tie' and i != 'shared-info'}
    checks = {i: it for i, it in live.items() if 'of' in it and 'lanes' not in it}
    merges = {i: it for i, it in live.items() if 'lanes' in it}
    lanes = dict.fromkeys(it['from'] for it in jobs.values())
    nodes, bonds, held = [], [], {}

    def add(i, kind, it, name, born):
        h = it.get('holder')
        nodes.append({'id': i, 'kind': kind, 'name': name, 'what': str(it.get('what', ''))[:400], 'born': max(born, start), 'stage': it.get('stage', ''), 'runs': runs(it),
                      'now': [men.get(h, {}).get('t') or it.get('begun') or start, h, model(h)] if h else None, 'open': str(it.get('open') or '')[:300], 'short': bool(it.get('short'))})

    for i, it in jobs.items():
        born = start if it['stage'] == 'scout' else listed.get(it.get('task') or it['from'], start)
        add('j:' + i, 'job', it, i, min([born, *(r[0] for r in runs(it))]))
        nodes[-1].update(lane=it['from'], files=len(it.get('files', ())), model=it.get('level', ''))
        bonds.append(['j:' + i, 'l:' + it['from'], 'lane'])
        for kind in ('uses', 'after'):
            for u in it.get(kind, ()):
                to = 'j:' + u if u in jobs else 'l:' + u if u in lanes else ''
                if to and to != 'l:' + it['from'] and u != i:
                    bonds.append(['j:' + i, to, kind])
        for f in {_file(f) for f in it.get('files', ())} - {''}:
            held.setdefault(f, {}).setdefault(it['from'], nodes[-1]['born'])
    born = {n['id']: n['born'] for n in nodes}
    for l in lanes:
        mine = [i for i, it in jobs.items() if it['from'] == l]
        seen = [it for it in checks.values() if it['from'] == l]
        add('l:' + l, 'lane', {'what': items.get(l, {}).get('what') or f'{len(mine)} jobs', 'stage': seen[-1]['stage'] if seen else 'open', 'holder': seen[-1].get('holder') if seen else None,
                               'open': seen[-1].get('open') if seen else '', 'log': [r for it in seen for r in it['log']]}, l, min(born['j:' + i] for i in mine))
        nodes[-1].update(jobs=len(mine), landed=x.get('landed', {}).get(l))
    for i, it in merges.items():
        add('m:' + i, 'merge', it, i, it.get('born') or min((r[0] for r in runs(it)), default=start))
        for o in it['of']:
            to = 'm:' + o if o in merges else 'l:' + checks[o]['from'] if o in checks else ''
            if to in {n['id'] for n in nodes}:
                bonds.append([to, 'm:' + i, 'merge'])
        if it.get('whole', True):   # 3.0 knew no groups: every merge went into the program
            bonds.append(['m:' + i, 'program', 'merge'])
    add('program', 'program', {'what': 'The new program: everything ends up here.', 'stage': 'done' if x.get('ended') else 'open'}, 'the program',
        min((n['born'] for n in nodes if n['kind'] == 'merge'), default=time.time() * 2))
    for f, by in held.items():
        if len(by) > 1:
            nodes.append({'id': 'f:' + f, 'kind': 'file', 'name': f, 'born': sorted(by.values())[1], 'lanes': len(by)})
            bonds += [['f:' + f, 'l:' + l, 'file'] for l in by]
    grown = x.get('grown') or {}
    name = (x.get('closed') or {}).get('name') or os.path.basename(str(x.get('board', '')).rstrip('/' + chr(92))) or 'round'
    return {'name': name, 'task': str(x.get('task', ''))[:200], 'source': source, 'start': start, 'end': x.get('ended'), 'go': bool(x.get('go')), 'nodes': nodes, 'bonds': bonds,
            'grown': grown.get('mode', ''), 'planned': grown.get('planned'), 'moves': len(grown.get('moves', ())), 'cells': any(n.get('model') for n in nodes)}


def _key(x):
    return hashlib.sha1(f"{x.get('session')}|{x.get('board')}|{x.get('go_msg')}".encode()).hexdigest()[:12]


def _read(p):
    """All at once and closed again: on Windows an open file would hold up the round that wants to replace it."""
    try:
        with open(p, 'rb') as f:
            raw = f.read()
        return json.loads(raw.decode('utf-8-sig'))
    except (OSError, ValueError):
        return None


class Rounds:
    def __init__(self, folders):
        self.folders, self.seen, self.all, self.lock = folders, {}, {}, threading.Lock()
        os.makedirs(KEPT, exist_ok=True)
        for f in os.listdir(KEPT):
            d = _read(os.path.join(KEPT, f)) if f.endswith('.json') else None
            if d:
                self.all[f[:-5]] = {**d, 'here': False}

    def places(self):
        yield os.path.join(STATE, 'stamp.json')
        for top in self.folders:
            for d, sub, files in os.walk(top):
                sub[:] = [s for s in sub if s not in SKIP and not os.path.isjunction(os.path.join(d, s))]
                yield from (os.path.join(d, f) for f in files if f == 'stamp.json' or f.endswith('.json') and os.path.basename(d) == 'rounds')

    def look(self):
        for p in self.places():
            try:
                s = os.stat(p)
            except OSError:
                continue
            if self.seen.get(p, (0,))[0] == (s.st_mtime_ns, s.st_size):
                continue
            d = _read(p)
            if not isinstance(d, dict):
                continue   # caught in the middle of a write: the next look gets it
            keys = set()
            for x in [d['round']] if isinstance(d.get('round'), dict) else d.get('plans', []):
                try:
                    k, r = _key(x), shape(x, '' if os.path.dirname(p) == STATE else os.path.basename(os.path.dirname(p)))
                except (KeyError, TypeError, AttributeError, ValueError) as e:   # a test version with other fields: say so, show the rest
                    print(f'{p}: a round could not be read: {e!r}', file=sys.stderr)
                    continue
                keys.add(k)
                r['here'] = p.endswith('stamp.json')
                r['v'] = s.st_mtime
                if k in self.all and (not r['here'] or self.all[k].get('v', 0) > s.st_mtime):   # a saved copy adds nothing to a round that is known
                    continue
                with self.lock:
                    self.all[k] = r
                if r['go']:
                    t = os.path.join(KEPT, k + '.json')
                    with open(t + '.tmp', 'w', encoding='utf8') as f:
                        json.dump(r, f)
                    os.replace(t + '.tmp', t)
            for k in self.seen.get(p, (0, set()))[1] - keys:   # over, and cleared away
                if k in self.all and not self.all[k]['go']:   # a plan that was changed or got its go: that one is another entry
                    with self.lock:
                        del self.all[k]
                elif k in self.all:
                    self.all[k]['here'] = False
            self.seen[p] = ((s.st_mtime_ns, s.st_size), keys)

    def watch(self):
        while True:
            try:
                self.look()
            except OSError as e:
                print(e, file=sys.stderr)
            time.sleep(1.5)

    def list(self):
        with self.lock:
            return sorted(({'key': k, 'v': r['v'], 'name': r['name'], 'task': r['task'], 'source': r['source'], 'start': r['start'], 'grown': r['grown'], 'jobs': sum(n['kind'] == 'job' for n in r['nodes']),
                            'state': 'finished' if r['end'] else 'not started' if not r['go'] else 'stopped' if not r['here'] else 'running' if time.time() - r['v'] < QUIET else 'quiet'} for k, r in self.all.items()), key=lambda r: -r['start'])


def serve(rounds, port):
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            path = self.path.split('?')[0]
            if self.headers.get('Host', '').split(':')[0] not in ('127.0.0.1', 'localhost'):   # another web page must not read the rounds
                return self.send_error(403)
            if path in FILES:
                with open(os.path.join(HERE, FILES[path][0]), 'rb') as f:
                    return self.out(f.read(), FILES[path][1])
            if path == '/rounds':
                return self.out(json.dumps(rounds.list()).encode(), 'application/json')
            r = rounds.all.get(path[len('/round/'):]) if path.startswith('/round/') else None
            return self.out(json.dumps(r).encode(), 'application/json') if r else self.send_error(404)

        def out(self, body, kind):
            self.send_response(200)
            self.send_header('Content-Type', kind + '; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-cache')
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass
    http.server.ThreadingHTTPServer.allow_reuse_address = False   # Windows would let two viewers share the port
    return http.server.ThreadingHTTPServer(('127.0.0.1', port), H)


if __name__ == '__main__':
    url = f'http://127.0.0.1:{PORT}/'
    quiet = '--no-browser' in sys.argv
    rounds = Rounds([a for a in sys.argv[1:] if not a.startswith('--')])
    try:
        srv = serve(rounds, PORT)
    except OSError:   # it runs already: only show it
        print(f'The viewer is already running: {url}')
        quiet or webbrowser.open(url)
        sys.exit()
    threading.Thread(target=rounds.watch, daemon=True).start()
    print(f'Big Boss viewer: {url}\nClose this window to stop it.')
    quiet or webbrowser.open(url)
    srv.serve_forever()
