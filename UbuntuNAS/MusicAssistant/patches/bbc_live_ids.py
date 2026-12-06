"""Fix BBC live browse IDs (reviewed on 2.10.15), failing closed on changed code."""
from pathlib import Path
import py_compile

TARGET = Path('/app/venv/lib/python3.14/site-packages/music_assistant/providers/bbc_sounds/__init__.py')


def patch_source(source):
    start = source.index('    async def _station_list(\n')
    end = source.index('    async def _get_menu(\n', start)
    section = source[start:end]
    if section.count('station.item_id') != 3:
        raise ValueError('BBC browse implementation changed; review/remove the local patch')
    # Match the native get_station resolver and Adaptor._convert_live_station.
    section = section.replace('station.item_id', 'station.id')
    return source[:start] + section + source[end:]


if __name__ == '__main__':
    TARGET.write_text(patch_source(TARGET.read_text()))
    py_compile.compile(str(TARGET), doraise=True)
