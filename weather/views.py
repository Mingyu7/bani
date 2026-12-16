import requests
from django.conf import settings
from django.core.cache import cache
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET

# (영문 도시명 = OpenWeatherMap 조회 키, 한글 표시명). core 메인 페이지도 이 목록을 사용한다.
CITIES = [
    ('Seoul', '서울특별시'), ('Busan', '부산'), ('Daegu', '대구'), ('Incheon', '인천'),
    ('Gwangju', '광주'), ('Daejeon', '대전'), ('Ulsan', '울산'), ('Jeju', '제주'),
    ('Suwon', '수원'), ('Chuncheon', '춘천'), ('Cheongju', '청주'), ('Cheonan', '천안'),
    ('Jeonju', '전주'), ('Mokpo', '목포'), ('Pohang', '포항'), ('Changwon', '창원')
]
ALLOWED_CITIES = {city_en for city_en, _ in CITIES}

OPENWEATHER_URL = 'https://api.openweathermap.org/data/2.5/weather'
CACHE_SECONDS = 600  # 같은 도시는 10분 동안 캐시 → 외부 API 호출 횟수 절약


def weather_page(request):
    context = {'cities': CITIES}
    return render(request, 'weather/weather_page.html', context)


@require_GET
def weather_api(request):
    """
    브라우저 대신 서버가 OpenWeatherMap을 호출하는 중계 API.
    API 키가 브라우저(static JS)에 노출되지 않도록 하기 위함이다.
    GET /weather/api/?city=Seoul → OpenWeatherMap 응답 JSON을 그대로 반환.
    """
    city = request.GET.get('city', '')
    if city not in ALLOWED_CITIES:
        return JsonResponse({'cod': 400, 'message': '지원하지 않는 도시입니다.'}, status=400)

    api_key = settings.OPENWEATHER_API_KEY
    if not api_key:
        return JsonResponse({'cod': 503, 'message': '날씨 API 키가 설정되지 않았습니다.'}, status=503)

    cache_key = f'weather:{city}'
    data = cache.get(cache_key)
    if data is None:
        try:
            response = requests.get(
                OPENWEATHER_URL,
                params={'q': city, 'appid': api_key, 'units': 'metric', 'lang': 'kr'},
                timeout=5,
            )
            data = response.json()
        except (requests.exceptions.RequestException, ValueError):
            return JsonResponse({'cod': 502, 'message': '날씨 정보를 가져올 수 없습니다.'}, status=502)
        if data.get('cod') == 200:
            cache.set(cache_key, data, CACHE_SECONDS)

    return JsonResponse(data)
