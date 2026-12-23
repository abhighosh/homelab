import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('play_request_timeout', Path(__file__).parents[1] / 'patches/play_request_timeout.py')
patch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(patch)


class PatchTests(unittest.TestCase):
    def test_only_resolution_deadline_changes(self):
        source = 'PLAYBACK_START_TIMEOUT = 5.0\nPLAY_REQUEST_RESOLVE_TIMEOUT = 60\nQUEUE_CACHE_SAVE_DELAY = 5\n'
        self.assertEqual(patch.patch_source(source), source.replace('= 60\n', '= 180\n'))

    def test_changed_upstream_fails_closed(self):
        for source in ['', patch.NEW, patch.OLD * 2, 'PLAY_REQUEST_RESOLVE_TIMEOUT = 90\n']:
            with self.subTest(source=source), self.assertRaises(ValueError):
                patch.patch_source(source)
