#!/usr/bin/env python3
"""Switch only the isolated application's Steam shortcut to a Windows build.

Run as gaming, Steam closed. Private executable basename is supplied on stdin.
The native launcher and AppImage remain untouched. No game is launched here.
"""
import datetime
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import shlex
import shutil
import sys
import tarfile
import traceback


def add_compatibility(text, appid, tool):
    """Insert one mapping without reserializing or touching other settings."""
    markers = list(re.finditer(r'"CompatToolMapping"\s*\{', text))
    if len(markers) != 1 or not appid.isdigit() or not re.fullmatch(r'proton_\d+', tool):
        raise ValueError('Unexpected compatibility configuration')
    start = markers[0].end()
    depth = 1
    end = None
    for token in re.finditer(r'//[^\n]*|"(?:\\.|[^"\\])*"|[{}]', text[start:]):
        value = token.group()
        if value == '{':
            depth += 1
        elif value == '}':
            depth -= 1
            if not depth:
                end = start + token.start()
                break
    if end is None or re.search(r'"' + appid + r'"\s*\{', text[start:end]):
        raise ValueError('Existing mapping needs review')
    insert = ('\n\t\t\t\t\t"' + appid + '"\n\t\t\t\t\t{\n'
              '\t\t\t\t\t\t"name"\t\t"' + tool + '"\n'
              '\t\t\t\t\t\t"config"\t\t""\n'
              '\t\t\t\t\t\t"priority"\t\t"250"\n\t\t\t\t\t}')
    return text[:start] + insert + text[start:]


def windows_path(path):
    if not str(path).startswith('/'):
        raise ValueError('Expected absolute Linux path')
    return 'Z:' + str(path)


def launch_options(original, prefix):
    tokens = shlex.split(original)
    if tokens.count('%command%') == 1:
        args = tokens[tokens.index('%command%') + 1:]
    elif '%command%' not in tokens and tokens and tokens[0].startswith('-'):
        args = tokens
    else:
        raise ValueError('Unexpected launch arguments')
    if args.count('-g') != 1:
        raise ValueError('Expected one game path argument')
    index = args.index('-g') + 1
    args[index] = windows_path(args[index])
    env = ['env', '-u', 'DRI_PRIME', '-u', 'VK_LOADER_DRIVERS_SELECT',
           '-u', 'QT_QPA_PLATFORM', 'PROTON_ENABLE_WAYLAND=0',
           'STEAM_COMPAT_DATA_PATH=' + str(prefix), '%command%']
    # Steam expands this marker into multiple command arguments; never quote it
    # as one literal executable name.
    return ' '.join(x if x == '%command%' else shlex.quote(x) for x in env + args)


