#!/usr/bin/env python3
"""Route the gaming user's Steam desktop actions through the Extest wrapper."""
import argparse
import datetime
import os
from pathlib import Path
import re
import shutil


def update_launcher(text):
    lines = []
    changed_exec = False
    for line in text.splitlines():
        if line.startswith('Exec=') and re.match(
                r'^Exec=(?:/usr/games/steam|/usr/bin/steam|steam|/usr/local/bin/steam-extest)(?:\s|$)', line):
            args = line.split('=', 1)[1].split(maxsplit=1)
            arguments = args[1] if len(args) == 2 else ''
            if '-pipewire' not in arguments.split():
                arguments = '-pipewire ' + arguments
            line = 'Exec=/usr/local/bin/steam-extest ' + arguments.strip()
            changed_exec = True
        elif line.startswith('TryExec='):
            line = 'TryExec=/usr/local/bin/steam-extest'
        elif line.startswith(('PrefersNonDefaultGPU=', 'X-KDE-RunOnDiscreteGpu=')):
            # GNOME's non-default GPU is the Arc on this dual-discrete-GPU PC.
            # Use the session's default RTX 3080 rather than forcing the Arc.
            line = line.split('=', 1)[0] + '=false'
        lines.append(line)
    if not changed_exec:
        raise ValueError('No recognized Steam Exec entry; refusing to replace launcher')
    return '\n'.join(lines) + '\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    home = Path.home()
    if home != Path('/home/gaming') or os.getuid() == 0:
        raise SystemExit('Run as the gaming user, not root.')
    wrapper = Path('/usr/local/bin/steam-extest')
    if not wrapper.is_file() or not Path('/usr/local/lib/extest/libextest.so').is_file():
        raise SystemExit('Install Extest first.')
    target = home / '.local/share/applications/steam.desktop'
    if target.is_symlink() and target.resolve() not in {
            home / '.local/share/Steam/deb-installer/steam.desktop',
            Path('/usr/share/applications/steam.desktop')}:
        raise SystemExit('Unexpected Steam launcher symlink; review before replacing.')
    source = target if target.exists() else Path('/usr/share/applications/steam.desktop')
    original = source.read_text()
    updated = update_launcher(original)
    if args.check:
        print('Launcher needs update:', updated != original)
        return
    if original == updated and target.exists():
        print('Steam desktop launcher already uses Extest.')
        return
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    archive = home / '.local/share/emudeck-backups' / ('steam-extest-launcher-' + stamp)
    archive.mkdir(parents=True, mode=0o700)
    shutil.copy2(source, archive / 'steam.desktop')
    if target.is_symlink():
        # Preserve the original link as well as a copy of its current contents.
        (archive / 'original-launcher-link').symlink_to(target.readlink())
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_suffix('.desktop.extest-new')
    if temp.exists() or temp.is_symlink():
        raise SystemExit('Temporary launcher already exists; review before replacing.')
    with temp.open('x') as f:
        os.chmod(temp, 0o600)
        f.write(updated)
    os.replace(temp, target)
    print('Steam menu, URL handler and desktop actions now use Extest and PipeWire.')
    print('Previous launcher saved:', archive)


if __name__ == '__main__':
    main()
