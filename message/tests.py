from asgiref.sync import async_to_sync
from channels.routing import URLRouter
from channels.testing import WebsocketCommunicator
from django.contrib.auth import get_user_model
from django.test import TestCase, TransactionTestCase
from django.urls import reverse

from .models import ChatRoom, Message
from .rooms import (
    parse_room_name, is_participant, other_participant_id,
    trade_room_name, dating_room_name,
)
from .routing import websocket_urlpatterns

User = get_user_model()


def make_user(username):
    return User.objects.create_user(
        username=username, password='pw-1234!', email=f'{username}@example.com', nickname=f'nick_{username}',
    )


class RoomNameTests(TestCase):
    def test_parse_valid(self):
        self.assertEqual(parse_room_name('trade_12-3'), ('trade', {12, 3}))
        self.assertEqual(parse_room_name('dating_3-12'), ('dating', {3, 12}))

    def test_parse_invalid(self):
        for name in ['', 'trade_1', 'trade_1-1', 'other_1-2', 'trade_1-2-3', 'trade_a-b', 'trade_1-2x']:
            self.assertIsNone(parse_room_name(name), name)

    def test_participant_is_exact_id_match(self):
        # 예전 버그: name__contains='-1' 이 'trade_5-12' 에도 매칭됨
        self.assertFalse(is_participant('trade_5-12', 1))
        self.assertFalse(is_participant('trade_5-12', 2))
        self.assertTrue(is_participant('trade_5-12', 12))

    def test_other_participant(self):
        self.assertEqual(other_participant_id('dating_3-12', 3), 12)
        self.assertIsNone(other_participant_id('dating_3-12', 4))

    def test_name_builders_keep_legacy_order(self):
        self.assertEqual(trade_room_name(3, 12), 'trade_12-3')
        self.assertEqual(dating_room_name(12, 3), 'dating_3-12')


class ChatViewTests(TestCase):
    def setUp(self):
        self.u1 = make_user('alice')
        self.u2 = make_user('bob')
        self.outsider = make_user('mallory')
        self.room_name = dating_room_name(self.u1.id, self.u2.id)
        self.room = ChatRoom.objects.create(name=self.room_name)

    def test_participant_can_open_room(self):
        self.client.force_login(self.u1)
        response = self.client.get(reverse('message:room', args=[self.room_name]))
        self.assertEqual(response.status_code, 200)

    def test_outsider_cannot_open_room(self):
        self.client.force_login(self.outsider)
        response = self.client.get(reverse('message:room', args=[self.room_name]))
        self.assertRedirects(response, reverse('message:index'), fetch_redirect_response=False)

    def test_outsider_cannot_delete_room(self):
        self.client.force_login(self.outsider)
        self.client.post(reverse('message:delete_chat_room', args=[self.room.id]))
        self.assertTrue(ChatRoom.objects.filter(id=self.room.id).exists())

    def test_participant_can_delete_room(self):
        self.client.force_login(self.u2)
        self.client.post(reverse('message:delete_chat_room', args=[self.room.id]))
        self.assertFalse(ChatRoom.objects.filter(id=self.room.id).exists())

    def test_index_lists_only_own_rooms(self):
        # 다른 사람들의 방인데 이름에 '-<내 id>' 가 문자열로 포함되게 만든다.
        # 예) 내 id=1 → 'trade_3-12' (예전 코드는 name__contains='-1' 로 이 방을 내 방으로 오인)
        ChatRoom.objects.create(name=f'trade_{self.outsider.id}-{self.u1.id}{self.u2.id}')
        ChatRoom.objects.create(name=f'dating_{self.outsider.id}-{self.u1.id}{self.outsider.id}')
        self.client.force_login(self.u1)
        response = self.client.get(reverse('message:index'))
        names = [chat['room'].name for chat in response.context['user_chats']]
        self.assertEqual(names, [self.room_name])

    def test_cannot_chat_with_self(self):
        self.client.force_login(self.u1)
        self.client.get(reverse('message:create_private_chat', args=[self.u1.username]))
        self.client.get(reverse('trade:create_trade_chat', args=[self.u1.username]))
        self.assertFalse(ChatRoom.objects.filter(name__endswith=f'{self.u1.id}-{self.u1.id}').exists())

    def test_create_chat_unknown_user_404(self):
        self.client.force_login(self.u1)
        response = self.client.get(reverse('message:create_private_chat', args=['nobody']))
        self.assertEqual(response.status_code, 404)


class ChatConsumerTests(TransactionTestCase):
    def setUp(self):
        self.u1 = make_user('alice')
        self.u2 = make_user('bob')
        self.outsider = make_user('mallory')
        self.room_name = trade_room_name(self.u1.id, self.u2.id)
        self.app = URLRouter(websocket_urlpatterns)

    def communicator(self, user, room_name=None):
        comm = WebsocketCommunicator(self.app, f'/ws/chat/{room_name or self.room_name}/')
        comm.scope['user'] = user
        return comm

    def test_outsider_is_rejected(self):
        async def run():
            comm = self.communicator(self.outsider)
            connected, _ = await comm.connect()
            self.assertFalse(connected)
        async_to_sync(run)()
        self.assertFalse(ChatRoom.objects.filter(name=self.room_name).exists())

    def test_invalid_room_name_is_rejected(self):
        async def run():
            comm = self.communicator(self.u1, room_name=f'trade_{self.u1.id}-{self.u1.id}')
            connected, _ = await comm.connect()
            self.assertFalse(connected)
        async_to_sync(run)()

    def test_participants_exchange_messages_and_get_notified(self):
        async def run():
            alice = self.communicator(self.u1)
            bob = self.communicator(self.u2)
            bob_notify = WebsocketCommunicator(self.app, '/ws/notifications/')
            bob_notify.scope['user'] = self.u2
            self.assertTrue((await alice.connect())[0])
            self.assertTrue((await bob.connect())[0])
            self.assertTrue((await bob_notify.connect())[0])

            await alice.send_json_to({'message': '  안녕  '})
            self.assertEqual(await bob.receive_json_from(), {'message': '안녕', 'nickname': 'nick_alice'})
            self.assertEqual(await alice.receive_json_from(), {'message': '안녕', 'nickname': 'nick_alice'})
            self.assertEqual(await bob_notify.receive_json_from(), {
                'type': 'chat_notification', 'message': 'nick_alice님이 새 메시지를 보냈습니다.',
            })
            await bob_notify.disconnect()

            # 빈 메시지와 깨진 JSON 은 무시된다
            await alice.send_json_to({'message': '   '})
            await alice.send_to(text_data='not json')
            self.assertTrue(await bob.receive_nothing())

            await alice.disconnect()
            await bob.disconnect()
        async_to_sync(run)()
        self.assertEqual(list(Message.objects.values_list('content', flat=True)), ['안녕'])
