"""Temporary replay fixture; run inside the NAS Frigate container, not HA.

Reads an existing recording through the loopback API. Does not inject events,
alter recording configuration or connect to cameras. Output stays in /tmp.
"""
import json
from pathlib import Path
import subprocess
import urllib.request

root = Path('/tmp/echo-snapshot-replay')
root.mkdir(mode=0o700, exist_ok=True)
base = 'http://127.0.0.1:5000'
events = json.load(urllib.request.urlopen(base + '/api/events?camera=snug&label=person&has_clip=1&limit=20'))
event = next(e for e in events if e.get('end_time')
             and e['end_time'] - e['start_time'] >= 12)
start = int(event['start_time']) - 2
url = f'{base}/api/snug/start/{start}/end/{start + 18}/clip.mp4'
urllib.request.urlretrieve(url, root / 'replay.mp4')
ffmpeg = '/usr/lib/ffmpeg/7.0/bin/ffmpeg'
for index in range(1, 6):
    subprocess.run([ffmpeg, '-hide_banner', '-loglevel', 'error', '-y',
                    '-ss', str(index * 2), '-i', str(root / 'replay.mp4'),
                    '-vf', 'crop=iw*0.75:ih:0:0,scale=640:-2', '-frames:v', '1',
                    '-threads', '1', str(root / f'{index}.jpg')], check=True)
print(json.dumps({'recorded_event': event['id'], 'seconds': 18, 'snapshots': 5}))
