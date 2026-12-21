"""Turn the Figma export (build/full/manifest_<part>_<n>.svg + atlas_<part>_<n>.png) into the web app.

Writes app/img/*.webp and app/manifest.js.
Run from the luceo-web folder:  python build/build.py            (images + data)
                                python build/build.py --text-only (data only, after text/speech edits)
"""
import glob
import html
import json
import os
import re
import sys
from concurrent.futures import ProcessPoolExecutor

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = os.path.join(ROOT, 'build')
SRC = os.path.join(BUILD, 'full')
APP = os.path.join(ROOT, 'app')
OUT = os.path.join(APP, 'img')
SCALE = 2  # atlases are exported at 2x
START = '19:587'  # A1 · Welcome & name

# Praise toasts speak their text when they appear (keyed by the toast's layer name in Figma).
PRAISE = {'Good choice!': 'Gute Wahl!', 'Wow, strong voice!': 'Wow, deine Mut-Stimme ist kräftig – super!',
          'Nice and calm!': 'Schön ruhig!'}

# Prototype variables (Figma "Prototype state" collection) and their start values.
VARS = {
    'VariableID:365:1677': {'n': 'm2/expectation happened', 't': 'BOOLEAN', 'v': False},
    'VariableID:553:5059': {'n': 'harvest/points', 't': 'FLOAT', 'v': 12},
    'VariableID:553:5060': {'n': 'harvest/points label', 't': 'STRING', 'v': '12'},
    'VariableID:645:8344': {'n': 'mw4/path 2 · fine with mistakes', 't': 'BOOLEAN', 'v': False},
    'VariableID:720:8503': {'n': 'm1/lesson 3 done', 't': 'BOOLEAN', 'v': False},
    'VariableID:788:9023': {'n': 'm1/map fog', 't': 'BOOLEAN', 'v': True},
    'VariableID:996:11337': {'n': 'm1/L3 chosen goal', 't': 'FLOAT', 'v': 1},
    'VariableID:998:11337': {'n': 'm5/chosen worry', 't': 'STRING', 'v': 'none'},
    'VariableID:998:11338': {'n': 'm5/chosen calm', 't': 'STRING', 'v': 'none'},
    # the path to the summit (L3-21v2): how many steps are placed, the station of each card, what each station shows
    'VariableID:1068:11486': {'n': 'path/steps placed', 't': 'FLOAT', 'v': 0},
    **{f'VariableID:1068:{11486 + i}': {'n': f'path/card {i}', 't': 'STRING', 'v': 'none'} for i in range(1, 6)},
    **{f'VariableID:1068:{11491 + i}': {'n': f'path/station {i}', 't': 'STRING', 'v': 'none'} for i in range(1, 6)},
    # the courage thoughts picked on L3-10v2 / v2b / v2c and the number of collected cards
    **{f'VariableID:1068:{11496 + i}': {'n': f'courage/thought {i}', 't': 'STRING', 'v': 'none'} for i in range(1, 4)},
    'VariableID:1068:11500': {'n': 'courage/cards label', 't': 'STRING', 'v': '0'},
}
# Where the small "hear it again" Bobby sits on screens that don't show Bobby: the same corner everywhere,
# moved only where something is already in that place.
AGAIN = [750, 14]
# beside the Pause button or the subtitle button
AGAIN_AT = {'L1-06': [694, 17], 'L1-09': [694, 17], 'M5-02': [658, 14], 'M5-02v2': [658, 14]}
VAR_BY_NAME = {v['n']: k for k, v in VARS.items()}


def var_id(name):
    if name not in VAR_BY_NAME:
        sys.exit(f'speech_de.json: unknown variable {name!r} (see VARS in build.py)')
    return VAR_BY_NAME[name]


def resolve_speech(line):
    # {"while <variable>": A, "otherwise": B} -> Bobby says A while the variable is true, else B
    if isinstance(line, dict):
        cond = [k for k in line if k.startswith('while ')]
        if cond:
            return {'vid': var_id(cond[0][6:]), 'yes': resolve_speech(line[cond[0]]), 'no': resolve_speech(line.get('otherwise'))}
    return line


