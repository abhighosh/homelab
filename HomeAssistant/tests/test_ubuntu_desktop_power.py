from pathlib import Path
import unittest
import yaml
from jinja2 import Environment

ROOT = Path(__file__).parents[1]

class DesktopPowerTests(unittest.TestCase):
    def test_serialised_bounded_request(self):
        package = yaml.safe_load((ROOT/'packages/ubuntu_desktop_wake.yaml').read_text())
        script = package['script']['ubuntu_desktop_power']
        self.assertEqual(script['mode'], 'single')
        self.assertEqual(script['max_exceeded'], 'silent')
        self.assertIn('operation in', script['sequence'][0]['value_template'])
        self.assertIn('+ 90', script['sequence'][1]['variables']['deadline'])
        text = str(script)
        self.assertIn('homeassistant.update_entity', text)
        self.assertIn('Wake failed', text)
        self.assertNotIn('reboot', text)
        self.assertNotIn('shutdown', text)

    def test_ui_both_actions_blocked_during_transition(self):
        ui = yaml.safe_load((ROOT/'dashboards/ubuntu-desktop-controls.yaml').read_text())
        self.assertEqual(ui['cards'][0]['entity'], 'sensor.ubuntu_desktop_status')
        for name in ('Wake', 'Sleep'):
            cards = [c for c in ui['cards'][1:] if c['card']['name'] == name]
            idle = next(c['card'] for c in cards if c['conditions'][0]['state']=='off')
            busy = next(c['card'] for c in cards if c['conditions'][0]['state']=='on')
            self.assertEqual(idle['tap_action']['target']['entity_id'], 'script.ubuntu_desktop_power')
            self.assertEqual(idle['tap_action'], idle['icon_tap_action'])
            self.assertIn('confirmation', idle['tap_action'])
            self.assertEqual(busy['tap_action']['action'], 'none')
            self.assertEqual(busy['icon_tap_action']['action'], 'none')

    def test_status_does_not_claim_sleep_or_success_without_confirmation(self):
        package = yaml.safe_load((ROOT/'packages/ubuntu_desktop_wake.yaml').read_text())
        status = package['template'][0]['sensor'][0]['state']
        template = Environment().from_string(status)
        for running, message, network, expected in [
            ('on','Waking…','off','Waking…'),
            ('on','Sleeping…','on','Sleeping…'),
            ('off','','on','Awake'),
            ('off','','off','Asleep / offline'),
            ('off','Wake failed','off','Wake failed'),
            ('off','Wake failed','on','Awake'),
            ('off','Sleep failed','off','Asleep / offline'),
            ('off','','unavailable','Unavailable')]:
            states={'script.ubuntu_desktop_power':running,
                    'input_text.ubuntu_desktop_power_status':message,
                    'switch.ubuntu_desktop':network}
            self.assertEqual(template.render(states=lambda e:states[e], is_state=lambda e,s:states[e]==s).strip(),expected)

if __name__ == '__main__': unittest.main()
