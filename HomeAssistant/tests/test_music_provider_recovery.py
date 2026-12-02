import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('recovery', Path(__file__).parents[1] / 'packages/music_provider_recovery.py')
recovery = importlib.util.module_from_spec(spec)
spec.loader.exec_module(recovery)


class RecoveryTests(unittest.TestCase):
    def config(self, **changes):
        result = {'instance_id': 'source', 'domain': 'spotify', 'enabled': True,
                  'last_error': {'message': 'Cannot connect: DNS server refused query'}}
        result.update(changes)
        return result

    def select(self, config=None, loaded=None, players=None, history=None):
        return recovery.candidates([config or self.config()], loaded or [], players or [], history or {}, 10000)[0]

    def test_dns_failure_selected(self):
        self.assertEqual(len(self.select()), 1)

    def test_healthy_untouched(self):
        self.assertEqual(self.select(loaded=[{'instance_id': 'source', 'available': True}]), [])

    def test_disabled_untouched(self):
        self.assertEqual(self.select(config=self.config(enabled=False)), [])

    def test_authentication_error_untouched(self):
        self.assertEqual(self.select(config=self.config(last_error={'message': 'Invalid credentials'})), [])

    def test_unrelated_provider_untouched(self):
        self.assertEqual(self.select(config=self.config(domain='sonos')), [])

    def test_playing_untouched(self):
        self.assertEqual(self.select(players=[{'playback_state': 'playing'}]), [])
        self.assertEqual(self.select(players=[{'state': 'playing'}]), [])

    def test_three_attempt_limit(self):
        self.assertEqual(self.select(history={'source': [9000, 9500, 9900]}), [])

    def test_old_attempts_expire(self):
        self.assertEqual(len(self.select(history={'source': [100, 200, 300]})), 1)

    def test_no_error_no_action(self):
        self.assertEqual(self.select(config=self.config(last_error=None)), [])


if __name__ == '__main__':
    unittest.main()
