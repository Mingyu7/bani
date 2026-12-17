# CLAUDE.md — Bani (바니) 프로젝트 가이드

대학생 대상 **캠퍼스 커뮤니티 올인원 플랫폼** (KDT 캡스톤, 2025). Django 모놀리식 + 서버 사이드 템플릿 렌더링,
실시간 1:1 채팅/알림만 Django Channels(WebSocket)로 처리한다.

> 기존 문서: `README.md`(소개·역할), `Bani_Project_Documentation.txt`(기능 명세),
> `memo.txt`(실행 메모 + **초기 설계안** DB 모델 — 현재 코드와 다름, 아래 "모델" 섹션이 실제 기준).

---

## 1. 30초 요약 (1년 만에 다시 볼 때)

- **진입점**: `bani_project/settings.py`, `bani_project/urls.py`(HTTP), `bani_project/asgi.py`(WebSocket).
- **서버는 Daphne(ASGI)** — `INSTALLED_APPS` 맨 앞의 `'daphne'` 덕분에 `python manage.py runserver`가 ASGI 서버로 뜬다. 그래서 runserver만으로 WebSocket도 동작.
- **사용자 모델은 커스텀** `users.User` (`AUTH_USER_MODEL = 'users.User'`). 화면에는 `username`이 아니라 **`nickname`** 을 쓴다.
- **채팅방은 "이름 문자열"이 곧 참여자 정보**: `trade_<id>-<id>` / `dating_<id>-<id>`. 참여자 FK가 없다 (§5 참조).
- **설정은 `.env`에서 읽는다** (`.env.example` 참고). `.env`가 없거나 `DJANGO_SECRET_KEY`가 비어 있으면 서버가 시작되지 않는다.
- **DB**: 기본은 로컬 SQLite(`db.sqlite3`, git 제외). `.env`에 `DB_ENGINE=mysql` + `DB_*`를 넣으면 MySQL(배포 당시 AWS RDS, EC2 Ubuntu).
- **테스트**: `python manage.py test` (message·users·board·trade·weather·news, 57개·약 2분 소요). core·mypage·meal_plans·dating은 테스트 없음.
- 외부 API 키는 서버의 `.env`에만 있다. 날씨도 브라우저가 아니라 서버(`/weather/api/`)가 대신 호출한다 (§7 참조).

---

## 2. 기술 스택

| 영역 | 내용 |
|---|---|
| 언어/프레임워크 | Python, Django 5.2.6 |
| 실시간 | `channels`, `daphne` (requirements에 버전 고정), `InMemoryChannelLayer` |
| 폼/UI | Django Templates, Bootstrap 5, Bootstrap Icons, `django-crispy-forms` + `crispy-bootstrap5` |
| 이미지 | Pillow (업로드 시 리사이즈), `pillow-heif` |
| 외부 API | Naver 검색 API(뉴스, 서버 측 `requests`), OpenWeatherMap(날씨, 서버 중계 `/weather/api/` 경유) |
| 설정 | `python-dotenv` — 루트 `.env`를 읽어 환경 변수로 로드 |
| 기타 | `django.contrib.humanize` |
| DB | SQLite(개발) / MySQL on AWS RDS(배포, `mysqlclient` 별도 설치 필요) |

뉴스는 **Naver 뉴스 검색 API**(`news/api.py`)를 쓴다 (예전 문서의 "News API"/newsapi.org 표기는 2026-12에 수정).

---

## 3. 실행 방법

```bash
py -3 -m venv venv && venv\Scripts\activate       # Windows (이 PC는 `python` 대신 `py` 런처 사용)
pip install -r requirements.txt
# (MySQL 쓸 때만) pip install mysqlclient
copy .env.example .env                             # 그 다음 .env 에 SECRET_KEY·API 키 입력
python -c "from django.core.management.utils import get_random_secret_key as g; print(g())"   # SECRET_KEY 생성
python manage.py migrate
python manage.py createsuperuser                   # username, email, nickname 입력 요구
python manage.py runserver                         # Daphne(ASGI)로 실행됨 → WebSocket 포함
```

관리 명령:
- `python manage.py prune_chat_rooms` — 7일 지난 `trade_*` 채팅방 삭제 (크론 등록은 코드에 없음, 수동/외부 스케줄러)
- `python manage.py check_pillow` — Pillow 설치 확인용 (trade 앱)
- `python manage.py collectstatic` — `static/` → `staticfiles/` (STATIC_ROOT). `staticfiles/`는 빌드 산출물이니 직접 수정 금지.

---

