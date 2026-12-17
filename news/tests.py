from unittest import mock

import requests
from django.core.cache import cache
from django.test import TestCase, override_settings

from .api import fetch_news

ITEMS = {'items': [{'title': '기사', 'link': 'https://example.com', 'description': 'x'}]}


@override_settings(NAVER_CLIENT_ID='id', NAVER_CLIENT_SECRET='secret')
@mock.patch('news.api.requests.get')
class FetchNewsTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_success_is_cached(self, get):
        get.return_value = mock.Mock(json=mock.Mock(return_value=ITEMS))
        for _ in range(3):
            self.assertEqual(fetch_news(page_size=21), (ITEMS['items'], None))
        get.assert_called_once()

    def test_failure_is_cached_briefly_and_hides_details(self, get):
        get.side_effect = requests.exceptions.ConnectTimeout('secret-url?query=...')
        with self.assertLogs('news.api', 'ERROR'):
            articles, error = fetch_news(page_size=21)
        self.assertEqual(articles, [])
        self.assertNotIn('secret-url', error)
        fetch_news(page_size=21)  # 장애 중 다음 요청은 API 를 다시 기다리지 않는다
        get.assert_called_once()

    def test_main_and_news_page_share_one_api_call(self, get):
        get.return_value = mock.Mock(json=mock.Mock(return_value=ITEMS))
        self.client.get('/')
        self.client.get('/news/')
        get.assert_called_once()

    def test_main_page_still_renders_when_api_down(self, get):
        get.side_effect = requests.exceptions.ConnectionError
        with self.assertLogs('news.api', 'ERROR'):
            self.assertEqual(self.client.get('/').status_code, 200)
