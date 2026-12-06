"""Kiosk status tiles must not implicitly open large entity history dialogs."""
from pathlib import Path
import unittest
import yaml
from HomeAssistant.tests.dashboard_yaml import load_dashboard

ROOT=Path(__file__).parents[1]
class Loader(yaml.SafeLoader): pass
Loader.add_constructor('!include',lambda l,n:l.construct_scalar(n))

def cards(value):
    if isinstance(value,dict):
        if value.get('type') in ('tile','button','weather-forecast'): yield value
        for child in value.values(): yield from cards(child)
    elif isinstance(value,list):
        for child in value: yield from cards(child)

class TapPolicyTests(unittest.TestCase):
    def test_home_navigation_on_body_and_icon(self):
        config=load_dashboard(ROOT/'dashboards/echo-owner-home-section.yaml')
        targets={'sensor.echo_cat_location':'presence','sensor.echo_abhi_location':'presence',
                 'sensor.echo_vacuum_summary':'overview','sensor.echo_mower_summary':'overview'}
        found=[]
        for card in cards(config):
            entity=card.get('entity')
            if entity not in targets: continue
            found.append(entity)
            expected={'action':'navigate','navigation_path':'/echo-show/'+targets[entity]}
            self.assertEqual(card['tap_action'],expected)
            self.assertEqual(card['icon_tap_action'],expected)
        self.assertEqual(len(found),5) # Both safe/unsafe Cat variants.

    def test_no_implicit_history_or_long_press(self):
        files=[ROOT/'dashboards/echo-owner-home-section.yaml',ROOT/'dashboards/echo-weather-view.yaml',
               ROOT/'dashboards/ubuntu-desktop-controls.yaml']
        files+=sorted((ROOT/'dashboards').glob('echo-guest-show-*.yaml'))
        owner=ROOT/'config/echo-dashboard.yaml'
        if owner.exists():files.append(owner)
        for path in files:
            for card in cards(yaml.load(path.read_text(),Loader=Loader)):
                with self.subTest(file=path.name,entity=card.get('entity'),name=card.get('name')):
                    self.assertIn('tap_action',card)
                    if card.get('entity')!='input_number.heating_boost_temperature':
                        self.assertNotEqual(card['tap_action']['action'],'more-info')
                    for gesture in ['hold_action','double_tap_action']:
                        self.assertEqual(card[gesture],{'action':'none'})
                    if card['type']=='tile':
                        self.assertEqual(card['icon_tap_action'],card['tap_action'])

    def test_schedule_confirmation_is_not_bypassed_by_icon(self):
        config=load_dashboard(ROOT/'dashboards/echo-owner-home-section.yaml')
        for card in cards(config):
            if card.get('entity') in ['input_boolean.roborock_schedule_enabled','switch.garden_rodney_enable_schedule']:
                self.assertIn('confirmation',card['tap_action'])
                self.assertEqual(card['icon_tap_action'],card['tap_action'])

if __name__=='__main__': unittest.main()
