from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
from django.contrib.auth import get_user_model
from django.db.models import Q
from django.contrib import messages
from .models import ChatRoom
from .rooms import parse_room_name, is_participant, dating_room_name

User = get_user_model()

ROOM_TITLE_PREFIX = {'trade': '[중고거래]', 'dating': '[데이팅]'}


@login_required
def index(request):
    user = request.user
    # 1차로 DB에서 후보를 좁힌 뒤(문자열 포함 검색이라 느슨함),
    # parse_room_name 으로 정확히 내가 참여자인 방만 남긴다.
    candidates = ChatRoom.objects.filter(
        Q(name__startswith='trade_') | Q(name__startswith='dating_'),
        name__contains=str(user.id),
    )

    my_rooms = []
    for room in candidates:
        parsed = parse_room_name(room.name)
        if parsed and user.id in parsed[1]:
            prefix, ids = parsed
            (other_id,) = ids - {user.id}
            my_rooms.append((room, prefix, other_id))

    other_users = User.objects.in_bulk([other_id for _, _, other_id in my_rooms])

    user_chats = []
    for room, prefix, other_id in my_rooms:
        other_user = other_users.get(other_id)
        if other_user is None:  # 탈퇴한 사용자
            continue
        user_chats.append({
            'room': room,
            'other_user': other_user,
            'chat_title': f"{ROOM_TITLE_PREFIX[prefix]} {other_user.nickname}님과의 대화",
        })

    return render(request, 'message/index.html', {'user_chats': user_chats})


@login_required
def room(request, room_name):
    if not is_participant(room_name, request.user.id):
        messages.error(request, '참여하지 않은 채팅방에는 들어갈 수 없습니다.')
        return redirect('message:index')

    return render(request, 'message/room.html', {
        'room_name': room_name,
        'nickname': request.user.nickname
    })


@login_required
def create_private_chat(request, username):
    other_user = get_object_or_404(User, username=username)
    if other_user == request.user:
        messages.error(request, '자기 자신과는 채팅할 수 없습니다.')
        return redirect('dating:dating_page')

    return redirect('message:room', room_name=dating_room_name(request.user.id, other_user.id))


@require_POST
@login_required
def delete_chat_room(request, room_id):
    room = get_object_or_404(ChatRoom, id=room_id)

    if not is_participant(room.name, request.user.id):
        messages.error(request, '채팅방을 삭제할 권한이 없습니다.')
        return redirect('message:index')

    room.delete()
    messages.success(request, f'"{room.name}" 채팅방이 삭제되었습니다.')
    return redirect('message:index')
