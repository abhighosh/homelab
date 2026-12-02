from datetime import datetime, timezone
import importlib.util
from pathlib import Path
import unittest
from zoneinfo import ZoneInfo

spec = importlib.util.spec_from_file_location('solar', Path(__file__).parents[1] / 'packages/echo_solar_schedule.py')
solar = importlib.util.module_from_spec(spec)
spec.loader.exec_module(solar)


class SolarScheduleTests(unittest.TestCase):
    def test_sunrise_rounds_up_sunset_rounds_down(self):
        result = solar.schedule_entries(datetime(2026,10,24,6,43,33,tzinfo=timezone.utc),
            datetime(2026,10,24,16,50,42,tzinfo=timezone.utc),ZoneInfo('Europe/London'))
        self.assertEqual(result,[{'at':'07:44','mode':'weather_mood'},{'at':'17:50','mode':'clock'}])

    def test_dst_uses_local_time_without_manual_offset(self):
        result = solar.schedule_entries(datetime(2026,10,25,6,45,tzinfo=timezone.utc),
            datetime(2026,10,25,16,48,tzinfo=timezone.utc),ZoneInfo('Europe/London'))
        self.assertEqual(result[0]['at'],'06:45')
        self.assertEqual(result[1]['at'],'16:48')

    def test_invalid_interval_is_rejected(self):
        with self.assertRaises(ValueError):
            solar.schedule_entries(datetime(2026,10,24,18,tzinfo=timezone.utc),
                datetime(2026,10,24,6,tzinfo=timezone.utc),timezone.utc)


if __name__ == '__main__': unittest.main()
