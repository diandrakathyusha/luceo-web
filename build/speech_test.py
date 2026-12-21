"""Check what Bobby says on the screens from Simone's feedback (group 1), in real-time headless Edge.

Records every utterance handed to speechSynthesis and compares it with build/speech_de.json:
arrival lines, first vs. returning visit, replies to a choice, tap spots, and that dashes split utterances.
Usage (from luceo-web):  python build/speech_test.py
"""
import json
import os
import re
import subprocess
import tempfile
import time
import urllib.request

import websocket

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EDGE = r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'
PORT = 9342
SPEECH = json.load(open(os.path.join(ROOT, 'build', 'speech_de.json'), encoding='utf-8'))
url = 'file:///' + os.path.join(ROOT, 'app', 'index.html').replace('\\', '/').replace(' ', '%20')
PROFILE = tempfile.mkdtemp(prefix='edge-speech-')
proc = subprocess.Popen([EDGE, '--headless=new', '--disable-gpu', f'--remote-debugging-port={PORT}', '--no-first-run',
                         f'--user-data-dir={PROFILE}', '--window-size=1366,768', url],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
n = 0


def call(ws, method, params=None):
    global n
    n += 1
    ws.send(json.dumps({'id': n, 'method': method, 'params': params or {}}))
    while True:
        r = json.loads(ws.recv())
        if r.get('id') == n:
            return r.get('result', {})


def norm(t):
    for ch in '„“”"‚‘–':
        t = t.replace(ch, ' ')
    return re.sub('\\s+([?!.,:])', '\\1', ' '.join(t.split()))


results = []
try:
    for _ in range(50):
        try:
            ws_url = next(t['webSocketDebuggerUrl'] for t in json.load(urllib.request.urlopen(f'http://127.0.0.1:{PORT}/json')) if t['type'] == 'page')
            break
        except Exception:
            time.sleep(0.3)
    ws = websocket.create_connection(ws_url, timeout=120)
    js = lambda e: call(ws, 'Runtime.evaluate', {'expression': e, 'awaitPromise': True, 'returnByValue': True}).get('result', {}).get('value')
    js("new Promise(r=>{const t=setInterval(()=>{if(!document.getElementById('startBtn').disabled){clearInterval(t);r(1)}},100)})")
    # the stand-in voice "finishes" each line quickly, like a real one would (replies that move on wait for it)
    js("window.__said=[];speechSynthesis.speak=u=>{__said.push(u.text);setTimeout(()=>u.onend&&u.onend(),60)};"
       "__luceo.settings.voiceOn=true;__luceo.settings.motion=false;__luceo.settings.clips=false;__luceo.settings.hints=false;document.getElementById('startBtn').click();1")
    time.sleep(1.2)

    def said():
        return js('__said') or []

    def go(sid):
        js(f"__said.length=0;__luceo.go('{sid}');1")
        time.sleep(1.3)
        return said()

    def click(x, y):
        js('__said.length=0;1')
        r = js("(()=>{const r=document.getElementById('stage').getBoundingClientRect();return [r.x,r.y,r.width/798]})()")
        for t in ('mousePressed', 'mouseReleased'):
            call(ws, 'Input.dispatchMouseEvent', {'type': t, 'x': r[0] + x * r[2], 'y': r[1] + y * r[2], 'button': 'left', 'clickCount': 1})
        time.sleep(1.0)
        return said()

    def check(name, parts, want):
        got = norm(' '.join(parts))
        ok = got == norm(want)
        results.append(('PASS' if ok else 'FAIL', name, got[:90] if ok else got, '' if ok else norm(want)))

    hub1 = SPEECH['HUB-01']
    check('HUB-01 first visit', go('357:1519'), hub1['first'])
    go('357:2003')
    check('HUB-01 returning visit', go('357:1519'), hub1['again'])
    A, B, D = '986:11248', '986:11503', '988:11296'
    check('map (gate closed) arrival', go(A), SPEECH['986:11248'])
    check('map: tap the closed gate', click(728, 150), SPEECH['986:11248 | tap 663,60,130,180'])
    check('map (gate ready) arrival', go(B), SPEECH['986:11503'])
    check('mountain world arrival', go(D), SPEECH['HUB-MW'])
    for code, sid in [('L3-01', '381:2105'), ('L3-02', '381:2137'), ('L3-07', '381:2310'), ('L3-08', '381:2338'),
                      ('L3-09', '381:2371'), ('L3-10', '381:2421'), ('L3-13', '381:2538'), ('L3-14', '381:2560')]:
        parts = go(sid)
        check(f'{code} arrival line', parts, SPEECH[code])
    for code, sid in [('L3-02b', '723:8490'), ('L3-03i', '723:8833'), ('L3-03b', '723:9158'), ('L3-03c', '723:9493'),
                      ('L3-08b', '725:8507'), ('L3-09.1', '725:8736'), ('L3-09.2', '725:9089'), ('L3-09.3', '725:9459'),
                      ('L3-09.4', '725:9826'), ('L3-10v2', '725:10181')]:
        check(f'{code} arrival line', go(sid), SPEECH[code])
    go('381:2105')
    check('L3-01 pick the muscles card', click(292 + 236, 112 + 80), SPEECH['L3-01 | Selected=2'])
    go('381:2105')
    check('L3-01 pick the breath card', click(292 + 80, 112 + 80), SPEECH['L3-01 | Selected=1'])
    go('381:2105')
    check('L3-01 pick a wrong card', click(292 + 392, 112 + 80), SPEECH['L3-01 | Selected=3'])
    # ---- replies come after the child acts, never with the question
    man = open(os.path.join(ROOT, 'app', 'manifest.js'), encoding='utf-8').read()
    M = json.loads(man[man.index('{'):man.rindex('}') + 1])

    def part_tap(sid, k, layer=0):
        L = M['screens'][sid]['layers'][layer]
        x, y, w, h = L['v'][L['cur']]['hot'][k]['b']
        return L['b'][0] + x + w / 2, L['b'][1] + y + h / 2

    def cur():
        return js('__luceo.current()')

    def wait_said(secs):
        time.sleep(secs)
        return said()

    check('M5-04 arrival is only the question', go('231:1513'), SPEECH['M5-04'])
    click(*part_tap('231:1513', 0)); check('M5-04 pick a worry -> Bobby thanks the child', wait_said(1.2), SPEECH['M5-04 | after'])
    check('MW4-04 arrival (path 1) is only the question', go('330:1513'), SPEECH['MW4-04']['otherwise'])
    click(*part_tap('330:1513', 2)); check('MW4-04 pick a thought -> reply', wait_said(1.2), SPEECH['MW4-04 | after'])
    go('381:2560')
    check('L3-14 pick "something is wrong" -> reply 2b', click(*part_tap('381:2560', 1)), SPEECH['L3-14 | Selected=2'])
    check('L3-01 arrival does not read the answers', go('381:2105'), SPEECH['L3-01'])
    def tap_now(x, y):
        # tap and read what Bobby says straight away (before an answer that moves on has left the screen)
        js('__said.length=0;1')
        r = js("(()=>{const r=document.getElementById('stage').getBoundingClientRect();return [r.x,r.y,r.width/798]})()")
        for t in ('mousePressed', 'mouseReleased'):
            call(ws, 'Input.dispatchMouseEvent', {'type': t, 'x': r[0] + x * r[2], 'y': r[1] + y * r[2], 'button': 'left', 'clickCount': 1})
        return said(), cur()

    go('139:1546')
    parts, stayed = tap_now(150, 160)
    check('M2-04b tap an answer -> Bobby replies first', parts, SPEECH['M2-04b | after'])
    time.sleep(1.5)
    results.append(('PASS' if stayed == '139:1546' and cur() == '310:1513' else 'FAIL', 'M2-04b waits for the reply, then moves on', [stayed, cur()], ''))
    go('263:1570')
    parts, stayed = tap_now(230 + 87, 290 + 26)
    check('M2-07c tap "Nein" -> short reaction', parts, SPEECH['M2-07c | tap 230,290,174,52'])
    time.sleep(1.2)
    results.append(('PASS' if cur() == '139:1574' else 'FAIL', 'M2-07c moves on to the feeling wave after the reaction', cur(), '139:1574'))
    go('139:1513')
    L = M['screens']['139:1513']['layers'][0]
    v = L['v'][L['cur']]
    press = next(h['b'] for h in v.get('hot', []))
    click(L['b'][0] + press[0] + press[2] / 2, L['b'][1] + press[1] + press[3] / 2)
    check('M2-04a press the cushion -> thanks after a short pause', wait_said(1.3), SPEECH['M2-04a | after'])
    # ---- 17 Dec: pictures, speakers and Bobby himself read their line aloud
    S = M['screens']

    def layer(sid, name):
        return next(i for i, l in enumerate(S[sid]['layers']) if name in l['n'])

    def hot_at(sid, i, j=0, state=None):
        L = S[sid]['layers'][i]
        x, y, w, h = L['v'][state or L['cur']]['hot'][j]['b']
        return L['b'][0] + x + w * .3, L['b'][1] + y + h * .75

    def speaker_at(sid, i, j):
        L = S[sid]['layers'][i]
        r = L['v'][L['cur']]['rep'][j]
        return (L['b'][0] + r['b'][0] + r['b'][2] / 2, L['b'][1] + r['b'][1] + r['b'][3] / 2), r['text']

    for sid, name in [('915:9397', 'L3-15'), ('915:9779', 'L3-18'), ('983:13063', 'L3-20'), ('915:10719', 'M5-04'), ('915:10842', 'M5-05 · pick')]:
        go(sid)
        i = layer(sid, name)
        at, text = speaker_at(sid, i, 1)
        check(f'{name}: speaker on picture 2 says its line', click(*at), text)
    go('983:13063')
    check('L3-20v2: tapping goal 3 says the goal', click(*hot_at('983:13063', 0, 2)), 'Bei einer Gruppe fremder Kinder mitmachen.')

    # the path to the summit: any order, every card says its line, the fifth one closes the path
    for sid in ('915:9960', '991:11322', '991:11860', '991:12430'):
        js("__luceo.restart();1"); time.sleep(0.4)
        check(f'{S[sid]["n"][:26]} arrival', go(sid), SPEECH.get(sid, SPEECH['L3-21v2']))
        cards = [h for h in S[sid]['hot'] if h.get('say')]
        for k, h in enumerate([cards[j] for j in (3, 0, 4, 1, 2)]):
            x, y, w, hh = h['b']
            want = h['say'] + (' ' + SPEECH['L3-21v2 | when path/steps placed = 5'] if k == 4 else '')
            check(f'  step {k + 1} placed', click(x + w * .3, y + hh * .7), want)
        results.append(('PASS' if js("__luceo.vars()['VariableID:1068:11486']") == 5 else 'FAIL', '  five steps counted', js("__luceo.vars()['VariableID:1068:11486']"), 5))
        x, y, w, hh = cards[0]['b']
        check('  tapping a placed card reads it again', click(x + w * .3, y + hh * .7), cards[0]['say'])

    # three courage thoughts, each with its own answers and reply
    js("__luceo.restart();1"); time.sleep(0.4)
    for k, (sid, code) in enumerate([('725:10181', 'L3-10v2'), ('1070:12010', 'L3-10v2b'), ('1070:12194', 'L3-10v2c')]):
        check(f'{code} arrival', go(sid), SPEECH[code])
        i = layer(sid, 'pick a courage thought')
        L = S[sid]['layers'][i]
        hots = L['v'][L['cur']]['hot']
        check(f'{code}: pick a thought', click(*hot_at(sid, i, k)), hots[k]['say'] + ' ' + SPEECH[code + ' | after'])
    results.append(('PASS' if js("__luceo.vars()['VariableID:1068:11500']") == '3' else 'FAIL', 'three thoughts collected', js("__luceo.vars()['VariableID:1068:11500']"), '3'))

    # the suitcase: a tool says its name, things that are no tools get Bobby's reply
    def item(name):
        L = S['915:10116']['layers'][layer('915:10116', 'pack your courage case')]
        x, y, w, h = next(t['b'] for t in L['v'][L['cur']]['hot'] if t.get('n') == name)
        return L['b'][0] + x + w / 2, L['b'][1] + y + h / 2
    for name in ('item · thought', 'item · energy', 'item · breathe', 'item · steps'):
        go('915:10116')
        got = click(*item(name))
        check(f'suitcase: {name}', got[:1], SPEECH['L3-23v2 | ' + 'item: ' + name])
    for name in ('TV (', 'chocolate (', 'magic wand (', 'blanket ('):
        go('915:10116')
        L = S['915:10116']['layers'][layer('915:10116', name)]
        reply = next(v['say'] for v in L['v'].values() if v.get('say'))
        check(f'suitcase: {name.rstrip(" (")} is no courage tool', click(L['b'][0] + L['b'][2] / 2, L['b'][1] + L['b'][3] / 2), reply)

    # Mika's story: one line per picture
    for code, sid in [('M5-03v2', '946:11213'), ('M5-03v2b', '947:10974'), ('M5-03v2c', '947:11364')]:
        check(f'{code} arrival', go(sid), SPEECH[code])
    for key, sid in [('L3-03bv2', '915:9236'), ('M5-09v2', '915:11020')]:
        go(sid)
        for k, line in SPEECH.items():
            if k.startswith(key + ' | tap '):
                x, y, w, h = map(float, k.split(' tap ')[1].split(','))
                check(f'{key}: tap {line}', click(x + w / 2, y + h / 2), line)

    # tap Bobby to hear it again, pictured or in the corner
    for sid, s_ in S.items():
        spot = (s_.get('bobby') or [None])[0] or (s_.get('again') and [*s_['again'], 36, 36])
        if not spot or not s_.get('speech') or s_['part'] == 'onboarding':
            continue
        go(sid)
        first = said()
        x, y, w, h = spot
        # the tap must land on Bobby and nothing on the screen may lie on top of him, unless he is part of something to tap
        top = js(f"(()=>{{const r=document.getElementById('stage').getBoundingClientRect(),k=r.width/798;const e=document.elementFromPoint(r.x+{x + w / 2}*k,r.y+{y + h / 2}*k);const b=e&&e.closest('.bobby,.again');return b?'bobby':(e?e.className:'')}})()")
        if top != 'bobby':
            results.append(('NOTE', f'{s_["n"][:30]} [{sid}]: Bobby is under', top, ''))
            continue
        if cur() != sid:
            continue
        got = click(x + w / 2, y + h / 2)
        want = norm(' '.join(first))
        ok = bool(got) and (norm(' '.join(got)) == want or norm(' '.join(got)) in want or want in norm(' '.join(got)))
        results.append(('PASS' if ok else 'FAIL', f'tap Bobby repeats: {s_["n"][:26]}', ' '.join(got)[:60], '' if ok else want[:120]))
    # dashes are pauses: "… deine Höhle – dein ganz eigener Platz" must be two utterances
    js("__luceo.restart();1"); time.sleep(0.5)
    parts = go('357:1519')
    results.append(('PASS' if any(p.endswith('deine Höhle') for p in parts) else 'FAIL', 'dash splits the utterance', parts[:3], ''))
    probs = js('JSON.stringify(__luceo.problems)')
    results.append(('PASS' if probs in ('[]', None) else 'FAIL', 'player problems', probs, ''))
finally:
    # kill the whole Edge process tree, or leftover headless instances block the next run
    subprocess.run(['taskkill', '/F', '/T', '/PID', str(proc.pid)], capture_output=True)
    # Edge hands off to a child browser process, so also stop every msedge.exe started with this test's profile folder
    subprocess.run(['powershell', '-NoProfile', '-Command',
                    "Get-CimInstance Win32_Process -Filter \"Name='msedge.exe'\" | Where-Object { $_.CommandLine -like '*%s*' } "
                    "| ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }" % os.path.basename(PROFILE)],
                   capture_output=True)
for r in results:
    print(*r, sep=' | ')
print(sum(r[0] == 'PASS' for r in results), 'of', len(results), 'passed')
