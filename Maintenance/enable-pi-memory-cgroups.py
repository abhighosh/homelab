#!/usr/bin/env python3
"""Enable the Pi kernel's memory controller; never reboot automatically."""
import argparse
import os
from pathlib import Path
import shutil
import tempfile

CMDLINE = Path('/boot/firmware/cmdline.txt')


def enabled_cmdline(text):
    if '\x00' in text or len(text.splitlines()) != 1:
        raise ValueError('Expected exactly one boot command line; refusing to edit')
    words = text.split()
    if sum(word.startswith('root=') for word in words) != 1:
        raise ValueError('Expected exactly one root= parameter; refusing to edit')
    enable = disable = -1
    for index, word in enumerate(words):
        key, _, value = word.partition('=')
        if 'memory' in value.split(','):
            if key == 'cgroup_enable':
                enable = index
            elif key == 'cgroup_disable':
                disable = index
    if enable > disable:
        return text
    # The firmware's earlier cgroup_disable=memory may remain in /proc/cmdline.
    # Raspberry Pi's downstream kernel processes this later enable override.
    return text.rstrip() + ' cgroup_enable=memory\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Validate only; make no changes')
    args = parser.parse_args()
    original = CMDLINE.read_text()
    updated = enabled_cmdline(original)
    if updated == original:
        print('Memory enable override already configured; no changes made.')
        return
    if args.check:
        print('Validated: will append only cgroup_enable=memory, preserving existing boot arguments.')
        return
    if os.geteuid() != 0:
        raise SystemExit('Please run this installer with sudo.')
    if CMDLINE.is_symlink():
        raise SystemExit('Unexpected boot-file symlink; refusing to replace it.')
    backup = CMDLINE.with_name('cmdline.txt.before-memory-cgroups')
    if backup.exists() and backup.read_text() != original:
        raise SystemExit('A different rollback backup already exists; review it before proceeding.')
    if not backup.exists():
        shutil.copy2(CMDLINE, backup)
        with backup.open('rb') as handle:
            os.fsync(handle.fileno())
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', dir=CMDLINE.parent,
                                         prefix='.cmdline-memory-', delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(updated)
            handle.flush()
            os.fsync(handle.fileno())
        shutil.copymode(CMDLINE, temporary)
        os.replace(temporary, CMDLINE)
        temporary = None
        os.sync()
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    if CMDLINE.read_text() != updated:
        raise SystemExit('Boot-file verification failed; restore the printed backup before rebooting.')
    print('Updated:', CMDLINE)
    print('Rollback backup:', backup)
    print('Reboot required. Docker and running services have not been restarted.')


if __name__ == '__main__':
    main()
