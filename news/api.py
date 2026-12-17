import logging

import requests
from django.conf import settings
from django.core.cache import cache

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 3
CACHE_SECONDS = 600  # 성공: 10분
FAILURE_CACHE_SECONDS = 60  # 실패: 1분 뒤 재시도

def fetch_news(query='뉴스', page_size=20):
    """
    Naver News API를 호출하여 뉴스를 가져오는 공통 함수
    :param query: 검색할 쿼리
    :param page_size: 가져올 기사 수
    :return: (기사 리스트, 에러 메시지) 튜플
    """
    client_id = settings.NAVER_CLIENT_ID
    client_secret = settings.NAVER_CLIENT_SECRET
    if not client_id or not client_secret:
        return [], "NAVER_CLIENT_ID / NAVER_CLIENT_SECRET 환경 변수가 설정되지 않았습니다."
    url = "https://openapi.naver.com/v1/search/news.json"
    
    headers = {
        "X-Naver-Client-Id": client_id,
        "X-Naver-Client-Secret": client_secret,
    }
    
    params = {
        'query': query,
        'display': page_size,
        'sort': 'sim',
    }
    
    # 메인 페이지가 요청마다 외부 API를 기다리지 않도록 결과를 캐시한다.
    # 실패도 짧게 캐시해서, API 장애 중에 모든 요청이 타임아웃까지 기다리는 일을 막는다.
    cache_key = f'news:{query}:{page_size}'
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    try:
        response = requests.get(url, headers=headers, params=params, timeout=TIMEOUT_SECONDS)
        response.raise_for_status()
        result = (response.json().get('items', []), None)
        cache.set(cache_key, result, CACHE_SECONDS)
    except (requests.exceptions.RequestException, ValueError):
        # 예외 원문(URL·응답 등)은 로그에만 남기고 화면에는 고정 문구만 보여준다
        logger.exception('Naver 뉴스 API 호출 실패 (query=%s)', query)
        result = ([], '뉴스를 불러오지 못했습니다. 잠시 후 다시 시도해주세요.')
        cache.set(cache_key, result, FAILURE_CACHE_SECONDS)
    return result
