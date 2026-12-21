"""Run app/index.html?<test> in real time in headless Microsoft Edge and print the result.

The page writes its result into <body data-<test>>; this script polls for it through the
DevTools protocol. Usage (from luceo-web):  python build/run_browser_test.py motiontest
                                            python build/run_browser_test.py selftest
"""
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
PORT = 9337
test = sys.argv[1] if len(sys.argv) > 1 else 'motiontest'
url = 'file:///' + os.path.join(ROOT, 'app', 'index.html').replace('\\', '/').replace(' ', '%20') + '?' + test

PROFILE = profile = tempfile.mkdtemp(prefix='edge-luceo-')
proc = subprocess.Popen([EDGE, '--headless=new', '--disable-gpu', f'--remote-debugging-port={PORT}',
                         '--autoplay-policy=no-user-gesture-required', '--no-first-run',
                         f'--user-data-dir={profile}', '--window-size=1366,768', url],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    ws_url = None
    for _ in range(50):
        try:
            tabs = json.load(urllib.request.urlopen(f'http://127.0.0.1:{PORT}/json'))
            ws_url = next(t['webSocketDebuggerUrl'] for t in tabs if t.get('type') == 'page')
            break
        except Exception:
            time.sleep(0.3)
    ws = websocket.create_connection(ws_url, timeout=30)
    expr = f"document.body && document.body.dataset['{test}'] || ''"
    deadline = time.time() + 240
    msg_id = 0
    while time.time() < deadline:
        msg_id += 1
        ws.send(json.dumps({'id': msg_id, 'method': 'Runtime.evaluate', 'params': {'expression': expr, 'returnByValue': True}}))
        while True:
            r = json.loads(ws.recv())
            if r.get('id') == msg_id:
                break
        value = r.get('result', {}).get('result', {}).get('value')
        if value:
            print(value)
            break
        time.sleep(2)
    else:
        print('TIMEOUT – no result from the page')
finally:
    # kill the whole Edge process tree, or leftover headless instances block the next run
    subprocess.run(['taskkill', '/F', '/T', '/PID', str(proc.pid)], capture_output=True)
    # Edge hands off to a child browser process, so also stop every msedge.exe started with this test's profile folder
    subprocess.run(['powershell', '-NoProfile', '-Command',
                    "Get-CimInstance Win32_Process -Filter \"Name='msedge.exe'\" | Where-Object { $_.CommandLine -like '*%s*' } "
                    "| ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }" % os.path.basename(PROFILE)],
                   capture_output=True)