## 4. 앱 구조와 URL

루트 URL 설정: `bani_project/urls.py`. 모든 앱이 `app_name`을 갖고 있어 `{% url 'board:post_list' %}`처럼 네임스페이스로 참조.

| 앱 | URL prefix | 역할 | 모델 | 핵심 파일 |
|---|---|---|---|---|
| `core` | `/` | 메인 페이지, 공통 레이아웃(`base.html`, navbar, footer). 오늘 학식·날씨 4개 도시·랜덤 뉴스 1건·최신 글/상품 5개 | 없음 | `core/views.py`, `core/templates/core/base.html` |
| `users` | `/users/` (+ `/accounts/` Django 기본 auth URL) | 회원가입, 로그인/아웃, 아이디 중복확인(AJAX JSON), 비번 찾기/재설정, 프로필 수정 | `User` | `users/models.py`, `users/forms.py`, `users/views.py` |
| `board` | `/board/` | 게시판 CRUD + 댓글 CRUD. 조회수, 스태프 글은 자동 상단 고정 공지 | `Category`, `Post`, `Comment` | `board/views.py` (전부 CBV) |
| `trade` | `/trade/` | 중고거래 CRUD, 검색(제목)·정렬, 8개씩 페이지네이션, 찜, 판매자와 채팅 시작 | `Product` | `trade/models.py`(이미지 리사이즈), `trade/utils.py`(업로드 경로) |
| `message` | `/message/` + `ws/…` | 1:1 실시간 채팅, 채팅 목록/삭제, 전역 알림 | `ChatRoom`, `Message` | `consumers.py`, `routing.py`, `views.py` |
| `mypage` | `/mypage/` | 내 글·댓글·판매상품·찜 목록 모아보기 | 없음 | `mypage/views.py` |
| `meal_plans` | `/meal-plan/` | 주간 학식표(아산/영동 캠퍼스, 중식/석식). 스태프 전용 입력 페이지 `/meal-plan/admin/meal-plan/` | `DailyMeal` | `views.py`, `templatetags/meal_plan_tags.py` |
| `dating` | `/dating/` | POST 시 이성 사용자 1명을 랜덤 추천 → 프로필에서 `message:create_private_chat`으로 채팅 | 없음 (`User.gender` 사용) | `dating/views.py` |
| `news` | `/news/` | Naver 뉴스 검색 API 결과 21건 표시. `fetch_news()`는 core에서도 재사용(같은 캐시 공유). 성공 10분·실패 1분 캐시, 실패 시 화면엔 고정 문구만 | 없음 | `news/api.py` |
| `weather` | `/weather/`, `/weather/api/?city=` | 도시 목록(`CITIES`, core도 재사용)을 서버가 넘기고, `static/js/weather.js`가 서버 중계 API `/weather/api/`를 호출. 중계 API는 `CITIES`에 있는 도시만 허용하고 결과를 10분 캐시(LocMem) | 없음 | `weather/views.py`, `static/js/weather.js` |

### 템플릿/정적 파일
- 템플릿은 **앱별 `templates/<앱이름>/`** (`APP_DIRS=True`, 프로젝트 레벨 `DIRS` 없음).
- 레이아웃 상속: `core/base.html` ← `core/base_app.html`(`{% block app_content %}`) ← 대부분의 앱 페이지.
- 로그인 템플릿은 `users/templates/registration/login.html`.
- 전역 CSS/JS: `static/css/style.css`, `static/js/weather.js`.
- 업로드 파일: `media/` (`MEDIA_URL=/media/`, DEBUG일 때만 Django가 서빙).

---

## 5. 실시간 채팅 (Django Channels) 동작 방식

### 구성 요소
```
bani_project/asgi.py
  ProtocolTypeRouter
   ├─ "http"      → Django 일반 뷰
   └─ "websocket" → AuthMiddlewareStack(세션 쿠키로 scope["user"] 채움)
                     └─ URLRouter(message/routing.py)
                          ├─ ws/chat/<room_name>/   → ChatConsumer
                          └─ ws/notifications/      → NotificationConsumer
CHANNEL_LAYERS = InMemoryChannelLayer   (단일 프로세스 전용)
```
`asgi.py`는 `django.setup()`을 먼저 호출한 뒤 `message.routing`을 import 한다 — 순서를 바꾸면
`get_user_model()`에서 AppRegistryNotReady 에러가 난다.

### 방 이름 규칙 (가장 중요)
채팅방 = `ChatRoom.name` 문자열 하나. **참여자 정보가 이름에 인코딩**되어 있다.

