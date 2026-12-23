#!/usr/bin/python3
"""Private, update-aware Steam Link WebRTC executable-stack compatibility fix.

Never edits Flatpak/OSTree files or relaxes the loader's security settings.
Only clears PF_X on PT_GNU_STACK in a private copy of the current x86-64 library.
"""
import configparser
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys

APP = 'com.valvesoftware.SteamLink'
BASE = Path.home()/'.var/app'/APP/'data/homelab-compat'
LIB = BASE/'libsteamwebrtc.so'
STATE = BASE/'state.json'
PREFIX = '/var/data/homelab-compat'


def run(*args):
    return subprocess.check_output(args, text=True, timeout=25).strip()


def clear_execstack(data):
    if len(data) < 64 or data[:7] != b'\x7fELF\x02\x01\x01':
        raise ValueError('Expected little-endian ELF64 library')
    kind, arch = struct.unpack_from('<HH', data, 16)
    if kind != 3 or arch != 62:
        raise ValueError('Expected x86-64 shared library')
    offset = struct.unpack_from('<Q', data, 32)[0]
    size, count = struct.unpack_from('<HH', data, 54)
    if size != 56 or count < 1 or offset < 64 or offset+size*count > len(data):
        raise ValueError('Invalid ELF program headers')
    stacks = [offset+i*size for i in range(count)
              if struct.unpack_from('<I', data, offset+i*size)[0] == 0x6474e551]
    if len(stacks) != 1:
        raise ValueError('Expected exactly one GNU_STACK header')
    pos = stacks[0]+4
    flags = struct.unpack_from('<I', data, pos)[0]
    if flags == 6:
        return data, False
    if flags != 7:
        raise ValueError('Unexpected GNU_STACK permissions')
    patched = bytearray(data)
    struct.pack_into('<I', patched, pos, flags & ~1)
    return bytes(patched), True


def setting(text):
    config = configparser.ConfigParser(interpolation=None)
    config.read_string(text)
    return config.get('Environment', 'LD_LIBRARY_PATH', fallback=None)


def atomic_write(path, data):
    tmp = path.with_name(path.name+'.tmp')
    with tmp.open('wb') as f:
        os.chmod(tmp, 0o600)
        f.write(data)
    tmp.replace(path)


def ensure(restore=False):
    base_libs = setting(run('flatpak', 'info', '--show-metadata', APP)) or '/app/lib'
    target = PREFIX+':'+base_libs
    current = setting(run('flatpak', 'override', '--user', '--show', APP))
    if current not in (None, base_libs, target):
        raise ValueError('Custom library path already configured; refusing to replace it')
    BASE.mkdir(parents=True, exist_ok=True, mode=0o700)
    if restore:
        if current == target:
            run('flatpak', 'override', '--user', '--env=LD_LIBRARY_PATH='+base_libs, APP)
        LIB.unlink(missing_ok=True)
        STATE.unlink(missing_ok=True)
        return 'Restored packaged Steam Link library path'
    location = Path(run('flatpak', 'info', '--show-location', APP))
    source = location/'files/lib/libsteamwebrtc.so'
    if not source.exists():
        if current == target:
            run('flatpak', 'override', '--user', '--env=LD_LIBRARY_PATH='+base_libs, APP)
        LIB.unlink(missing_ok=True)
        STATE.unlink(missing_ok=True)
        return 'Upstream WebRTC library removed; private override retired'
    s = source.stat()
    identity = [str(location), s.st_ino, s.st_mtime_ns, s.st_size]
    previous = json.loads(STATE.read_text()) if STATE.exists() else {}
    if previous.get('source') == identity and LIB.exists() and current == target:
        return 'Verified: private Steam Link compatibility library current'
    original = source.read_bytes()
    try:
        patched, required = clear_execstack(original)
    except ValueError:
        # Never shadow a new, unsupported app build with an older private library.
        if current == target:
            run('flatpak', 'override', '--user', '--env=LD_LIBRARY_PATH='+base_libs, APP)
        LIB.unlink(missing_ok=True)
        raise
    if not required:
        if current == target:
            run('flatpak', 'override', '--user', '--env=LD_LIBRARY_PATH='+base_libs, APP)
        LIB.unlink(missing_ok=True)
        STATE.unlink(missing_ok=True)
        return 'Upstream library already fixed; private override not needed'
    atomic_write(LIB, patched)
    if current != target:
        run('flatpak', 'override', '--user', '--env=LD_LIBRARY_PATH='+target, APP)
    atomic_write(STATE, json.dumps({'source': identity,
        'original_sha256': hashlib.sha256(original).hexdigest(),
        'private_sha256': hashlib.sha256(patched).hexdigest()}).encode())
    return 'Prepared private Steam Link library; packaged library unchanged'


if __name__ == '__main__':
    try:
        result = ensure('--restore' in sys.argv)
        if '--quiet' not in sys.argv or result.startswith(('Prepared', 'Restored')):
            print(result)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print('Steam Link compatibility check failed: '+str(error), file=sys.stderr)
        sys.exit(1)
