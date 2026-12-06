"""Run in the derived HA image; these tests never send login credentials."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch
try:
    from apyhiveapi.api.hive_api import HiveApi
except ModuleNotFoundError as exc:
    if exc.name != 'apyhiveapi':
        raise
    HiveApi = None


@unittest.skipIf(HiveApi is None, 'Hive dependency tests require the Home Assistant image')
class HiveLoginBackportTests(unittest.TestCase):
    def test_public_login_configuration_quote_formats(self):
        for quote in ("'", '"'):
            # HiveAuthAsync.async_init uses the synchronous HiveApi parser in
            # an executor, not the unused HiveApiAsync.getLoginInfo helper.
            for cls in (HiveApi,):
                with self.subTest(quote=quote, api=cls.__name__):
                    html = '<script>' + ',\n'.join(
                        f'window.{key} = {quote}{value}{quote}' for key,value in (
                            ('HiveSSOPoolId','eu-west-1_test'),
                            ('HiveSSOCognitoClientId','private-client'),
                            ('HiveSSOPublicCognitoClientId','public-client'),
                            ('HiveSSOState','%%STATE%%'))) + '</script>'
                    response = SimpleNamespace(content=html.encode(),status_code=200)
                    with patch('requests.get',return_value=response):
                        result = cls(websession=object()).getLoginInfo()
                    self.assertEqual(result,{'UPID':'eu-west-1_test',
                                             'CLIID':'public-client','REGION':'eu-west-1_test'})


@unittest.skipIf(HiveApi is None, 'Hive dependency tests require the Home Assistant image')
class HiveAuthParserTests(unittest.IsolatedAsyncioTestCase):
    async def test_actual_authentication_uses_the_fixed_parser(self):
        from apyhiveapi import Auth
        auth = Auth(username='test-not-used', password='not-a-real-password')
        self.assertIsInstance(auth.api, HiveApi)


if __name__ == '__main__': unittest.main()