| 출처 | 생성 위치 | 형식 |
|---|---|---|
| 중고거래 "채팅하기" | `trade/views.py: create_trade_chat` → `rooms.trade_room_name` | `trade_<큰 id>-<작은 id>` |
| 데이팅 "대화하기" | `message/views.py: create_private_chat` → `rooms.dating_room_name` | `dating_<작은 id>-<큰 id>` |

(두 규칙의 정렬 방향이 반대인 건 기존 DB 방 이름과의 호환 때문. 각 prefix 안에서는 일관되므로 같은 두 사람은 항상 같은 방.)
**방 이름 생성·해석·참여자 판별은 모두 `message/rooms.py` 한 곳에 있다** (`parse_room_name`, `is_participant`,
`other_participant_id`). 형식을 바꿀 때는 이 파일만 고치면 된다. 같은 id 두 개(자기 자신과 채팅)나 형식이 틀린 이름은 무효.

### 메시지 흐름
1. 사용자가 상품 상세/데이팅 페이지에서 채팅 버튼 → 위 함수가 방 이름 계산 → `/message/<room_name>/` 리다이렉트.
   이 시점엔 DB에 아무것도 생성되지 않는다.
   `room` 뷰는 참여자가 아니면 채팅 목록으로 돌려보낸다.
2. `message/room.html`의 JS가 `ws(s)://<host>/ws/chat/<room_name>/` 연결 (페이지가 https면 wss).
3. `ChatConsumer.connect`: 비로그인 또는 **방 참여자가 아니면 close** → `ChatRoom.objects.get_or_create(name=...)` (**방은 첫 WebSocket 접속 시 생성**)
   → 그룹 `chat_<room_name>`에 가입 → 최근 50개 메시지를 한 건씩 send.
4. 클라이언트가 `{"message": "..."}` 전송 → `receive`:
   - 공백 제거 후 빈 메시지·깨진 JSON은 무시, 최대 1000자로 자름
   - `Message` DB 저장
   - `group_send(chat_<room>, type="chat_message")` → 방에 접속한 모든 소켓이 `{"message", "nickname"}` 수신
   - 상대 id로 `group_send(notifications_<상대 id>, type="chat.notification")` — 문구: "<닉네임>님이 새 메시지를 보냈습니다."
5. 로그인한 모든 페이지의 `core/base.html`이 `ws(s)://<host>/ws/notifications/`에 상시 연결
   (`NotificationConsumer`, 그룹 `notifications_<내 id>`). 알림 수신 시 **`/message/` 경로가 아닐 때만** Bootstrap 토스트 표시.

### 알려진 한계 / 주의점
- **InMemoryChannelLayer**: 프로세스 하나에서만 동작. 워커를 여러 개 띄우거나 서버를 늘리면 `channels_redis`로 교체 필요.
- 닉네임·메시지는 사용자 입력이므로 JS에서 **`innerHTML` 금지, `textContent`/`innerText`로만** 화면에 넣는다 (room.html, base.html 토스트).
- 채팅 목록(`index`)은 DB에서 `name__contains=<id>`로 후보를 넓게 뽑은 뒤 `parse_room_name`으로 정확히 거른다.
- 히스토리는 메시지 하나당 send 1회로 보내고, 클라이언트는 `prepend` + CSS로 순서를 맞춘다.
- `message` 앱에는 `apps.py`가 없다 (`__init__.py`는 테스트 탐색을 위해 추가됨).
- 테스트: `python manage.py test message` — 방 이름 규칙, 뷰 권한, WebSocket 접속 거부/메시지 송수신/알림 (`message/tests.py`).
  WebSocket 테스트는 `WebsocketCommunicator`에 `scope['user']`를 직접 넣는 방식.

(2026-12: 참여자 권한 검사, 목록 필터 버그, `wss://` 대응, 닉네임 XSS를 수정했다.)

---

## 6. DB 모델 (실제 코드 기준)

```
users.User (AbstractUser 확장)
 ├─< board.Post.user            (related_name='posts')
 │     └─< board.Comment.post   (related_name='comments')
 ├─< board.Comment.user         (related_name='comments')
 │     └─< Comment.parent (self, related_name='replies')   # 대댓글 (UI에서 거의 안 씀)
 ├─< trade.Product.author       (related_name 없음 → user.product_set)
 ├─<>─ trade.Product.wishlisted_by  M:N (related_name='wishlist' → user.wishlist)
 └─< message.Message.sender     (related_name='sent_messages')
           message.Message.room >─ message.ChatRoom   (related_name='messages')
board.Category ─< board.Post.category (SET_NULL)   # 뷰/폼에서 category 지정 안 함 → 항상 NULL
meal_plans.DailyMeal   (독립)
```

