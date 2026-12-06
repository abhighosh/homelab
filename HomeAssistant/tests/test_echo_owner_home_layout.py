"""Keep the overview's top cards within their Sections row on wide screens."""
import unittest
from pathlib import Path
import yaml
from HomeAssistant.tests.dashboard_yaml import load_dashboard


class OwnerHomeLayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.section = load_dashboard(Path(__file__).parents[1] / 'dashboards' /
                                     'echo-owner-home-section.yaml')

    def test_existing_row_sizes_and_columns_preserved(self):
        top, statuses, lighting = self.section['cards']
        self.assertEqual(len(top['cards']), 4)
        self.assertEqual(top['cards'][3]['type'], 'conditional')
        self.assertEqual(top['cards'][3]['card']['entity'], 'sensor.thermostat_2_current_temperature')
        self.assertEqual(top['grid_options']['rows'], 2)
        self.assertEqual(statuses['grid_options']['rows'], 2)
        self.assertEqual(lighting['grid_options']['rows'], 1)
        self.assertIn('grid-column:span 4', top['card_mod']['style'])
        self.assertIn('grid-column:span 3', top['card_mod']['style'])

    def test_top_grid_can_shrink_below_intrinsic_image_size(self):
        style = self.section['cards'][0]['card_mod']['style']
        self.assertIn('grid-template-rows:minmax(0,1fr)', style)
        self.assertIn('min-height:0', style)
        self.assertIn('overflow:hidden', style)
        self.assertIn('height:100%;min-height:0', style)
        self.assertIn('height: clamp(120px, calc(100dvh - 280px), 520px)',
                      self.section['card_mod']['style'])

    def test_backdrop_does_not_drive_width_dependent_height(self):
        clock = self.section['cards'][0]['cards'][0]
        style = clock['card_mod']['style']
        self.assertIn('ha-card {position:relative', style)
        self.assertIn('hui-image {position:absolute;inset:0', style)
        self.assertEqual(len(clock['elements']), 2)

    def test_all_enrolled_echo_players_have_home_cards(self):
        players = self.section['cards'][0]['cards'][2]['player_entities']
        for n in range(1, 8):
            self.assertIn(f'media_player.echo_show_{n}', players.values())


if __name__ == '__main__':
    unittest.main()
