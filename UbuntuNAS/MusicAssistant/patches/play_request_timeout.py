"""Allow bounded media-resolution backoff; reviewed on MA 2.10.15 and 2.11.1."""
from pathlib import Path
import py_compile

TARGET = Path('/app/venv/lib/python3.14/site-packages/music_assistant/controllers/player_queues/constants.py')
OLD = 'PLAY_REQUEST_RESOLVE_TIMEOUT = 60\n'
NEW = 'PLAY_REQUEST_RESOLVE_TIMEOUT = 180\n'


def patch_source(source):
    if source.count(OLD) != 1 or NEW in source:
        raise ValueError('Playback deadline changed; review/remove the local patch')
    return source.replace(OLD, NEW, 1)


if __name__ == '__main__':
    TARGET.write_text(patch_source(TARGET.read_text()))
    py_compile.compile(str(TARGET), doraise=True)
