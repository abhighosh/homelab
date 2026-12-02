#!/usr/bin/env python3
"""Install one user cron job, preserving all existing scheduled jobs."""
import datetime
import os
from pathlib import Path
import shlex
import subprocess

runner = Path(__file__).resolve().with_name('music-provider-recovery-runner.py')
job = '*/5 * * * * /usr/bin/python3 ' + shlex.quote(str(runner)) + ' # music-provider-dns-recovery'
current = subprocess.run(['crontab', '-l'], capture_output=True, text=True)
if current.returncode and 'no crontab' not in current.stderr:
    raise SystemExit('Cannot read current scheduled jobs; no changes made')
text = current.stdout
matches = [line for line in text.splitlines() if '# music-provider-dns-recovery' in line]
if matches and matches != [job]:
    raise SystemExit('Existing recovery schedule differs; review before replacing')
if not matches:
    backup_dir = Path.home() / '.local/state/music-provider-recovery'
    backup_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    fd = os.open(backup_dir / ('crontab-before-' + stamp), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, 'w') as output:
        output.write(text)
    subprocess.run(['crontab', '-'], input=text.rstrip('\n') + '\n' + job + '\n', text=True, check=True)
print('Five-minute music-provider recovery schedule installed; other jobs preserved.')
