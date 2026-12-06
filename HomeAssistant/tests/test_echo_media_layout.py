from pathlib import Path
import unittest
import yaml
from HomeAssistant.tests.dashboard_yaml import load_dashboard


class DashboardLoader(yaml.SafeLoader):
    pass


DashboardLoader.add_constructor('!include', lambda loader, node: loader.construct_scalar(node))


class MediaLayoutTests(unittest.TestCase):
    def test_volume_rows_have_native_step_controls_and_no_duplicate_icon(self):
        root = Path(__file__).parents[1]
        files = list((root / 'dashboards').glob('echo-guest-show-*.yaml'))
        if (root / 'config/echo-dashboard.yaml').exists():
            files.append(root / 'config/echo-dashboard.yaml')
        for file in files:
            config = yaml.load(file.read_text(), Loader=DashboardLoader)
            media = next(v for v in config['views'] if isinstance(v, dict) and v.get('title') == 'Media')
            cards = media['sections'][0]['cards']
            rows = [c.get('card', c) if c['type'] == 'conditional' else c for c in cards]
            rows = [c for c in rows if c.get('type') == 'custom:mod-card']
            self.assertTrue(rows, file.name)
            for row in rows:
                label, minus, slider, plus = row['card']['cards']
                self.assertEqual(label['name'], 'Volume')
                self.assertEqual(label['state_content'], 'volume_level')
                self.assertFalse(label['hide_state'])
                self.assertFalse(slider['features'][0]['show_mute_button'])
                self.assertEqual(minus['icon'], 'mdi:minus')
                self.assertEqual(plus['icon'], 'mdi:plus')
                for button, action in ((minus, 'volume_down'), (plus, 'volume_up')):
                    self.assertIn('max-height: 44px !important', button['card_mod']['style'])
                    self.assertEqual(button['tap_action']['perform_action'], 'media_player.' + action)
                    self.assertEqual(button['tap_action']['target']['entity_id'], slider['entity'])
                self.assertEqual(label['entity'], slider['entity'])

    def test_owner_home_player_lighting_and_moved_detections(self):
        root = Path(__file__).parents[1]
        path = root / 'config/echo-dashboard.yaml'
        if not path.exists(): self.skipTest('Runtime owner dashboard not present')
        config=yaml.load(path.read_text(), Loader=DashboardLoader)
        home=next(v for v in config['views'] if isinstance(v,dict) and v.get('path')=='home')
        self.assertEqual(home['sections'][0],'dashboards/echo-owner-home-section.yaml')
        cards=load_dashboard(root/'dashboards/echo-owner-home-section.yaml')['cards']
        top=cards[0]
        self.assertEqual(top['columns'],10)
        self.assertIn('grid-column:span 3',top['card_mod']['style'])
        self.assertIn('grid-column:span 4',top['card_mod']['style'])
        self.assertTrue(cards[-1]['room_only'])
        self.assertEqual(cards[-1]['layout'],'horizontal')
        self.assertTrue(cards[-1]['compact'])
        player=top['cards'][2]
        self.assertEqual(player['card']['type'],'media-control')
        self.assertEqual(player['entity_selector'],'input_select.echo_media_player')
        self.assertEqual(set(player['player_entities'].values()),
                         {'media_player.kitchen', 'media_player.snug', 'media_player.spotify_agonline'} |
                         {f'media_player.echo_show_{n}' for n in range(1, 8)})
        cameras=next(v for v in config['views'] if isinstance(v,dict) and v.get('path')=='cameras')
        self.assertEqual(cameras['sections'][0]['cards'][-1],'dashboards/echo-recent-detections-card.yaml')
        detections=yaml.safe_load((root/'dashboards/echo-recent-detections-card.yaml').read_text())
        self.assertEqual(detections['grid_options'],{'columns':8,'rows':2})
        self.assertIn('#root {height:100%}',detections['card_mod']['style'])

    def test_guest_intercom_matches_owner_button(self):
        root = Path(__file__).parents[1]
        buttons = []
        for path in [root / 'dashboards' / f'echo-guest-show-{n}.yaml' for n in range(1, 7)] + [root / 'config/echo-dashboard.yaml']:
            if not path.exists(): continue
            config = yaml.load(path.read_text(), Loader=DashboardLoader)
            view = next(v for v in config['views'] if isinstance(v, dict) and v.get('path') == 'intercom')
            buttons.append(view['sections'][0]['cards'][0])
        self.assertTrue(all(button == buttons[0] for button in buttons))

    def test_guest_home_room_lighting_and_balanced_columns(self):
        root = Path(__file__).parents[1] / 'dashboards'
        for n in range(1, 7):
            config = yaml.load((root / f'echo-guest-show-{n}.yaml').read_text(), Loader=DashboardLoader)
            home = next(v for v in config['views'] if isinstance(v, dict) and v.get('path') == 'home')
            clock, weather, lighting, player, library = home['sections'][0]['cards']
            self.assertEqual([c['grid_options']['columns'] for c in (clock, weather, lighting, player, library)], [8, 16, 8, 11, 5])
            self.assertEqual(library['grid_options']['rows'], player['grid_options']['rows'])
            self.assertEqual(library['mode'], 'library')
            self.assertEqual(library['scope'], f'echo_show_{n}')
            self.assertEqual(clock['grid_options']['rows'], weather['grid_options']['rows'])
            self.assertEqual(lighting['grid_options']['rows'], player['grid_options']['rows'])
            self.assertTrue(lighting['guest'])
            self.assertTrue(lighting['compact'])
            full = yaml.safe_load((root / f'echo-lighting-guest-{n}-view.yaml').read_text())
            self.assertEqual(lighting['device'], full['sections'][0]['cards'][0]['device'])
            self.assertEqual(player['card']['entity'], f'media_player.echo_show_{n}_guest_player')
            self.assertNotIn('content_padding', player)
            self.assertTrue(player['playback_feedback'])

    def test_media_columns_and_bottom_action_row(self):
        root = Path(__file__).parents[1]
        files = [root / 'dashboards' / f'echo-guest-show-{n}.yaml' for n in range(1, 7)]
        owner = root / 'config/echo-dashboard.yaml'
        if owner.exists(): files.append(owner)
        for file in files:
            with self.subTest(file=file.name):
                config = yaml.load(file.read_text(), Loader=DashboardLoader)
                media = next(v for v in config['views'] if isinstance(v, dict) and v.get('title') == 'Media')
                cards = media['sections'][0]['cards']
                queue = next(c for c in cards if c['type'] == 'custom:echo-jukebox-card')
                self.assertEqual(queue['grid_options'], {'columns': 7, 'rows': 4})
                selectors = next(c for c in cards if c['type'] == 'entities')
                self.assertEqual(selectors['grid_options'], {'columns': 5, 'rows': 3})
                self.assertTrue(all(e['compact'] for e in selectors['entities']))
                bottom = cards[-1]
                bottom['cards'] = [yaml.safe_load((root / 'dashboards' / c.removeprefix('dashboards/')).read_text())
                                   if isinstance(c, str) else c for c in bottom['cards']]
                self.assertEqual(bottom['columns'], 5)
                self.assertEqual(bottom['grid_options'], {'columns': 12, 'rows': 1})
                names = [c.get('name') for c in bottom['cards']]
                self.assertIn('Play selection', names)
                self.assertIn('Browse music' if file == owner else 'Search music', names)
                self.assertIn('Show queue', names)
                if file == owner:
                    browse = next(c for c in bottom['cards'] if c.get('name') == 'Browse music')
                    self.assertEqual(browse['icon'], 'mdi:music-box-multiple-outline')
                    self.assertEqual(browse['tap_action'], {'action':'url','url_path':'ks://music-library'})
                    self.assertEqual(browse['hold_action']['navigation_path'], '/echo-show/music-search')
                    mix = next(c['card'] for c in bottom['cards']
                               if c.get('card', {}).get('name') == 'Autoplay')
                    self.assertEqual(mix['entity'], 'binary_sensor.echo_endless_mix_active')
                    self.assertTrue(mix['state_color'])
                    self.assertEqual(mix['tap_action']['target']['entity_id'], 'script.echo_start_queue_mix')
                    self.assertNotIn('confirmation', mix['tap_action'])


if __name__ == '__main__':
    unittest.main()
