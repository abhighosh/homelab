from pathlib import Path
import unittest
import yaml
from jinja2 import Environment


class MusicProgressTests(unittest.TestCase):
    def render(self, phase='Playing', player='paused', busy=False, selection='Kitchen'):
        package=yaml.safe_load((Path(__file__).parents[1]/'packages/echo_recent_music.yaml').read_text())
        source=package['template'][0]['sensor'][0]['state']
        states={'input_text.echo_music_phase':phase,
                'input_select.echo_media_player':selection,
                'binary_sensor.echo_music_busy':'on' if busy else 'off',
                'media_player.kitchen':player,
                'media_player.snug':'playing'}
        return Environment().from_string(source).render(
            states=lambda entity:states.get(entity,'unknown'),
            is_state=lambda entity,value:states.get(entity)==value).strip()

    def test_live_player_state_replaces_stale_command_result(self):
        for value,label in [('playing','Playing'),('paused','Paused'),('idle','Idle'),
                            ('off','Off'),('buffering','Buffering…'),('unavailable','Player unavailable')]:
            self.assertEqual(self.render(player=value),label)
        self.assertEqual(self.render(selection='Snug'),'Playing')
        self.assertEqual(self.render(phase='Shuffle off'),'Paused')

    def test_keep_in_progress_and_failure_feedback(self):
        self.assertEqual(self.render(phase='Preparing mix…',busy=True),'Preparing mix…')
        self.assertEqual(self.render(phase='Starting playback…'),'Could not start — try again')
        self.assertEqual(self.render(phase='Not started — try again'),'Not started — try again')


if __name__=='__main__': unittest.main()
