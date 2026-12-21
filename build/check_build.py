"""Static checks for the web build (run from luceo-web):  python build/check_build.py

Checks every screen in app/manifest.js for broken links, unreachable screens, dead ends,
state changes that can't find their component, missing images, unknown variables and
unsupported actions/triggers. Exits with code 1 if anything is wrong.
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, 'app')
src = open(os.path.join(APP, 'manifest.js'), encoding='utf-8').read()
M = json.loads(src[src.index('=') + 1:].rstrip().rstrip(';'))
screens, cells, variables = M['screens'], M['cells'], M['vars']

errors, warnings = [], []
TRIGGERS = {'ON_CLICK', 'ON_PRESS', 'ON_DRAG', 'AFTER_TIMEOUT'}
ACTIONS = {'NODE', 'BACK', 'SET_VARIABLE', 'CONDITIONAL'}


def var_refs(x, out):
    if isinstance(x, dict):
        if x.get('type') == 'VARIABLE_ALIAS':
            out.add((x.get('value') or {}).get('id') or x.get('id'))
        for v in x.values():
            var_refs(v, out)
    elif isinstance(x, list):
        for v in x:
            var_refs(v, out)


def walk_actions(actions, where, chain, nav):
    for a in actions:
        t = a['type']
        if t not in ACTIONS:
            errors.append(f'{where}: unsupported action {t}')
        if t == 'NODE':
            if a.get('nav') == 'CHANGE_TO':
                if not any(a['d'] in L['v'] for L in chain):
                    errors.append(f'{where}: state change to {a["d"]} has no matching component')
            elif a.get('nav') in ('NAVIGATE', 'SWAP'):
                nav.add(a['d'])
                if a['d'] not in screens:
                    errors.append(f'{where}: link to {a["d"]} leads outside the build')
            else:
                errors.append(f'{where}: unsupported navigation {a.get("nav")}')
        elif t == 'BACK':
            nav.add('BACK')
        elif t == 'SET_VARIABLE':
            if a['vid'] not in variables:
                errors.append(f'{where}: unknown variable {a["vid"]}')
        elif t == 'CONDITIONAL':
            for b in a['cb']:
                walk_actions(b['a'], where, chain, nav)
    refs = set()
    var_refs(actions, refs)
    for r in refs:
        if r not in variables:
            errors.append(f'{where}: unknown variable {r}')


def walk_reactions(rs, where, chain, nav):
    for r in rs or []:
        if r['t'] not in TRIGGERS:
            errors.append(f'{where}: unsupported trigger {r["t"]}')
        walk_actions(r['a'], where, chain, nav)


def need_img(key, where):
    if key not in cells:
        errors.append(f'{where}: image {key} missing from manifest')
    elif not os.path.exists(os.path.join(APP, 'img', key + '.webp')):
        errors.append(f'{where}: image file img/{key}.webp missing')


def walk_layer(L, where, chain, nav):
    chain = [L] + chain
    if L['cur'] not in L['v']:
        errors.append(f'{where}/{L["n"]}: start state {L["cur"]} missing')
    for vid, v in L['v'].items():
        w = f'{where}/{L["n"]}/{v["n"]}'
        need_img(v['img'], w)
        for h in v.get('hot', []):
            walk_reactions(h['r'], w, chain, nav)
        walk_reactions(v.get('r'), w, chain, nav)
        for c in v.get('layers', []):
            walk_layer(c, w, chain, nav)


def spoken(x):
    # every line Bobby can say: speakers, replies, tap spots, arrival lines
    if isinstance(x, dict):
        for k, v in x.items():
            if k in ('text', 'say', 'speech', 'after', 'afterAll', 'when'):
                yield from (t for t in ([v] if isinstance(v, str) else list(strings(v))))
            else:
                yield from spoken(v)
    elif isinstance(x, list):
        for v in x:
            yield from spoken(v)


def strings(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, (dict, list)):
        for v in (x.values() if isinstance(x, dict) else x):
            yield from strings(v)


edges = {}
for sid, s in screens.items():
    # a speaker that still carries its English layer name would be read out loud as "speaker, tap to listen"
    for t in spoken(s):
        if 'tap to' in t or 'speaker' in t.lower() or '\U0001f50a' in t:
            errors.append(f'{s["n"][:24]} [{sid}]: Bobby would read out a layer name: {t[:60]!r}')
    where = s['n'].split(' ')[0] + ' [' + sid + ']'
    nav = set()
    need_img(s['img'], where)
    walk_reactions(s['r'], where, [], nav)
    for h in s['hot']:
        walk_reactions(h['r'], where, [], nav)
    for L in s['layers']:
        walk_layer(L, where, [], nav)
    for t in s.get('vt', []):
        if t['vid'] not in variables:
            errors.append(f'{where}: live text uses unknown variable {t["vid"]}')
    edges[sid] = nav
    if not nav:
        errors.append(f'{where}: dead end – no way forward')
    if not s.get('speech') and not s['rep'] and s.get('part') not in ('unity', 'onboarding', 'hub'):
        warnings.append(f'{where}: Bobby has nothing to say on this screen')

# reachability from the start screen
seen, todo = set(), [M['start']]
while todo:
    sid = todo.pop()
    if sid in seen or sid not in screens:
        continue
    seen.add(sid)
    todo.extend(d for d in edges[sid] if d != 'BACK')
for sid in screens:
    if sid not in seen:
        warnings.append(f'{screens[sid]["n"][:40]} [{sid}]: not reachable from the start (facilitator menu only)')

print(f'{len(screens)} screens, {len(cells)} images, {len(seen)} reachable from the start')
for w in warnings:
    print('WARN ', w)
for e in errors:
    print('ERROR', e)
print('OK – no errors' if not errors else f'{len(errors)} errors')
sys.exit(1 if errors else 0)
