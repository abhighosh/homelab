"""No network: verify cached lookups, failure handling and request limits."""
import importlib.util
import ast
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

spec = importlib.util.spec_from_file_location('travel_resolver', Path(__file__).parents[1] /
    'custom_components/echo_home_travel/resolver.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
traffic_spec = importlib.util.spec_from_file_location('travel_traffic', Path(__file__).parents[1] /
    'custom_components/echo_home_travel/traffic.py')
traffic = importlib.util.module_from_spec(traffic_spec)
traffic_spec.loader.exec_module(traffic)


class Response:
    def __init__(self, payload):
        self.payload = payload

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass

    def raise_for_status(self):
        pass

    async def json(self):
        return self.payload


class Session:
    def __init__(self, payload):
        self.payload, self.calls = payload, []

    def get(self, endpoint, **kwargs):
        self.calls.append((endpoint, kwargs))
        return Response(self.payload)


class ResolverTests(unittest.IsolatedAsyncioTestCase):
    async def test_native_route_handoff_preserves_coordinate_string(self):
        source = (Path(__file__).parents[1] /
            'custom_components/echo_home_travel/__init__.py').read_text()
        setup = next(n for n in ast.parse(source).body if isinstance(n, ast.AsyncFunctionDef))
        function = next(n for n in setup.body if isinstance(n, ast.AsyncFunctionDef) and n.name == 'travel_times')
        native = AsyncMock(return_value={'routes': [{'duration': 25}]})
        resolve = AsyncMock(return_value={'coordinates': '51.75, -1.25', 'error': ''})
        hass = SimpleNamespace(services=SimpleNamespace(async_call=native),
            states=SimpleNamespace(get=lambda _: SimpleNamespace(attributes={'latitude': 51, 'longitude': -1})))
        namespace = {'hass': hass, 'resolve': resolve, 'settings': {},
                     'add_traffic_comparison': traffic.add_traffic_comparison}
        exec(compile(ast.Module(body=[function], type_ignores=[]), '<travel>', 'exec'), namespace)
        result = await namespace['travel_times'](SimpleNamespace(context=None, data={}))
        self.assertEqual(result['routes'][0]['duration'], 25)
        self.assertEqual(native.call_args.args[:2], ('waze_travel_time', 'get_travel_times'))
        self.assertIsInstance(native.call_args.args[2]['destination'], str)
        self.assertEqual(native.call_args.args[2]['origin'], '51.0,-1.0')
        await namespace['travel_times'](SimpleNamespace(context=None, data={'origin':'52.5, -1.5'}))
        self.assertEqual(native.call_args.args[2]['origin'], '52.5,-1.5')
        self.assertEqual(native.call_args.args[2]['base_coordinates'], {'latitude':52.5, 'longitude':-1.5})
        hass.states.get = lambda entity: (SimpleNamespace(state='53.5, -2.5')
            if entity == 'input_text.echo_travel_origin' else
            SimpleNamespace(attributes={'latitude':51, 'longitude':-1}))
        await namespace['travel_times'](SimpleNamespace(context=None, data={}))
        self.assertEqual(native.call_args.args[2]['origin'], '53.5,-2.5')
        result = await namespace['travel_times'](SimpleNamespace(context=None, data={'origin':'A private home address'}))
        self.assertEqual(result['error'], 'origin_unavailable')
        resolve.return_value = {'coordinates': '', 'error': 'destination_not_found'}
        native.reset_mock()
        self.assertEqual((await namespace['travel_times'](SimpleNamespace(context=None, data={})))['error'], 'destination_not_found')
        native.assert_not_called()

    async def test_traffic_thresholds_and_unmatched_routes(self):
        base = {'name':'A road', 'street_names':['A1'], 'distance':20, 'duration':20}
        routes = [{**base, 'duration':duration} for duration in (20, 25, 30)]
        self.assertEqual([r['traffic_level'] for r in traffic.add_traffic_comparison(routes, [base])],
                         ['clear', 'moderate', 'heavy'])
        self.assertEqual(traffic.add_traffic_comparison([{**base, 'name':'Other route'}], [base])[0]['traffic_level'], 'unknown')
        self.assertEqual(traffic.add_traffic_comparison([dict(base)], [])[0]['traffic_level'], 'unknown')

    async def test_persistent_cache_and_destination_only(self):
        session = Session([{'lat': '51.75', 'lon': '-1.25'}])
        store = type('Store', (), {'async_save': AsyncMock()})()
        resolver = module.DestinationResolver(session, store, 'https://example.test/search', {})
        first = await resolver.resolve('Oxford Station')
        self.assertEqual(first['coordinates'], '51.75, -1.25')
        self.assertEqual(await resolver.resolve('  OXFORD   Station '), first)
        restored = module.DestinationResolver(session, store, resolver.endpoint, resolver.cache)
        self.assertEqual(await restored.resolve('Oxford Station'), first)
        self.assertEqual(len(session.calls), 1)
        self.assertEqual(session.calls[0][1]['params'],
                         {'q': 'Oxford Station', 'format': 'jsonv2', 'limit': 1})
        self.assertNotIn('Oxford', str(resolver.cache))

    async def test_failed_lookup_is_cached_and_new_queries_throttled(self):
        session = Session([])
        store = type('Store', (), {'async_save': AsyncMock()})()
        resolver = module.DestinationResolver(session, store, 'https://example.test/search', {})
        with patch.object(module.asyncio, 'sleep', new_callable=AsyncMock) as sleep:
            self.assertEqual((await resolver.resolve('Unknown place'))['error'], 'destination_not_found')
            await resolver.resolve('Unknown place')
            await resolver.resolve('Another place')
            self.assertEqual(len(session.calls), 2)
            self.assertGreater(sleep.call_args.args[0], 1)

    async def test_invalid_response_is_safe_failure(self):
        session = Session([{'lat': 'invalid', 'lon': '0'}])
        store = type('Store', (), {'async_save': AsyncMock()})()
        resolver = module.DestinationResolver(session, store, 'https://example.test/search', {})
        self.assertEqual((await resolver.resolve('Test'))['error'], 'address_lookup_unavailable')


if __name__ == '__main__':
    unittest.main()