| 모델 | 주요 필드 | 메모 |
|---|---|---|
| `users.User` | `email`(unique, 필수), `nickname`(unique), `gender`('M'/'F'), `region`, `rating`, `profile_image`(**CharField** — 실제 업로드 안 됨) | `groups`/`user_permissions`에 커스텀 related_name 지정됨. `REQUIRED_FIELDS=['email','nickname']` |
| `board.Post` | `title`, `content`, `created_at`, `views`, `is_pinned_notice` | `is_staff` 사용자가 쓰면 자동 공지. 목록 정렬: 공지 → 최신 |
| `board.Comment` | `post`, `user`, `parent`, `content` | |
| `trade.Product` | `title`, `content`, `price`, `image`, `views`, `created_at`, `updated_at`, `wishlisted_by` | `save()` 오버라이드: EXIF 회전 보정, 1024px 축소, JPEG/PNG 재저장(quality 85). 경로 `media/trade/images/YYYY/MM/DD/<uuid8>-<slug>.<ext>`. 새 업로드만 처리하며, 교체·삭제 시 예전 파일은 커밋 후 삭제(`post_delete`) |
| `message.ChatRoom` | `name`(unique), `created_at` | 참여자 FK 없음 — 이름 규칙 참조 |
| `message.Message` | `room`, `sender`, `content`, `timestamp` | `ordering=('timestamp',)`, 읽음 여부 필드 없음 |
| `meal_plans.DailyMeal` | `campus`(아산/영동), `meal_type`(중식/석식), `date`, `menu_text` | `unique_together(campus, meal_type, date)`. 메뉴는 `/`로 구분된 문자열 |

조회수 증가는 board/trade 모두 `core/mixins.py`의 `IncrementViewsMixin` (`UPDATE … views = views + 1` 한 쿼리, 모델 `save()`를 타지 않음).

### 마이그레이션 주의
- 마이그레이션 체인은 각 앱마다 일직선이다(board: 0001 → 0002_initial → 0003 → 0004). 예전 `map`, `market` 앱과
  `board/0002_category_…` 마이그레이션은 커밋 `2fb751a`(디자인 최종수정)에서 삭제됐다. 예전 사본 폴더(`../bani-main`)에는
  이것들이 남아 있어 충돌이 날 수 있으니, 그 폴더가 아니라 **이 clone에서 작업**할 것.

---

## 7. 보안/설정 주의 (배포 전 필수 점검)

**비밀값 관리 규칙**: 모든 비밀값은 루트 `.env`(git 제외)에만 둔다. 새 키를 추가할 때는
① `.env.example`에 빈 항목 추가 → ② `settings.py`에서 `env('이름')`으로 읽기 → ③ 코드에서는 `django.conf.settings.이름` 사용.
브라우저에서 쓰는 외부 API는 JS에 키를 넣지 말고 `weather_api`처럼 서버 중계 뷰를 만든다.

| `.env` 변수 | 용도 | 없을 때 |
|---|---|---|
| `DJANGO_SECRET_KEY` | 세션/CSRF 서명 | 서버 시작 실패 (ImproperlyConfigured) |
| `DJANGO_DEBUG` | `True`/`False` | 기본 `False` |
| `DJANGO_ALLOWED_HOSTS` | 쉼표 구분 | `localhost,127.0.0.1` |
| `DB_ENGINE`, `DB_NAME/USER/PASSWORD/HOST/PORT` | `mysql`이면 MySQL | SQLite |
| `NAVER_CLIENT_ID`, `NAVER_CLIENT_SECRET` | 뉴스 | 뉴스 목록 비고 에러 문구 표시 |
| `OPENWEATHER_API_KEY` | 날씨 중계 API | `/weather/api/`가 503 반환 |
| `EMAIL_BACKEND`, `EMAIL_HOST/PORT/HOST_USER/HOST_PASSWORD/USE_TLS`, `DEFAULT_FROM_EMAIL` | 비밀번호 재설정 메일 | 콘솔 출력(실제 발송 안 됨) |

과거 비밀값(SECRET_KEY, RDS 접속 정보, Naver·OpenWeatherMap 키)은 2026-12에 코드에서 제거했지만 **공개 git 이력에는 남아 있다**.
따라서 재발급하지 않은 옛 키는 노출된 것으로 간주한다 (§8).

