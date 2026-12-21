"""Bobby's recorded voice (ElevenLabs) for the web build.

  python build/make_voice.py count                    how many lines / characters (no network, no key)
  python build/make_voice.py voices                   German voices in your ElevenLabs account + voice library
  python build/make_voice.py samples ID [ID ...]      a few test lines per voice -> build/voice_samples/index.html
  python build/make_voice.py all ID                   record every line -> app/voice/*.mp3 + app/voice.js

The key comes from the Windows user variable ELEVENLABS_API_KEY. It is never printed, written to a file or put in app/.
Clips are cached by voice + model + settings + text, so running "all" again only pays for lines that changed.
"""
import argparse
import hashlib
import html
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, 'app')
OUT = os.path.join(APP, 'voice')
SAMPLES = os.path.join(ROOT, 'build', 'voice_samples')
API = 'https://api.elevenlabs.io'
MODEL = 'eleven_v4'
SETTINGS = {'stability': 0.5, 'similarity_boost': 0.75}


def api_key():
    key = os.environ.get('ELEVENLABS_API_KEY')
    if not key:
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Environment') as k:
                key = winreg.QueryValueEx(k, 'ELEVENLABS_API_KEY')[0]
        except OSError:
            pass
    if not key:
        sys.exit('No ELEVENLABS_API_KEY found (Windows user variable).')
    return key.strip()


def call(path, body=None, query=None):
    url = API + path + ('?' + urllib.parse.urlencode(query) if query else '')
    data = json.dumps(body).encode() if body is not None else None
    for attempt in range(5):
        req = urllib.request.Request(url, data=data, headers={'xi-api-key': api_key(), 'Content-Type': 'application/json'})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            msg = e.read().decode('utf-8', 'replace')[:400]
            if e.code in (429, 500, 502, 503) and attempt < 4:
                time.sleep(2 ** attempt * 2)
                continue
            sys.exit(f'ElevenLabs said {e.code} for {path}: {msg}')


def norm(t):
    """Must match cleanLine() in app/player.js."""
    return re.sub(r'\s+', ' ', re.sub('[„“”"‚‘]', '', t)).strip()


def lines():
    """Every text the player can speak, from the built manifest."""
    s = open(os.path.join(APP, 'manifest.js'), encoding='utf-8').read()
    m = json.loads(s[s.index('{'):s.rindex('}') + 1])
    out = {norm('Hallo! Ich bin Bobby.'): 1}

    def add(t):
        if isinstance(t, str):
            n = norm(t)
            if n and not n.startswith('🔊'):
                out[n] = 1
        elif isinstance(t, dict):
            for k, v in t.items():
                if k != 'vid':
                    add(v)

    def layer(d):
        add(d.get('say'))
        for v in d['v'].values():
            add(v.get('say'))
            for r in v.get('rep', []):
                add(r['text'])
            for c in v.get('layers', []):
                layer(c)

    for x in m['screens'].values():
        for k in ('speech', 'after', 'afterAll'):
            add(x.get(k))
        for r in x.get('rep', []):
            add(r['text'])
        for d in x['layers']:
            layer(d)
    return list(out)


def clip_name(text, voice):
    h = hashlib.sha1(json.dumps([voice, MODEL, SETTINGS, text], ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    return h[:16] + '.mp3'


def duration(path):
    import imageio_ffmpeg
    r = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), '-hide_banner', '-i', path, '-f', 'null', '-'],
                       capture_output=True, text=True, errors='replace').stderr
    t = re.findall(r'time=(\d+):(\d+):([\d.]+)', r)
    if not t:
        sys.exit('not a playable clip: ' + path)
    return round(int(t[-1][0]) * 3600 + int(t[-1][1]) * 60 + float(t[-1][2]), 2)


def record(text, voice, path):
    if os.path.exists(path):
        return False
    audio = call('/v1/text-to-speech/' + urllib.parse.quote(voice), {
        'text': text, 'model_id': MODEL, 'language_code': 'de', 'voice_settings': SETTINGS,
    }, {'output_format': 'mp3_44100_64'})
    with open(path + '.part', 'wb') as f:
        f.write(audio)
    os.replace(path + '.part', path)
    return True


