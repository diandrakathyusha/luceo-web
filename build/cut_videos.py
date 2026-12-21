"""Cut the Figma grid renders (build/video/raw_grid<n>.mp4, 2x4 screens at 1.5x) into one small
MP4 per screen in app/video/<screen-id>.mp4. Single-screen renders (raw_<id>.mp4) are just re-encoded.

Run from luceo-web:  python build/cut_videos.py
"""
import json
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor

import imageio_ffmpeg

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'build', 'video')
OUT = os.path.join(ROOT, 'app', 'video')
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
CW, CH = 1197, 552          # one 798x368 screen at 1.5x
ENC = ['-c:v', 'libx264', '-crf', '27', '-preset', 'slow', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', '-an']


def run(args):
    subprocess.run([FFMPEG, '-hide_banner', '-loglevel', 'error', '-y'] + args, check=True)


def main():
    os.makedirs(OUT, exist_ok=True)
    jobs = []
    grids = json.load(open(os.path.join(SRC, 'grids.json'), encoding='utf-8'))
    # a screen recorded again on its own (raw_<id>.mp4) wins over its old cell in a grid
    singles = {f[4:-4].replace('-', ':') for f in os.listdir(SRC) if f.startswith('raw_') and not f.startswith('raw_grid')}
    for g, grid in enumerate(grids):
        src = os.path.join(SRC, f'raw_grid{g}.mp4')
        for k, sid in enumerate(grid['cells']):
            if sid in singles:
                continue
            x, y = (k % 2) * CW, (k // 2) * CH
            jobs.append(['-i', src, '-vf', f'crop={CW}:{CH}:{x}:{y},scale=1196:552'] + ENC + [os.path.join(OUT, sid.replace(':', '-') + '.mp4')])
    for f in os.listdir(SRC):
        if f.startswith('raw_') and not f.startswith('raw_grid'):
            sid = f[4:-4]
            jobs.append(['-i', os.path.join(SRC, f), '-vf', 'scale=1196:552'] + ENC + [os.path.join(OUT, sid + '.mp4')])
    with ThreadPoolExecutor(max_workers=6) as ex:
        list(ex.map(run, jobs))
    total = sum(os.path.getsize(os.path.join(OUT, f)) for f in os.listdir(OUT))
    print(f'{len(jobs)} videos, {total / 1e6:.1f} MB -> {OUT}')


if __name__ == '__main__':
    main()