def main(job):
    home = Path.home()
    if home != Path('/home/gaming') or os.getuid() == 0:
        raise RuntimeError('Run as gaming')
    for p in Path('/proc').iterdir():
        try:
            if (p / 'comm').read_text().strip() == 'steam':
                raise RuntimeError('Steam must be closed')
        except OSError:
            pass
    source = Path(__file__).with_name('setup-additional-emulator.py')
    spec = importlib.util.spec_from_file_location('native_setup', source)
    native = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(native)
    base = home / 'Emulation/storage/additional-emulator'
    app = home / 'Applications/additional-emulator-windows'
    data = base / 'proton-data'
    prefix = base / 'proton-prefix'
    if any(p.exists() for p in [app, data, prefix]):
        raise RuntimeError('Existing Proton trial requires review')
    name = job['windows_exe_name']
    if PurePosixPath(name).name != name or '\\' in name or not name.lower().endswith('.exe'):
        raise ValueError('Expected executable basename')
    steam = home / '.local/share/Steam'
    shortcuts_candidates = list((steam / 'userdata').glob('*/config/shortcuts.vdf'))
    if len(shortcuts_candidates) != 1:
        raise RuntimeError('Steam user selection requires review')
    shortcuts = shortcuts_candidates[0]
    raw = shortcuts.read_bytes()
    tree = native.decode_vdf(raw)
    if native.encode_vdf(tree) != raw:
        raise RuntimeError('Shortcut roundtrip failed')
    wrapper = str(home / '.local/bin/additional-emulator')
    entries = [e for typ, e in tree['shortcuts'][1].values() if typ == 0
               and shlex.split(e.get('exe', e.get('Exe', (1, '')))[1]) == [wrapper]]
    if len(entries) != 1:
        raise RuntimeError('Shortcut target not unique')
    entry = entries[0]
    appid = str(entry['appid'][1])
    steam_config = steam / 'config/config.vdf'
    steam_text = steam_config.read_text()
    updated_steam = add_compatibility(steam_text, appid, 'proton_11')
    updated_options = launch_options(entry['LaunchOptions'][1], prefix)
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    backup = home / '.local/share/emudeck-backups' / ('additional-emulator-proton-' + stamp)
    backup.mkdir(mode=0o700, parents=True)
    shutil.copy2(shortcuts, backup / 'shortcuts.vdf')
    shutil.copy2(steam_config, backup / 'steam-config.vdf')
    shutil.copy2(home / '.local/bin/additional-emulator', backup / 'native-launcher.sh')
    shutil.copytree(base / 'nand/user/save', backup / 'saves',
                    ignore=shutil.ignore_patterns('.stfolder', '.stversions'))
    profile = base / 'nand/system/save/8000000000000010/su/avators/profiles.dat'
    shutil.copy2(profile, backup / 'profiles.dat')
    app.mkdir(mode=0o700)
    with tarfile.open('/tmp/additional-emulator-proton-build.tar') as archive:
        members = archive.getmembers()
        if any('user' in PurePosixPath(m.name).parts for m in members):
            raise RuntimeError('Archive unexpectedly contains user data')
        archive.extractall(app, filter='data')
    executable = app / name
    if not executable.is_file():
        raise RuntimeError('Windows executable absent')
    data.mkdir(mode=0o700)
    # Proton creates pfx inside this directory, but its initial lock requires
    # the custom STEAM_COMPAT_DATA_PATH directory itself to exist already.
    prefix.mkdir(mode=0o700)
    (data / 'config').mkdir()
    (data / 'nand').symlink_to(base / 'nand', target_is_directory=True)
    for part in ['sdmc', 'load', 'dump']:
        (data / part).symlink_to(base / part, target_is_directory=True)
    keys = list((base / 'data').glob('*/keys'))
    if len(keys) != 1:
        raise RuntimeError('Key directory selection requires review')
    (data / 'keys').symlink_to(keys[0], target_is_directory=True)
    (app / 'user').symlink_to(data, target_is_directory=True)
    text = Path('/tmp/additional-emulator-windows.ini').read_text(encoding='utf-8-sig')
    text = native.patch_ini(text, {
        'Data%20Storage': {k + '_directory': windows_path(base / v) for k, v in
                          [('nand', 'nand'), ('save', 'nand'), ('sdmc', 'sdmc'),
                           ('load', 'load'), ('dump', 'dump')]},
        'System': {'current_user': 1},
    })
    # Library entries are local configuration, not part of the synced save data.
    text = text.replace('D:/Emulation/roms', windows_path(home / 'Emulation/roms'))
    config = data / 'config/qt-config.ini'
    config.write_text(text)
    config.chmod(0o600)
    exekey = 'exe' if 'exe' in entry else 'Exe'
    entry[exekey] = (1, '"' + str(executable) + '"')
    entry['StartDir'] = (1, '"' + str(app) + '"')
    entry['LaunchOptions'] = (1, updated_options)
    temp = shortcuts.with_suffix('.proton-new')
    temp.write_bytes(native.encode_vdf(tree))
    temp.replace(shortcuts)
    temp = steam_config.with_suffix('.proton-new')
    temp.write_text(updated_steam)
    temp.replace(steam_config)
    print(json.dumps({'prepared': True, 'proton': '11.0', 'steamAppId': appid,
                      'nativeFallbackUnchanged': True, 'syncedNandReused': True,
                      'backup': str(backup), 'protonData': str(data),
                      'prefix': str(prefix)}))


if __name__ == '__main__':
    try:
        main(json.load(sys.stdin))
    except Exception as error:
        own = [f.lineno for f in traceback.extract_tb(error.__traceback__) if f.filename == __file__]
        print('Preparation stopped: ' + type(error).__name__ +
              ' at setup line ' + str(own[-1] if own else 0) + '. Private details withheld.')
        raise SystemExit(1)
