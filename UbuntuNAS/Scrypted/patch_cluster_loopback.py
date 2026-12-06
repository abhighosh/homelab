"""Backport upstream's local IPv4 listener correction; never change cluster mode."""
import ast
from pathlib import Path
import sys

OLD = '''    if not SCRYPTED_CLUSTER_ADDRESS or SCRYPTED_CLUSTER_ADDRESS == "127.0.0.1":
        server = await asyncio.start_server(callback, host=None, port=0)
'''
NEW = OLD.replace('host=None', 'host="127.0.0.1"')


def patch_source(source):
    ast.parse(source)
    if source.count(OLD) != 1:
        raise ValueError("Unexpected upstream listener source: review before rebuilding")
    patched = source.replace(OLD, NEW, 1)
    ast.parse(patched)
    return patched


if __name__ == "__main__":
    target = Path(sys.argv[1])
    target.write_text(patch_source(target.read_text()))
    print("Applied local-only IPv4 listener backport; cluster-mode path unchanged.")