def read_part(part):
    files = sorted(glob.glob(os.path.join(SRC, f'manifest_{part}_*.svg')),
                   key=lambda f: int(re.search(r'_(\d+)\.svg$', f).group(1)))
    text = ''
    for f in files:
        svg = open(f, encoding='utf-8').read()
        text += html.unescape(''.join(re.findall(r'<tspan[^>]*>(.*?)</tspan>', svg, re.S)))
    return json.loads(text)


def add_praise(layers):
    for layer in layers:
        if 'praise toast' in layer['n']:
            key = layer['n'].split('·')[-1].strip()
            layer['say'] = PRAISE.get(key, key)
        for v in layer['v'].values():
            add_praise(v.get('layers', []))


def all_parts(s):
    # the screen itself and every state of its interactive parts: things with tap areas ('hot') and speakers ('rep')
    yield s
    todo = list(s['layers'])
    while todo:
        for v in todo.pop()['v'].values():
            yield v
            todo.extend(v.get('layers', []))


def add_picture_lines(s):
    # tapping a picture says the line on its speaker (Simone 26.11: every text should be readable aloud by tapping it)
    for part in all_parts(s):
        for h in part.get('hot', []):
            x, y, w, hh = h['b']
            inside = [r for r in part.get('rep', []) if not r.get('tap')
                      and x - 1 <= r['b'][0] and y - 1 <= r['b'][1]
                      and r['b'][0] + r['b'][2] <= x + w + 1 and r['b'][1] + r['b'][3] <= y + hh + 1]
            if len(inside) == 1 and 'say' not in h:
                h['say'] = inside[0]['text']


def slice_one(job):
    atlas_path, key, x, y, w, h = job
    with Image.open(atlas_path) as im:
        im.crop((x * SCALE, y * SCALE, (x + w) * SCALE, (y + h) * SCALE)).save(
            os.path.join(OUT, key + '.webp'), 'WEBP', quality=88, method=4)
    return key


