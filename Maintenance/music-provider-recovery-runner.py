#!/usr/bin/env python3
"""Cron entry point; logs bounded, credential-free recovery results."""
import fcntl
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import subprocess


def main():
    state = Path.home() / '.local/state/music-provider-recovery'
    state.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (state / 'lock').open('w') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        handler = RotatingFileHandler(state / 'recovery.log', maxBytes=100000, backupCount=2)
        handler.setFormatter(logging.Formatter('%(asctime)s %(message)s'))
        logger = logging.getLogger('music-recovery')
        logger.setLevel(logging.INFO)
        logger.addHandler(handler)
        try:
            result = subprocess.run(
                ['/usr/bin/docker', 'exec', 'homeassistant', 'python',
                 '/config/packages/music_provider_recovery.py'],
                capture_output=True, text=True, timeout=225)
            if result.returncode:
                # Docker stderr may contain configuration paths; avoid printing it.
                logger.warning('Check unavailable (exit %s)', result.returncode)
            else:
                logger.info('%s', result.stdout.strip()[:3000])
        except (OSError, subprocess.TimeoutExpired) as error:
            logger.warning('Check unavailable (%s)', type(error).__name__)


if __name__ == '__main__':
    main()