def cmd_voices():
    mine = json.loads(call('/v2/voices', query={'page_size': 100}))['voices']
    print('In your account:')
    for v in mine:
        lb = v.get('labels') or {}
        print(f"  {v['voice_id']}  {v['name'][:40]:40}  {lb.get('language', '')} {lb.get('gender', '')} {lb.get('age', '')} {lb.get('descriptive', '')} {lb.get('use_case', '')}")
    seen = set()
    for use in ('characters_animation', 'narrative_story', 'conversational'):
        lib = json.loads(call('/v1/shared-voices', query={'language': 'de', 'use_cases': use, 'page_size': 15, 'sort': 'usage_character_count_1y'}))['voices']
        print(f'Voice library, German, {use}:')
        for v in lib:
            if v['voice_id'] in seen:
                continue
            seen.add(v['voice_id'])
            print(f"  {v['voice_id']}  {v['name'][:40]:40}  {v.get('gender', '')} {v.get('age', '')} {v.get('descriptive', '')}")


def cmd_samples(voices):
    sp = json.load(open(os.path.join(ROOT, 'build', 'speech_de.json'), encoding='utf-8'))
    first = lambda x: x if isinstance(x, str) else first(next(iter(x.values())))
    # a greeting, a worried line and an instruction: how Bobby sounds in different moods
    texts = [norm(first(sp[k])) for k in ('HUB-MW', 'L3-09.1', 'L3-02b') if k in sp]
    print(f'{len(voices)} voices x {sum(map(len, texts))} characters')
    os.makedirs(SAMPLES, exist_ok=True)
    rows = []
    for v in voices:
        name = json.loads(call('/v1/voices/' + urllib.parse.quote(v))).get('name', v)
        cells = ''
        for t in texts:
            f = clip_name(t, v)
            record(t, v, os.path.join(SAMPLES, f))
            cells += f'<p>{html.escape(t)}<br><audio controls src="{f}"></audio></p>'
        rows.append(f'<section><h2>{html.escape(name)}</h2><code>{html.escape(v)}</code>{cells}</section>')
    with open(os.path.join(SAMPLES, 'index.html'), 'w', encoding='utf-8') as f:
        f.write('<!doctype html><meta charset="utf-8"><title>Bobby · Stimmproben</title><style>body{font:16px/1.5 system-ui;max-width:760px;margin:40px auto;padding:0 20px}'
                'section{border-top:1px solid #ccc;padding:12px 0}audio{width:100%}</style><h1>Bobby · Stimmproben</h1>' + ''.join(rows))
    print('listen:', os.path.join(SAMPLES, 'index.html'))


def cmd_all(voice):
    os.makedirs(OUT, exist_ok=True)
    clips, new = {}, 0
    todo = lines()
    for i, t in enumerate(todo, 1):
        f = clip_name(t, voice)
        new += record(t, voice, os.path.join(OUT, f))
        clips[t] = [f, duration(os.path.join(OUT, f))]
        if i % 20 == 0:
            print(f'{i}/{len(todo)}', flush=True)
    write_index(clips)
    print(f'{len(clips)} lines, {new} newly recorded, {sum(c[1] for c in clips.values()) / 60:.1f} min')
    old = set(os.listdir(OUT)) - {c[0] for c in clips.values()}
    if old:
        print(f'{len(old)} clips in app/voice are no longer used (older wording or voice)')


def write_index(clips):
    with open(os.path.join(APP, 'voice.js'), 'w', encoding='utf-8') as f:
        f.write('// made by build/make_voice.py: spoken line -> [clip in voice/, seconds]\nwindow.LUCEO_VOICE = ' + json.dumps(clips, ensure_ascii=False) + ';\n')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('cmd', choices=['count', 'voices', 'samples', 'all'])
    p.add_argument('voice', nargs='*')
    a = p.parse_args()
    if a.cmd == 'count':
        L = lines()
        print(f'{len(L)} lines, {sum(map(len, L))} characters')
    elif a.cmd == 'voices':
        cmd_voices()
    elif not a.voice:
        sys.exit('give a voice id (see: make_voice.py voices)')
    elif a.cmd == 'samples':
        cmd_samples(a.voice)
    else:
        cmd_all(a.voice[0])
