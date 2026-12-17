from unittest import mock

import requests
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

URL = reverse('weather:weather_api')
SEOUL_OK = {'cod': 200, 'name': 'Seoul', 'main': {'temp': 3.2}}


def fake_response(data):
    return mock.Mock(json=mock.Mock(return_value=data))


@override_settings(OPENWEATHER_API_KEY='test-key')
@mock.patch('weather.views.requests.get')
class WeatherApiTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_unknown_city_rejected_without_calling_api(self, get):
        res = self.client.get(URL, {'city': 'Tokyo'})
        self.assertEqual(res.status_code, 400)
        get.assert_not_called()

    @override_settings(OPENWEATHER_API_KEY='')
    def test_missing_key_returns_503(self, get):
        self.assertEqual(self.client.get(URL, {'city': 'Seoul'}).status_code, 503)
        get.assert_not_called()

    def test_success_is_cached_and_key_stays_on_server(self, get):
        get.return_value = fake_response(SEOUL_OK)
        for _ in range(2):
            res = self.client.get(URL, {'city': 'Seoul'})
            self.assertEqual(res.json(), SEOUL_OK)
        get.assert_called_once()
        self.assertEqual(get.call_args.kwargs['params']['appid'], 'test-key')
        self.assertNotIn('test-key', res.content.decode())

    def test_network_error_returns_502(self, get):
        get.side_effect = requests.exceptions.Timeout
        self.assertEqual(self.client.get(URL, {'city': 'Seoul'}).status_code, 502)

    def test_api_error_is_not_cached(self, get):
        get.return_value = fake_response({'cod': 401, 'message': 'Invalid API key'})
        self.client.get(URL, {'city': 'Seoul'})
        get.return_value = fake_response(SEOUL_OK)
        self.assertEqual(self.client.get(URL, {'city': 'Seoul'}).json(), SEOUL_OK)
        self.assertEqual(get.call_count, 2)

    def test_post_not_allowed(self, get):
        self.assertEqual(self.client.post(URL, {'city': 'Seoul'}).status_code, 405)
