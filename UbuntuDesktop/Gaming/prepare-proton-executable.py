#!/usr/bin/env python3
"""Make a separate PE64 copy with a JIT-compatible preferred image base.

No instructions, security flags, import tables or user data are changed. Only
the image base, recorded DIR64 relocations and obsolete checksum are updated.
The original file is never written. Do not run against an active application.
"""
from pathlib import Path
import hashlib
import json
import struct
import sys


def rebase_pe64(source, new_base=0xF0000000):
    data = bytearray(source)
    def number(offset, kind='<I'):
        return struct.unpack_from(kind, data, offset)[0]
    if len(data) < 64 or data[:2] != b'MZ':
        raise ValueError('Not a PE image')
    pe = number(60)
    if data[pe:pe + 4] != b'PE\0\0' or number(pe + 4, '<H') != 0x8664:
        raise ValueError('Expected AMD64 PE image')
    opt = pe + 24
    if number(opt, '<H') != 0x20B or number(pe + 20, '<H') < 160:
        raise ValueError('Expected PE32+ optional header')
    old_base = number(opt + 24, '<Q')
    if new_base % 65536 or not 0 <= new_base < (1 << 64):
        raise ValueError('Invalid preferred image base')
    if number(opt + 112 + 4 * 8 + 4):
        raise ValueError('Signed image requires separate review')
    section_table = opt + number(pe + 20, '<H')
    sections = [(number(section_table + i * 40 + 12),
                 number(section_table + i * 40 + 20),
                 number(section_table + i * 40 + 16))
                for i in range(number(pe + 6, '<H'))]
    def file_offset(rva, size=1):
        for va, raw, length in sections:
            if va <= rva and rva + size <= va + length:
                offset = raw + rva - va
                if offset + size <= len(data):
                    return offset
        raise ValueError('Invalid relocation location')
    table_rva = number(opt + 112 + 5 * 8)
    table_size = number(opt + 112 + 5 * 8 + 4)
    if not table_rva or table_size < 8:
        raise ValueError('Relocation table absent')
    cursor = file_offset(table_rva, table_size)
    end = cursor + table_size
    count = 0
    seen = set()
    while cursor < end:
        if cursor + 8 > end:
            raise ValueError('Truncated relocation block')
        page, length = number(cursor), number(cursor + 4)
        if length < 8 or length % 2 or cursor + length > end:
            raise ValueError('Invalid relocation block')
        for index in range(cursor + 8, cursor + length, 2):
            word = number(index, '<H')
            kind = word >> 12
            if kind == 0:
                continue
            if kind != 10:
                raise ValueError('Unsupported relocation kind')
            at = file_offset(page + (word & 4095), 8)
            if at in seen:
                raise ValueError('Duplicate relocation')
            seen.add(at)
            value = (number(at, '<Q') + new_base - old_base) & ((1 << 64) - 1)
            struct.pack_into('<Q', data, at, value)
            count += 1
        cursor += length
    if not count:
        raise ValueError('No usable relocations')
    struct.pack_into('<Q', data, opt + 24, new_base)
    struct.pack_into('<I', data, opt + 64, 0)
    return bytes(data), count


def main():
    original, destination = map(Path, sys.argv[1:])
    if destination.exists() or destination.is_symlink():
        raise ValueError('Destination already exists')
    source = original.read_bytes()
    converted, count = rebase_pe64(source)
    # Exclusive creation prevents overwriting any original or existing trial.
    with destination.open('xb') as output:
        output.write(converted)
    destination.chmod(0o755)
    if original.read_bytes() != source:
        raise RuntimeError('Source changed during preparation')
    print(json.dumps({'prepared': True, 'relocations': count,
                      'originalUnchanged': True,
                      'sourceSha256': hashlib.sha256(source).hexdigest(),
                      'preparedSha256': hashlib.sha256(converted).hexdigest()}))


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        print('Preparation stopped: ' + type(error).__name__ + '. Private details withheld.')
        raise SystemExit(1)