그 외:
- 예전 배포 서버 IP는 이제 코드에 없다 → 배포 시 `.env`의 `DJANGO_ALLOWED_HOSTS`에 넣을 것.
- `staticfiles/`는 git에 없다 → 배포 서버에서 `python manage.py collectstatic` 필수. 업로드 이미지(`media/`)도 git으로 옮겨지지 않으니 서버 간 이동은 직접 복사.
- `TIME_ZONE = 'UTC'` — 학식 "오늘" 판단은 `date.today()`(서버 로컬 시간) 기준이라 서버 TZ에 따라 어긋날 수 있다. 한국 서비스라면 `'Asia/Seoul'` 권장.
- 비밀번호 찾기(`/users/find_password/`)는 Django 기본 토큰 방식: 이메일 입력 → 재설정 링크(`/users/reset/<uidb64>/<token>/`, 1회용·3일 만료) 메일 발송. 가입 여부는 노출하지 않는다. `EMAIL_BACKEND`를 비워 두면 메일이 **runserver 콘솔에 출력**되고, 실제 발송은 `.env`에 SMTP 설정. 테스트: `python manage.py test users`.
- `meal_replace` 템플릿 필터는 `mark_safe`를 쓴다 → 스태프 입력값이지만 XSS 여지.

---

## 8. Git 저장소

- 원격: `https://github.com/Mingyu7/bani.git` (**공개 저장소** — 로그인 없이 clone됨). 기본 브랜치 `main`, 커밋 73개,
  마지막 커밋 `43a93a1 news 디자인` (2025-12-08).
- 브랜치: `main` + 팀원별 `kgw`(김기원), `sik`(김승식), `min`(이민규). 세 브랜치 모두 main에 이미 머지됐고
  main보다 뒤처져 있다(앞선 커밋 0) → **main만 보면 된다.**
- 작업 흐름은 기능 브랜치 → main 머지(PR #6 등). 2025-11-11 로그인/회원가입 → 11-18 채팅·식단·뉴스 →
  11-19 "최종본" → 11-26 배포용 DB 설정 → 12월 모바일 대응·이미지 압축/회전.
- 채팅(`message`) 앱은 2025-11-18~19에 이민규가 작성.
- 작업 폴더: `C:\A_MyAll_Project\KDT\bani` (2026-12-16에 새로 clone). 옆의 `bani-main`은 git이 아닌 예전 사본이라
  참고용으로만 둔다. Windows에서 `core.autocrlf=true`라 작업 폴더는 CRLF, 저장소는 LF로 저장된다(정상).
- `staticfiles/`(collectstatic 결과물)와 `media/`(업로드 이미지)는 2026-12에 git 추적을 해제하고 `.gitignore`에 넣었다 (이력에는 남아 있음).
- **비밀값이 공개 이력에 남아 있다**: RDS 접속 정보(커밋 `a53fd93`에서는 주석이 아니라 실제 사용 중), Naver API 키,
  OpenWeatherMap 키. 파일에서 지워도 이력에 남으므로 **키와 DB 비밀번호를 재발급하는 것이 유일하게 확실한 대응**이다.

---

## 9. 작업 시 컨벤션

- 뷰: board/trade는 **CBV**(ListView/DetailView/CreateView…), 나머지는 FBV. 작성자 권한은 `core/mixins.py`의 `AuthorRequiredMixin` (작성자 필드가 `user`가 아니면 `author_field = 'author'`처럼 지정). 목록·상세에서 작성자를 보여주면 `select_related`로 N+1 방지.
- 사용자 참조는 `settings.AUTH_USER_MODEL` 또는 `get_user_model()` 사용 (일부 파일은 `from users.models import User` 직접 import — 혼재).
- UI 텍스트·주석·메시지는 한국어.
- 새 앱 추가 시: `INSTALLED_APPS` 등록 → `bani_project/urls.py`에 include → 앱 `urls.py`에 `app_name` 지정 → 템플릿은 `core/base_app.html` 상속.
- 테스트: `board`(글·댓글 작성자 권한, 스태프 공지), `trade`(상품 권한, 찜, 판매자 채팅), `weather`(중계 API — `requests.get`을 mock, 실제 호출 없음), `news`(캐시·장애 시 메인 정상), board 쿼리 수 고정(N+1 회귀 방지)도 있다. 전체 실행은 `python manage.py test`.
- 새 WebSocket 엔드포인트: consumer 작성 → `message/routing.py`의 `websocket_urlpatterns`에 추가 (asgi.py는 이 리스트만 참조).
