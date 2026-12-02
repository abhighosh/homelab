import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('bbc_live_ids', Path(__file__).parents[1] / 'patches/bbc_live_ids.py')
patch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(patch)


class PatchTests(unittest.TestCase):
    def test_only_live_browse_references_change(self):
        source = ('before = station.item_id\n    async def _station_list(\n'
                  'if station.item_id:\nitem_id=station.item_id\nmapping=station.item_id\n'
                  '    async def _get_menu(\nafter = station.item_id\n')
        result = patch.patch_source(source)
        self.assertEqual(result.count('station.id'), 3)
        self.assertIn('before = station.item_id', result)
        self.assertIn('after = station.item_id', result)

    def test_changed_upstream_fails_closed(self):
        with self.assertRaises(ValueError):
            patch.patch_source('    async def _station_list(\nstation.id\n    async def _get_menu(\n')


if __name__ == '__main__': unittest.main()
