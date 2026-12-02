from pathlib import Path
import unittest
import yaml
from jinja2 import Environment


class ModeIconTests(unittest.TestCase):
    def render(self, mode='off', busy='off', status='Owner mode'):
        package = yaml.safe_load((Path(__file__).parents[1] / 'packages/echo_guest_mode.yaml').read_text())
        icon = package['template'][0]['select'][0]['icon']
        values = {'input_boolean.echo_show_1_guest_mode': mode,
                  'script.echo_show_1_set_guest_mode': busy,
                  'input_text.echo_show_1_guest_status': status}
        return Environment().from_string(icon).render(
            states=lambda entity: values.get(entity, 'unknown'),
            is_state=lambda entity, state: values.get(entity) == state,
            has_value=lambda entity: values.get(entity) not in ('unknown', 'unavailable', None),
        ).strip()

    def test_owner_icon(self):
        self.assertEqual(self.render(), 'mdi:account-check')

    def test_guest_icon(self):
        self.assertEqual(self.render(mode='on', status='Guest mode'), 'mdi:account-lock')

    def test_busy_takes_priority(self):
        self.assertEqual(self.render(busy='on', status='Stopping playback…'), 'mdi:loading')

    def test_error_icon(self):
        self.assertEqual(self.render(status='Echo did not stop playback; mode was not changed'), 'mdi:alert-circle')

    def test_empty_initial_status_is_not_error(self):
        self.assertEqual(self.render(status=''), 'mdi:account-check')


if __name__ == '__main__':
    unittest.main()
