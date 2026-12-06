from pathlib import Path
import tempfile
import unittest
import yaml

from HomeAssistant.tests.dashboard_yaml import load_dashboard


class DashboardYamlTests(unittest.TestCase):
    def test_resolves_shared_styles_relative_to_the_dashboard(self):
        root = Path(__file__).parents[1] / 'dashboards'
        dashboard = load_dashboard(root / 'echo-owner-home-section.yaml')
        self.assertIsInstance(dashboard['card_mod']['style'], str)
        self.assertIn('grid-template-columns', dashboard['cards'][0]['card_mod']['style'])

    def test_unknown_tags_are_not_executed(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'bad.yaml'
            path.write_text('value: !unsupported test\n')
            with self.assertRaises(yaml.constructor.ConstructorError):
                load_dashboard(path)

    def test_missing_include_is_an_error_not_silently_ignored(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'missing.yaml'
            path.write_text('style: !include absent.yaml\n')
            with self.assertRaises(FileNotFoundError):
                load_dashboard(path)
