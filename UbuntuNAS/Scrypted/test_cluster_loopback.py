import unittest
from patch_cluster_loopback import OLD, NEW, patch_source


class LoopbackPatchTests(unittest.TestCase):
    def test_changes_only_local_branch(self):
        source = 'async def cluster_listen_zero(callback):\n' + OLD + '''        return server
    return await asyncio.start_server(callback, host=SCRYPTED_CLUSTER_ADDRESS, port=0)
'''
        self.assertEqual(patch_source(source), source.replace(OLD, NEW))

    def test_refuses_changed_or_already_fixed_source(self):
        for source in ('pass\n', 'async def f(callback):\n' + NEW + '        return server\n'):
            with self.assertRaises(ValueError):
                patch_source(source)

    def test_refuses_invalid_python(self):
        with self.assertRaises(SyntaxError):
            patch_source('not python !')


if __name__ == '__main__':
    unittest.main()