def main():
    parts = sorted({re.search(r'manifest_([a-z0-9]+)_', f).group(1) for f in glob.glob(os.path.join(SRC, 'manifest_*.svg'))})
    screens, cells, jobs = {}, {}, []
    for part in parts:
        m = read_part(part)
        for key, (a, x, y, w, h, pad) in m['cells'].items():
            cells[key] = [0, 0, 0, w, h, pad]
            jobs.append((os.path.join(SRC, f'atlas_{part}_{a}.png'), key, x, y, w, h))
        screens.update(m['screens'])

    speech_path = os.path.join(BUILD, 'speech_de.json')
    speech = json.load(open(speech_path, encoding='utf-8')) if os.path.exists(speech_path) else {}
    for s in screens.values():
        add_praise(s['layers'])
    for sid, s in screens.items():
        code = s['n'].split(' ')[0]
        if sid in speech:
            s['speech'] = resolve_speech(speech[sid])
        elif code in speech:
            s['speech'] = resolve_speech(speech[code])
        # "CODE | Variant name": Bobby's reply when the child picks that state of an interactive part
        # "CODE | tap x,y,w,h": a spot on the screen that makes Bobby say the line when tapped
        # "CODE | while <variable> | tap x,y,w,h": the same, only while that variable is true (e.g. the map fog)
        for key, line in speech.items():
            # keys start with the screen code, or with the frame id for screens that share a code (SHARED · …)
            pre = sid if key.startswith(sid + ' | ') else code if key.startswith(code + ' | ') else None
            if pre is None or (pre == code and code == 'SHARED'):
                continue
            what = key[len(pre) + 3:]
            # "CODE | after": Bobby's reaction once the child has chosen / pressed / tapped (never on arrival)
            # "CODE | after all": once every tappable part on the screen has been used (e.g. all fruit collected)
            if what in ('after', 'after all'):
                s['afterAll' if what == 'after all' else 'after'] = resolve_speech(line)
                continue
            # "CODE | when <variable> = <value>": said once a tap has brought the variable to that value (e.g. all 5 steps placed)
            if what.startswith('when '):
                name, value = what[5:].rsplit(' = ', 1)
                vid = var_id(name)
                s.setdefault('when', []).append([vid, float(value) if VARS[vid]['t'] == 'FLOAT' else value, line])
                continue
            # "CODE | item: <layer name>": the name of a thing to tap, said before any reply (e.g. the suitcase tools)
            if what.startswith('item: '):
                items = [h for v in all_parts(s) for h in v.get('hot', []) if h.get('n') == what[6:]]
                if not items:
                    sys.exit(f'speech_de.json: {key!r} matches no tap area on {s["n"]}')
                for h in items:
                    h['say'], h['name'] = line, True
                continue
            # "CODE | part: <part name> | Variant name": the reply only for that tappable part (parts can share variant names)
            part = None
            if what.startswith('part: '):
                part, what = what[6:].split(' | ', 1)
            vid = None
            if what.startswith('while '):
                cond, what = what.split(' | ', 1)
                vid = var_id(cond[6:])
            if what.startswith('tap '):
                x, y, w, h = (float(v) for v in what[4:].split(','))
                spot = {'b': [x, y, w, h], 'text': line, 'tap': True}
                if vid:
                    spot['vid'] = vid
                s['rep'].append(spot)
                continue
            hits = [v for layer in s['layers'] if part is None or part in layer['n'] for v in layer['v'].values() if v['n'] == what]
            if not hits:
                sys.exit(f'speech_de.json: {key!r} matches no variant on {s["n"]}')
            for v in hits:
                v['say'] = line

    # v2 copies (Simone 26.11) replace their originals in the flow: a copy without its own line takes the original's
    # (code "L3-15v2" -> "L3-15", "M5-04v2" -> "M5-04"): the arrival line, "CODE | after" and replies to matching variants
    base_speech = {s['n'].split(' ')[0]: s.get('speech') for s in screens.values()}
    for s in screens.values():
        code = s['n'].split(' ')[0]
        m = re.match(r'^(.+?)v2[a-z]?$', code)
        if not m:
            continue
        base = m.group(1)
        if not s.get('speech'):
            line = speech.get(base, base_speech.get(base))
            s['speech'] = resolve_speech(line) if line else None
        for key, line in speech.items():
            if not key.startswith(base + ' | '):
                continue
            what = key[len(base) + 3:]
            if what in ('after', 'after all'):
                s.setdefault('afterAll' if what == 'after all' else 'after', resolve_speech(line))
            elif not what.startswith(('tap ', 'while ', 'when ', 'item: ')):
                part = None
                if what.startswith('part: '):
                    part, what = what[6:].split(' | ', 1)
                for layer in s['layers']:
                    for v in layer['v'].values() if part is None or part in layer['n'] else []:
                        if v['n'] == what and 'say' not in v:
                            v['say'] = line

    # tap Bobby to hear the screen again; screens without Bobby get a small Bobby button in the corner
    places = json.load(open(os.path.join(BUILD, 'bobby_places.json'), encoding='utf-8'))
    for sid, s in screens.items():
        add_picture_lines(s)
        if sid in places:
            s['bobby'] = places[sid]
        elif s['part'] not in ('unity', 'onboarding') and (s.get('speech') or s['rep']):
            s['again'] = AGAIN_AT.get(s['n'].split(' ')[0], AGAIN)

    if '--text-only' not in sys.argv:
        os.makedirs(OUT, exist_ok=True)
        for old in os.listdir(OUT):
            os.remove(os.path.join(OUT, old))
        with ProcessPoolExecutor() as ex:
            for _ in ex.map(slice_one, jobs, chunksize=8):
                pass

    # entrance animations: one video per screen (app/video/<id>.mp4) + entrance tracks of interactive layers
    motion_path = os.path.join(BUILD, 'video', 'motion_data.json')
    layer_tracks = json.load(open(motion_path, encoding='utf-8'))['layerTracks'] if os.path.exists(motion_path) else {}
    for sid, s in screens.items():
        if os.path.exists(os.path.join(APP, 'video', sid.replace(':', '-') + '.mp4')):
            s['video'] = 'video/' + sid.replace(':', '-') + '.mp4'
        if sid in layer_tracks:
            s['lt'] = layer_tracks[sid]

    manifest = {'start': START, 'scope': list(screens), 'cells': cells, 'screens': screens, 'vars': VARS}
    with open(os.path.join(APP, 'manifest.js'), 'w', encoding='utf-8') as f:
        f.write('window.MANIFEST = ')
        json.dump(manifest, f, ensure_ascii=False)
        f.write(';\n')
    print(f"{len(screens)} screens, {len(cells)} images, parts: {', '.join(parts)}")


if __name__ == '__main__':
    main()
