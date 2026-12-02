#!/usr/bin/env python3
"""Isolate an additional emulator and recover an existing save-owner identity.

Private paths are supplied as JSON on stdin, not committed to this repository.
Run as gaming while Steam and the application are closed. No Syncthing changes.
"""
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import struct
import subprocess
import sys

PROFILE_REL = Path('system/save/8000000000000010/su/avators/profiles.dat')
BASE = Path('/home/gaming/Emulation/storage/additional-emulator')


def register_owner(data, owner):
    if len(data) != 0x650 or not re.fullmatch(r'[A-F0-9]{32}', owner) or int(owner, 16) == 0:
        raise ValueError('Unrecognized profile database or identity')
    raw = bytes.fromhex(owner)[::-1]
    records = [data[16+i*200:16+(i+1)*200] for i in range(8)]
    for i, record in enumerate(records):
        if record[:16] == raw:
            return data, i
    empty = next((i for i, r in enumerate(records) if not any(r[:16])), None)
    if empty is None:
        raise ValueError('No free profile slot')
    # UserRaw: UUID, duplicate UUID, timestamp, 32-byte name, 128-byte extra data.
    record = raw + raw + bytes(8) + b'Player'.ljust(32, b'\0') + bytes(128)
    offset = 16+empty*200
    return data[:offset] + record + data[offset+200:], empty


def patch_ini(text, changes):
    lines = text.splitlines()
    for section, values in changes.items():
        marker = '['+section+']'
        if marker not in lines:
            lines.extend(['', marker])
        start = lines.index(marker)+1
        end = next((i for i in range(start, len(lines)) if lines[i].startswith('[')), len(lines))
        content = lines[start:end]
        for key, value in values.items():
            for name, val in [(key, str(value)), (key+'\\default', 'false')]:
                indices = [i for i,l in enumerate(content) if l.startswith(name+'=')]
                if len(indices)>1:
                    raise ValueError('Duplicate configuration key')
                if indices:
                    content[indices[0]] = name+'='+val
                else:
                    content.append(name+'='+val)
        lines[start:end] = content
    return '\n'.join(lines)+'\n'


def decode_vdf(data):
    pos=0
    def obj():
        nonlocal pos
        out={}
        while pos<len(data):
            typ=data[pos];pos+=1
            if typ==8:return out
            end=data.index(0,pos);key=data[pos:end].decode('utf-8');pos=end+1
            if typ==0:value=obj()
            elif typ==1:
                end=data.index(0,pos);value=data[pos:end].decode('utf-8');pos=end+1
            elif typ==2:value=struct.unpack_from('<I',data,pos)[0];pos+=4
            elif typ==7:value=struct.unpack_from('<Q',data,pos)[0];pos+=8
            else:raise ValueError('Unrecognized shortcut field')
            out[key]=(typ,value)
        raise ValueError('Truncated shortcuts')
    result=obj()
    if pos!=len(data):raise ValueError('Unexpected shortcut suffix')
    return result


def encode_vdf(data):
    out=bytearray()
    for key,(typ,value) in data.items():
        out.extend(bytes([typ])+key.encode()+b'\0')
        if typ==0:out.extend(encode_vdf(value))
        elif typ==1:out.extend(value.encode()+b'\0')
        elif typ==2:out.extend(struct.pack('<I',value))
        elif typ==7:out.extend(struct.pack('<Q',value))
        else:raise ValueError('Unrecognized shortcut field')
    return bytes(out)+b'\x08'


def file_hashes(root):
    return {str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob('*') if p.is_file()}


