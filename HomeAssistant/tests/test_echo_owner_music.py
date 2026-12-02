import importlib.util
from pathlib import Path
import unittest
import yaml

ROOT = Path(__file__).parents[1]
spec = importlib.util.spec_from_file_location('builder', ROOT / 'packages/build_echo_owner_music.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)

class OwnerMusicTests(unittest.TestCase):
    def test_generated_file_matches_source(self):
        self.assertEqual(builder.build(), yaml.safe_load((ROOT / 'packages/echo_owner_music_generated.yaml').read_text()))

    def test_independent_state_and_scripts_without_extra_polling(self):
        config = builder.build()
        self.assertNotIn('command_line', config)
        self.assertNotIn('shell_command', config)
        for n in range(1, 7):
            prefix = f'echo_show_{n}_owner_'
            self.assertNotIn('initial', config['input_select'][prefix+'media_player'])
            for name in ['play_recent_music', 'start_queue_mix', 'set_shuffle']:
                script = config['script'][prefix+name]
                text = str(script)
                self.assertNotIn('input_select.echo_media_player', text)
                self.assertNotIn('input_text.echo_music_phase', text)
            sequence = config['script'][prefix+'start_queue_mix']['sequence']
            call = next(s for s in sequence if s.get('action') == 'script.echo_jukebox')
            self.assertEqual(call['data']['payload']['owner_device'], f'echo_show_{n}')

    def test_all_screensavers_keep_guest_lock_and_owner_scope(self):
        for n in range(1, 7):
            suffix = '' if n == 1 else f'_{n}'
            content = (ROOT / f'packages/echo_screensaver_music{suffix}.yaml').read_text()
            self.assertIn(f'input_select.echo_show_{n}_owner_media_player', content)
            self.assertIn(f'input_boolean.echo_show_{n}_guest_mode', content)
            self.assertNotIn('input_select.echo_media_player', content)

if __name__ == '__main__': unittest.main()
