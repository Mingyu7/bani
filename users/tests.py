import re

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase
from django.urls import reverse

User = get_user_model()
NEW_PW = 'new-Passw0rd!x'


class PasswordResetTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='alice', password='old-Passw0rd!', email='alice@example.com', nickname='앨리스',
        )

    def request_reset(self, email):
        return self.client.post(reverse('users:find_password'), {'email': email})

    def reset_link(self):
        return re.search(r'https?://[^/\s]+(/users/reset/\S+)', mail.outbox[-1].body).group(1)

    def test_link_resets_password_once(self):
        res = self.request_reset('alice@example.com')
        self.assertRedirects(res, reverse('users:login'))
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['alice@example.com'])

        link = self.reset_link()
        res = self.client.get(link, follow=True)  # 토큰 URL → set-password URL 로 리다이렉트
        self.assertTrue(res.context['validlink'])
        res = self.client.post(res.redirect_chain[-1][0], {'new_password1': NEW_PW, 'new_password2': NEW_PW})
        self.assertRedirects(res, reverse('users:login'))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(NEW_PW))

        # 같은 링크는 다시 쓸 수 없다
        self.client.logout()
        res = self.client.get(link, follow=True)
        self.assertFalse(res.context['validlink'])

    def test_unknown_email_sends_nothing_but_looks_the_same(self):
        res = self.request_reset('nobody@example.com')
        self.assertRedirects(res, reverse('users:login'), fetch_redirect_response=False)
        self.assertEqual(len(mail.outbox), 0)
        res = self.client.get(reverse('users:login'))
        self.assertContains(res, '재설정 링크를 보냈습니다')

    def test_forged_token_rejected(self):
        res = self.client.get(reverse('users:reset_password_confirm', args=['MQ', 'bad-token']))
        self.assertFalse(res.context['validlink'])
        self.assertContains(res, '링크가 만료되었거나')

    def test_username_and_email_alone_cannot_change_password(self):
        # 예전 방식: 아이디+이메일 입력만으로 새 비밀번호 화면에 들어갈 수 있었음
        self.client.post(reverse('users:find_password'), {'username': 'alice', 'email': 'alice@example.com'})
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('old-Passw0rd!'))
