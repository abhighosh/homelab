import importlib.util
from pathlib import Path
import unittest
import yaml
from HomeAssistant.tests.dashboard_yaml import load_dashboard

spec = importlib.util.spec_from_file_location('echo_weather', Path(__file__).parents[1] / 'packages/echo_weather.py')
weather = importlib.util.module_from_spec(spec)
spec.loader.exec_module(weather)


class ForecastTests(unittest.TestCase):
    def test_current_weather_icon_and_centred_spacing(self):
        config=load_dashboard(Path(__file__).parents[1]/'dashboards/echo-weather-view.yaml')
        tile=config['sections'][0]['cards'][0]
        self.assertTrue(tile['vertical'])
        self.assertEqual(tile['grid_options'],{'columns':6,'rows':1.85,'min_rows':1})
        styles=tile['card_mod']['style']
        self.assertIn('--mdc-icon-size: 40px',styles['.'])
        self.assertIn('gap: 4px',styles['ha-tile-container$'])
        self.assertIn('justify-content: center',styles['ha-tile-container$'])

    def test_graph_loader_preserves_forecast_chart(self):
        config=load_dashboard(Path(__file__).parents[1]/'dashboards/echo-weather-view.yaml')
        wrapper=config['sections'][0]['cards'][-1]
        self.assertEqual(wrapper['type'],'custom:echo-loading-card')
        self.assertEqual(wrapper['grid_options'],{'columns':24,'rows':3})
        self.assertEqual(wrapper['forecast_status_entity'],'sensor.echo_hourly_forecast')
        self.assertEqual(len(config['sections'][0]['cards']),3)
        chart=wrapper['card']
        self.assertEqual(chart['type'],'custom:apexcharts-card')
        self.assertEqual([s['name'] for s in chart['series']],['Daylight','Temperature','Chance of rain'])
        self.assertFalse(chart['apex_config']['chart']['animations']['enabled'])
        self.assertFalse(chart['apex_config']['chart']['redrawOnParentResize'])
    def test_condition_codes_and_day_night(self):
        self.assertEqual(weather.condition(0, True), 'sunny')
        self.assertEqual(weather.condition(0, False), 'clear-night')
        self.assertEqual(weather.condition(65), 'pouring')
        self.assertEqual(weather.condition(95), 'lightning-rainy')
        self.assertEqual(weather.condition(999), 'exceptional')

    def test_probability_is_not_amount_and_missing_values_remain_missing(self):
        payload = {
            'current': {'temperature_2m': 15, 'relative_humidity_2m': 70,
                        'weather_code': 2, 'is_day': 1, 'wind_speed_10m': 8},
            'hourly': {'time': [10000, 13600], 'temperature_2m': [15, 16],
                       'precipitation_probability': [80, None], 'precipitation': [0.2, 0],
                       'weather_code': [61, 2], 'is_day': [1, 1]},
            'daily': {'temperature_2m_max': [20], 'temperature_2m_min': [10],
                      'sunrise': [8000], 'sunset': [50000], 'time': [0],
                      'weather_code': [61], 'precipitation_sum': [2.3],
                      'precipitation_probability_max': [85]},
        }
        result = weather.adapt(payload, now=10000)
        self.assertEqual(result['forecast'][0]['precipitation_probability'], 80)
        self.assertEqual(result['forecast'][0]['precipitation'], 0.2)
        self.assertIsNone(result['forecast'][1]['precipitation_probability'])
        self.assertTrue(result['forecast'][0]['datetime'].endswith('+00:00'))
        self.assertEqual(result['daily_forecast'][0]['temperature'], 20)
        self.assertEqual(result['daily_forecast'][0]['templow'], 10)
        self.assertEqual(result['daily_forecast'][0]['condition'], 'rainy')
        self.assertEqual(result['daily_forecast'][0]['precipitation'], 2.3)
        self.assertEqual(result['daily_forecast'][0]['precipitation_probability'], 85)

    def test_forecast_card_horizons_and_existing_sizes(self):
        base=Path(__file__).parents[1]/'dashboards'
        owner=load_dashboard(base/'echo-owner-home-section.yaml')
        self.assertEqual(owner['cards'][0]['cards'][1]['forecast_slots'],12)
        for device in (1,2):
            # These files contain !include directives elsewhere; only ignore
            # those directives while inspecting the unchanged native home card.
            class Loader(yaml.SafeLoader): pass
            Loader.add_constructor('!include',lambda loader,node: loader.construct_scalar(node))
            guest=yaml.load((base/f'echo-guest-show-{device}.yaml').read_text(),Loader=Loader)
            card=guest['views'][0]['sections'][0]['cards'][1]
            self.assertEqual(card['forecast_slots'],12)
            self.assertEqual(card['forecast_type'],'hourly')
        pane=load_dashboard(base/'echo-weather-view.yaml')
        daily=pane['sections'][0]['cards'][1]
        self.assertEqual(daily['forecast_type'],'daily')
        self.assertEqual(daily['forecast_slots'],7)
        self.assertEqual(daily['grid_options'],{'columns':18,'rows':1.85,'min_rows':1})
        self.assertEqual(weather.PARAMETERS['forecast_days'],7)


if __name__ == '__main__': unittest.main()
