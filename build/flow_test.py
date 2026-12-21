"""Click through the flows changed in the 29 Oct audit in real-time headless Edge.

Clicks land on screen coordinates (798x368 frame space) through real mouse events, so covered or
missing hotspots fail the test. Usage (from luceo-web):  python build/flow_test.py
"""
import json
import os
import subprocess
import tempfile
import time
import urllib.request

import websocket

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EDGE = r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'
PORT = 9341
url = 'file:///' + os.path.join(ROOT, 'app', 'index.html').replace('\\', '/').replace(' ', '%20')
PROFILE = tempfile.mkdtemp(prefix='edge-flow-')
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


results = []
try:
    for _ in range(50):
        try:
            ws_url = next(t['webSocketDebuggerUrl'] for t in json.load(urllib.request.urlopen(f'http://127.0.0.1:{PORT}/json')) if t['type'] == 'page')
            break
        except Exception:
            time.sleep(0.3)
    ws = websocket.create_connection(ws_url, timeout=30)
    js = lambda e: call(ws, 'Runtime.evaluate', {'expression': e, 'awaitPromise': True, 'returnByValue': True}).get('result', {}).get('value')
    js("new Promise(r=>{const t=setInterval(()=>{if(!document.getElementById('startBtn').disabled){clearInterval(t);r(1)}},100)})")
    js("window.__said=[];const _s=speechSynthesis.speak.bind(speechSynthesis);speechSynthesis.speak=u=>{__said.push(u.text);try{_s(u)}catch(e){}};"
       "__luceo.settings.motion=false;__luceo.settings.clips=false;__luceo.settings.hints=false;document.getElementById('startBtn').click();1")
    time.sleep(1)

    def go(sid):
        js(f"__luceo.go('{sid}');1")
        time.sleep(0.8)

    def click(x, y):
        r = js("(()=>{const r=document.getElementById('stage').getBoundingClientRect();return [r.x,r.y,r.width/798]})()")
        px, py = r[0] + x * r[2], r[1] + y * r[2]
        for t in ('mousePressed', 'mouseReleased'):
            call(ws, 'Input.dispatchMouseEvent', {'type': t, 'x': px, 'y': py, 'button': 'left', 'clickCount': 1})
        time.sleep(0.9)

    def cur():
        return js('__luceo.current()')

    def check(name, got, want):
        ok = got == want if not isinstance(want, tuple) else got in want
        results.append(('PASS' if ok else 'FAIL', name, got, want))

    # MW4 path 2: fine with it -> yes, show me -> ... courage moment skips the before/after measurement
    go('329:1582'); click(655, 200); check('MW4-03 "fine with it" -> MW4-03b', cur(), '353:1513')
    click(390, 200); check('MW4-03b "Ja, zeig mal" -> MW4-04', cur(), '330:1513')
    go('330:1578'); click(578, 214); check('MW4-06 on path 2 -> MW4-08 (no measurement)', cur(), '332:1552')
    # MW4 path 1
    go('329:1582'); click(400, 200); check('MW4-03 "annoys me" -> MW4-04', cur(), '330:1513')
    go('330:1578'); click(578, 214); check('MW4-06 on path 1 -> Unity MW4-A', cur(), '535:4910')
    # M2-06 break
    go('174:1590'); click(229, 254); check('M2-06 breathe -> MW4-C breathing round', cur(), '376:1669')
    js("__luceo.go('174:1590');1"); time.sleep(0.8)
    click(585, 254); check('M2-06 home -> goodbye MW4-B2', cur(), '375:1724')
    go('174:1590'); click(407, 254); check('M2-06 continue -> M2-05', cur(), '136:1513')
    # M2-08 new Weiter
    go('139:1574'); click(726, 336); check('M2-08 Weiter -> M2-09a/b', cur(), ('177:1513', '259:1525'))
    # L3 quiz chain + spoken feedback
    go('381:2915'); click(69, 336); check('L3-21 Fertig -> L3-21b (task 1)', cur(), '649:8618')
    js('__said.length=0;1'); click(239, 170); time.sleep(0.5)
    said = ' '.join(js('__said') or [])
    check('L3-21b tap "Ja" -> Bobby says the correction', 'Fast!' in said, True)
    click(728, 336); check('L3-21b Weiter -> L3-22 (task 2)', cur(), '381:2949')
    click(728, 336); check('L3-22 Weiter -> L3-22b (task 3)', cur(), '649:8829')
    js('__said.length=0;1'); click(154, 182); time.sleep(0.5)
    said = ' '.join(js('__said') or [])
    check('L3-22b tap picture A -> Bobby says "Genau!"', 'Genau' in said, True)
    click(728, 336); check('L3-22b Weiter -> L3-23v2 (task 4)', cur(), '915:10116')
    # Unity buttons still reachable after resizing
    go('535:4806'); click(110, 310); check('Unity L1-C9 "Weiter in Figma"', cur(), '135:1547')
    go('535:4806'); click(480, 310); check('Unity L1-C9 tap version', cur(), '174:1513')
    # gate maps (Simone 26.11): A gate closed until lesson 3 is done, B gate glows, C doors open, D mountain world
    A, B, C, D = '986:11248', '986:11503', '987:11366', '988:11296'
    go(A); click(175, 236); check('map: lesson 1 node -> L1-01', cur(), '137:1513')
    go(A); click(50, 330); check('map: cave mouth -> HUB-01', cur(), '357:1519')
    # ---- group 3 (Simone's feedback)
    man = open(os.path.join(ROOT, 'app', 'manifest.js'), encoding='utf-8').read()
    M = json.loads(man[man.index('{'):man.rindex('}') + 1])

    def hot_centre(sid, pred):
        for h in M['screens'][sid]['hot']:
            if any(pred(a) for r in h['r'] for a in r['a']):
                x, y, w, hh = h['b']
                return x + w / 2, y + hh / 2

    go('357:1519'); click(693, 280); check('HUB-01 cave exit before lesson 3 -> gate closed', cur(), A)
    go('357:1519'); click(170, 140); check('HUB-01 cave painting (finds) is no second way to a map', cur(), '357:1519')
    go(A); click(728, 150); check('map: the closed gate stays closed', cur(), A)
    go(A); click(600, 220)
    layer = next(l for l in M['screens'][A]['layers'])
    opened = next(v for v in layer['v'].values() if v['n'] == 'state=open')
    sx, sy, sw, sh = next(h['b'] for h in opened['hot'] if any(a.get('nav') == 'NAVIGATE' for r in h['r'] for a in r['a']))
    click(layer['b'][0] + sx + sw / 2, layer['b'][1] + sy + sh / 2); check('map: lesson 3 ring -> confirm -> Start -> L3-01', cur(), '381:2105')
    go('381:3126'); click(661, 316); check('lesson 3 harvest -> gate ready', cur(), B)
    go('357:1519'); click(693, 280); check('HUB-01 cave exit after lesson 3 -> gate ready', cur(), B)
    go(B); click(728, 130); check('gate ready: tap the gate -> doors open (0.6 s)', cur() in (C, D), True)
    time.sleep(2.5); check('doors open -> mountain world (by itself)', cur(), D)
    # with motion on, the doors-open video is the smart-animate transition; the 0.6 s wait starts after it
    js("__luceo.settings.motion=true;1"); go(B)
    r = js("(()=>{const r=document.getElementById('stage').getBoundingClientRect();return [r.x,r.y,r.width/798]})()")
    for t in ('mousePressed', 'mouseReleased'):
        call(ws, 'Input.dispatchMouseEvent', {'type': t, 'x': r[0] + 728 * r[2], 'y': r[1] + 130 * r[2], 'button': 'left', 'clickCount': 1})
    time.sleep(0.3)
    check('gate tap (motion on): doors-open video plays', js("!!(__luceo.current()==='%s' && document.querySelector('#stage video.screenvideo'))" % C), True)
    time.sleep(0.6); check('gate video: still on the doors while it plays', cur(), C)
    time.sleep(2.0); check('gate video ended -> mountain world', cur(), D)
    js("__luceo.settings.motion=false;1")
    for sid in (A, B, D, '357:1519'):
        go(sid); check(f'top bar shows the harvest points on {sid}', js("[...document.querySelectorAll('#stage .vartext')].map(e=>e.textContent).filter(t=>/^\\d+$/.test(t)).length>0 && ![...document.querySelectorAll('#stage .vartext')].some(e=>/150/.test(e.textContent))"), True)
    go(D); click(245, 200); check('mountain "Sich zeigen" -> HUB-04', cur(), '360:1713')
    click(24 + 84, 300 + 18); check('HUB-04 back -> mountain world', cur(), D)
    click(535, 200); check('mountain "Kniffliges" -> MW4-01', cur(), '329:1516')
    go(D); click(690, 190); check('mountain "Sorgen" -> M5-01', cur(), '230:1513')
    go(D); click(37, 333); check('mountain world back -> gate ready map', cur(), B)
    # L3-20v2 goal choice picks the matching L3-21v2 step pictures (4 separate if-checks in Figma)
    GOAL = 'VariableID:996:11337'
    for k, dest in [(1, '915:9960'), (2, '991:11322'), (3, '991:11860'), (4, '991:12430')]:
        go('983:13063'); js(f"__luceo.vars()['{GOAL}']={k};1")
        click(*hot_centre('983:13063', lambda a: a.get('type') == 'CONDITIONAL'))
        check(f'L3-20v2 goal {k} -> its L3-21v2 path', cur(), dest)
    # M5: the worry and calm thought chosen on M5-04 / M5-05 show up later; M5-01 resets them
    WORRY, CALM = 'VariableID:998:11337', 'VariableID:998:11338'
    bound = lambda sid: js("(()=>{const l=[...document.querySelectorAll('#stage .screen:last-child img')].filter(i=>i.offsetParent&&i.getBoundingClientRect().width>0).map(i=>i.getAttribute('src'));return l})()")
    js(f"__luceo.vars()['{WORRY}']='3';__luceo.vars()['{CALM}']='2';1")
    def bound_img(sid, vid):
        L = next(l for l in M['screens'][sid]['layers'] if l.get('bind'))
        v = next(v for v in L['v'].values() if v.get('pv') == js(f"__luceo.vars()['{vid}']"))
        return 'img/' + v['img'] + '.webp'
    go('915:10842'); check('M5-05v2 shows the worry chosen on M5-04', bound_img('915:10842', WORRY) in bound('915:10842'), True)
    go('915:11020'); check('M5-09v2 shows the calm thought chosen on M5-05', bound_img('915:11020', CALM) in bound('915:11020'), True)
    go('230:1513'); click(*hot_centre('230:1513', lambda a: a.get('type') == 'SET_VARIABLE'))
    check('M5-01 Weiter resets the worry', js(f"__luceo.vars()['{WORRY}']"), 'none')
    check('M5-01 Weiter resets the calm thought', js(f"__luceo.vars()['{CALM}']"), 'none')
    go('381:2137'); click(728, 342); check('L3-02 -> L3-02b Gas und Bremse', cur(), '723:8490')
    click(728, 336); check('L3-02b -> L3-03 agency line', cur(), '381:2180')
    click(753, 75); check('L3-03 i-button -> explainer', cur(), '723:8833')
    click(*hot_centre('723:8833', lambda a: a.get('type') == 'BACK')); check('explainer × -> back to L3-03', cur(), '381:2180')
    click(728, 336); check('L3-03 -> L3-03bv2 feelings cycle', cur(), '915:9236')
    click(728, 336); check('L3-03bv2 -> L3-03cv2 exhaling', cur(), '915:9321')
    click(728, 336); check('L3-03c -> Unity L3-A', cur(), '535:4820')
    go('381:2338'); click(728, 336); check('L3-08 -> L3-08b chapter 2 intro', cur(), '725:8507')
    click(728, 336); check('L3-08b -> L3-09.1 v2 (fixed chain, no "Mir ist alles egal")', cur(), '725:8736')
    go('381:2462'); click(248, 305); check('L3-11 -> L3-13 (Teil B skipped)', cur(), '381:2538')
    go('725:8736')
    for nxt in ('725:9089', '725:9459', '725:9826', '725:10181'):
        click(728, 336); check(f'L3-09 v2 step -> {nxt}', cur(), nxt)
    for nxt in ('1070:12010', '1070:12194', '381:2462'):  # one screen per fear thought, then the mirror
        click(728, 336); check(f'L3-10 v2 step -> {nxt}', cur(), nxt)
    go('726:8566'); click(680, 86)
    layer = M['screens']['726:8566']['layers'][0]
    opened = next(v for v in layer['v'].values() if v['n'] == 'state=open')
    sx, sy, sw, sh = next(h['b'] for h in opened['hot'] if any(a.get('nav') == 'NAVIGATE' for r in h['r'] for a in r['a']))
    click(layer['b'][0] + sx + sw / 2, layer['b'][1] + sy + sh / 2); check('HUB-02 v2 ring -> confirm -> Start -> L3-01', cur(), '381:2105')
    probs = js('JSON.stringify(__luceo.problems)')
    results.append(('PASS' if probs in ('[]', None) else 'FAIL', 'player problems', probs, '[]'))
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
