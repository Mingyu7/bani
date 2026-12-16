"""
채팅방 이름 규칙을 한 곳에서 처리한다.

방 이름 형식: "<prefix>_<user_id>-<user_id>"
  - trade_<큰 id>-<작은 id>   (trade.views.create_trade_chat)
  - dating_<작은 id>-<큰 id>  (message.views.create_private_chat)
기존 DB의 방 이름과 호환되도록 두 id의 순서는 따지지 않는다.
"""
import re

ROOM_PREFIXES = ('trade', 'dating')
ROOM_NAME_RE = re.compile(r'^(?P<prefix>trade|dating)_(?P<a>\d+)-(?P<b>\d+)$')


def parse_room_name(name):
    """방 이름을 (prefix, {user_id, user_id})로 해석한다. 형식이 틀리거나 같은 id 두 개면 None."""
    match = ROOM_NAME_RE.match(name or '')
    if not match:
        return None
    a, b = int(match['a']), int(match['b'])
    if a == b:
        return None
    return match['prefix'], {a, b}


def is_participant(name, user_id):
    parsed = parse_room_name(name)
    return parsed is not None and user_id in parsed[1]


def other_participant_id(name, user_id):
    """방 참여자 중 user_id가 아닌 쪽의 id. 참여자가 아니면 None."""
    parsed = parse_room_name(name)
    if parsed is None or user_id not in parsed[1]:
        return None
    (other,) = parsed[1] - {user_id}
    return other


def trade_room_name(user_id_1, user_id_2):
    high, low = max(user_id_1, user_id_2), min(user_id_1, user_id_2)
    return f'trade_{high}-{low}'


def dating_room_name(user_id_1, user_id_2):
    low, high = min(user_id_1, user_id_2), max(user_id_1, user_id_2)
    return f'dating_{low}-{high}'