def main(job):
    if Path.home()!=Path('/home/gaming') or os.getuid()==0:
        raise RuntimeError('Run as gaming')
    for p in Path('/proc').iterdir():
        try:
            if (p/'comm').read_text().strip()=='steam':
                raise RuntimeError('Steam is still running')
            env=dict(x.split('=',1) for x in (p/'environ').read_text().split('\0') if '=' in x)
            if env.get('APPIMAGE')==job['executable']:
                raise RuntimeError('Application is still running')
        except (OSError,ValueError):pass
    config=Path(job['config']);nand=Path(job['nand']);exe=Path(job['executable'])
    if BASE.exists() or BASE.is_symlink():raise RuntimeError('Private destination already exists')
    values={l.split('=',1)[0]:l.split('=',1)[1].strip('"')
            for l in config.read_text().splitlines() if '=' in l}
    sourcesave=nand/'user/save/0000000000000000'
    owners=[p for p in sourcesave.iterdir() if p.is_dir() and p.name.startswith('DA60')]
    if len(owners)!=1:raise RuntimeError('Save-owner selection is not unique')
    owner=owners[0];original_config=config.read_bytes();original_db=(nand/PROFILE_REL).read_bytes()
    patched_db,slot=register_owner(original_db,owner.name)
    # Validate the known file format's byte order against an existing real save owner.
    known=[original_db[16+i*200:32+i*200] for i in range(8)]
    if not any(any(r) and (sourcesave/r[::-1].hex().upper()).exists() for r in known):
        raise RuntimeError('Profile UUID layout failed validation')
    before=file_hashes(owner)
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    backup=Path.home()/'.local/share/emudeck-backups'/('additional-emulator-'+stamp)
    backup.mkdir(parents=True,mode=0o700)
    shutil.copy2(config,backup/'original-config.ini')
    shutil.copy2(nand/PROFILE_REL,backup/'original-profiles.dat')
    shutil.copytree(owner,backup/'original-save-owner')
    shortcuts=Path(job['steam_shortcuts']);raw=shortcuts.read_bytes();tree=decode_vdf(raw)
    if encode_vdf(tree)!=raw:raise RuntimeError('Shortcuts round-trip validation failed')
    entries=tree['shortcuts'][1]
    matches=[entry[1] for entry in entries.values()
             if entry[0]==0 and shlex.split(entry[1].get('exe',entry[1].get('Exe',(1,'')))[1])==[str(exe)]]
    if len(matches)!=1:raise RuntimeError('Shortcut target is not unique')
    shutil.copy2(shortcuts,backup/'shortcuts.vdf')
    if shutil.disk_usage(BASE.parent).free < 15*1024**3:
        raise RuntimeError('Insufficient space for separate data')
    BASE.mkdir(mode=0o700)
    dest=BASE/'nand';dest.mkdir()
    r=subprocess.run(['rsync','-aL','--exclude=/user/save/***','--exclude=.stfolder',
                      '--exclude=.stversions','--exclude=.syncthing.*',str(nand)+'/',str(dest)+'/'],
                     capture_output=True,text=True,timeout=300)
    if r.returncode:raise RuntimeError('Private NAND copy failed')
    destination_owner=dest/'user/save/0000000000000000'/owner.name
    shutil.copytree(owner,destination_owner)
    zero=sourcesave/('0'*32)
    if zero.is_dir():shutil.copytree(zero,destination_owner.parent/zero.name)
    if file_hashes(destination_owner)!=before or file_hashes(owner)!=before:
        raise RuntimeError('Save contents changed during copy')
    (dest/PROFILE_REL).write_bytes(patched_db)
    namespace=job['namespace']
    if not namespace or '/' in namespace or namespace in ['.','..']:
        raise RuntimeError('Invalid configuration namespace')
    cfgroot=BASE/'config';dataroot=BASE/'data';cacheroot=BASE/'cache'
    privateconfig=cfgroot/namespace/'qt-config.ini';privateconfig.parent.mkdir(parents=True)
    private_data=dataroot/namespace;private_data.mkdir(parents=True)
    original_data=Path.home()/'.local/share'/namespace
    keys=original_data/'keys'
    if not keys.is_dir():
        raise RuntimeError('Existing key directory not found; original configuration unchanged')
    shutil.copytree(keys,private_data/'keys',symlinks=False)
    sdmc=BASE/'sdmc';sdmc.mkdir();load=BASE/'load';load.mkdir();dump=BASE/'dump';dump.mkdir()
    oldsdmc=Path(values.get('sdmc_directory',str(original_data/'sdmc')))
    if oldsdmc.is_dir():
        shutil.copytree(oldsdmc,sdmc,dirs_exist_ok=True,symlinks=False)
    oldload=Path(values.get('load_directory',str(original_data/'load')))
    for title in owner.iterdir():
        if title.is_dir() and (oldload/title.name).is_dir():
            shutil.copytree(oldload/title.name,load/title.name,symlinks=False)
    text=patch_ini(original_config.decode(),{
        'Data%20Storage':{'nand_directory':dest,'save_directory':dest,
                         'sdmc_directory':sdmc,'load_directory':load,'dump_directory':dump},
        'System':{'current_user':slot}})
    privateconfig.write_text(text);privateconfig.chmod(0o600)
    # Add a default profile file too; some forks use a different filename.
    wrapper=Path.home()/'.local/bin/additional-emulator'
    if wrapper.exists():raise RuntimeError('Existing launcher needs review')
    wrapper.parent.mkdir(parents=True,exist_ok=True)
    launch='#!/bin/sh\nset -eu\n'
    launch+='unset DRI_PRIME VK_LOADER_DRIVERS_SELECT\n'
    # Native Wayland windows are not reliably associated with non-Steam games
    # by Steam Input. Scope XWayland to Steam launches, not the whole desktop.
    launch+='if [ -n "${SteamAppId:-}" ]; then export QT_QPA_PLATFORM=xcb; fi\n'
    launch+='export XDG_CONFIG_HOME='+shlex.quote(str(cfgroot))+'\n'
    launch+='export XDG_DATA_HOME='+shlex.quote(str(dataroot))+'\n'
    launch+='export XDG_CACHE_HOME='+shlex.quote(str(cacheroot))+'\n'
    launch+='cd '+shlex.quote(str(BASE))+'\n'
    launch+='exec '+shlex.quote(str(exe))+' "$@"\n'
    wrapper.write_text(launch);wrapper.chmod(0o700)
    desktop=Path.home()/'.local/share/applications/additional-emulator.desktop'
    if desktop.exists():raise RuntimeError('Existing desktop launcher needs review')
    desktop.write_text('[Desktop Entry]\nType=Application\nName=Additional Emulator\n'
                       'Exec='+str(wrapper)+'\nIcon=applications-games\nTerminal=false\nCategories=Game;\n')
    desktop.chmod(0o600)
    entry=matches[0];exekey='exe' if 'exe' in entry else 'Exe'
    entry[exekey]=(1,'"'+str(wrapper)+'"');entry['StartDir']=(1,'"'+str(BASE)+'"')
    temp=shortcuts.with_suffix('.vdf.additional-new')
    with temp.open('xb') as out:
        out.write(encode_vdf(tree));out.flush();os.fsync(out.fileno())
    os.replace(temp,shortcuts)
    if config.read_bytes()!=original_config or (nand/PROFILE_REL).read_bytes()!=original_db or file_hashes(owner)!=before:
        raise RuntimeError('Original data changed concurrently; review before testing')
    print(json.dumps({'prepared':True,'saveFilesVerified':len(before),'selectedProfilePrefix':owner.name[:4],
                      'originalConfigAndProfilesUnchanged':True,'steamShortcutUpdated':True,
                      'privateDirectory':str(BASE),'launcher':str(wrapper),'backupDirectory':str(backup)}))


if __name__=='__main__':
    try:main(json.load(sys.stdin))
    except Exception as error:
        # Exception text and commands may contain private application/game names.
        print('Preparation stopped safely: '+type(error).__name__+'. Private details withheld.')
        raise SystemExit(1)
