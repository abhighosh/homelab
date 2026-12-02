"""No network or real credentials: TomTom parsing, caching and safe failures."""
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import AsyncMock

spec = importlib.util.spec_from_file_location('echo_tomtom', Path(__file__).parents[1] /
    'custom_components/echo_home_travel/tomtom.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class Response:
    status = 200

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass

    def raise_for_status(self):
        pass

    async def json(self):
        return {'routes': [{'summary': {'travelTimeInSeconds': 2400,
            'noTrafficTravelTimeInSeconds': 1620, 'liveTrafficIncidentsTravelTimeInSeconds': 2400,
            'lengthInMeters': 30000}}]}


class Session:
    def __init__(self):
        self.response, self.calls = Response(), []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return self.response


class TomTomTests(unittest.IsolatedAsyncioTestCase):
    async def test_one_request_returns_eta_and_free_flow_delay_and_is_cached(self):
        session = Session()
        client = module.TomTomRoutes(session, AsyncMock(return_value='fake-key'))
        result = await client.get_routes('51,-1', '52,-2')
        route = result['routes'][0]
        self.assertEqual(route['duration'], 40)
        self.assertEqual(route['baseline_minutes'], 27)
        self.assertEqual(route['delay_minutes'], 13)
        self.assertEqual(route['traffic_level'], 'heavy')
        self.assertEqual((await client.get_routes('51,-1', '52,-2')), result)
        self.assertEqual(len(session.calls), 1)
        parameters = session.calls[0][1]['params']
        self.assertEqual(parameters['computeTravelTimeFor'], 'all')
        self.assertEqual(parameters['routeRepresentation'], 'summaryOnly')
        self.assertEqual(parameters['departAt'], 'now')

    async def test_missing_or_rejected_key_and_quota_backoff(self):
        session = Session()
        client = module.TomTomRoutes(session, AsyncMock(return_value=''))
        self.assertEqual((await client.get_routes('51,-1', '52,-2'))['error'], 'tomtom_key_missing')
        self.assertFalse(session.calls)
        for status, error in ((403, 'tomtom_key_rejected'), (429, 'routing_temporarily_limited')):
            session = Session()
            session.response.status = status
            client = module.TomTomRoutes(session, AsyncMock(return_value='fake-key'))
            self.assertEqual((await client.get_routes('51,-1', '52,-2'))['error'], error)
            await client.get_routes('51,-1', '53,-3')
            self.assertEqual(len(session.calls), 1)

    async def test_absent_baseline_is_neutral_and_thresholds(self):
        self.assertEqual(module.normalize_routes({'routes':[{'summary':{'travelTimeInSeconds':2400}}]})[0]['traffic_level'], 'unknown')
        for seconds, expected in ((1200, 'clear'), (1380, 'clear'), (1500, 'moderate'), (1800, 'heavy')):
            result = module.normalize_routes({'routes':[{'summary':{
                'travelTimeInSeconds':seconds, 'noTrafficTravelTimeInSeconds':1200}}]})
            self.assertEqual(result[0]['traffic_level'], expected)

    async def test_both_minutes_and_percentage_thresholds_must_be_met(self):
        for baseline, duration, expected in ((6000, 6720, 'clear'),
                (6000, 7200, 'moderate'), (6000, 7800, 'moderate'),
                (6000, 8100, 'heavy'), (1493, 1783, 'clear'), (1807, 2035, 'clear')):
            route = module.normalize_routes({'routes':[{'summary':{
                'travelTimeInSeconds':duration, 'noTrafficTravelTimeInSeconds':baseline}}]})[0]
            self.assertEqual(route['traffic_level'], expected)


if __name__ == '__main__':
    unittest.main()
