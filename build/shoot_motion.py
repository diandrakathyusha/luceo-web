"""Screenshot screens mid-entrance and after it, in real-time headless Edge (visual check of the motion).

Usage (from luceo-web):  python build/shoot_motion.py 381:2949 231:1513
Writes build/video/shot_<id>_<ms>.png
"""
import base64
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request

import websocket

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EDGE = r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'
PORT = 9338
url = 'file:///' + os.path.join(ROOT, 'app', 'index.html').replace('\\', '/').replace(' ', '%20')
proc = subprocess.Popen([EDGE, '--headless=new', '--disable-gpu', f'--remote-debugging-port={PORT}',
                         '--autoplay-policy=no-user-gesture-required', '--no-first-run',
                         f'--user-data-dir={tempfile.mkdtemp(prefix="edge-shot-")}', '--window-size=1366,768', url],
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


try:
    for _ in range(50):
        try:
            ws_url = next(t['webSocketDebuggerUrl'] for t in json.load(urllib.request.urlopen(f'http://127.0.0.1:{PORT}/json')) if t['type'] == 'page')
            break
        except Exception:
            time.sleep(0.3)
    ws = websocket.create_connection(ws_url, timeout=30)
    js = lambda e: call(ws, 'Runtime.evaluate', {'expression': e, 'awaitPromise': True, 'returnByValue': True})
    js("new Promise(r=>{const t=setInterval(()=>{if(!document.getElementById('startBtn').disabled){clearInterval(t);r(1)}},100)})")
    js("__luceo.settings.voiceOn=false; document.getElementById('startBtn').click(); 1")
    time.sleep(1)
    for sid in sys.argv[1:]:
        js(f"__luceo.go('{sid}'); 1")
        t0 = time.time()
        for ms in (700, 1400, 5000):
            time.sleep(max(0, ms / 1000 - (time.time() - t0)))
            data = call(ws, 'Page.captureScreenshot', {'format': 'png'})['data']
            open(os.path.join(ROOT, 'build', 'video', f"shot_{sid.replace(':', '-')}_{ms}.png"), 'wb').write(base64.b64decode(data))
    print('ok')
finally:
    # kill the whole Edge process tree, or leftover headless instances block the next run
    subprocess.run(['taskkill', '/F', '/T', '/PID', str(proc.pid)], capture_output=True)
