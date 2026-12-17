from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from message.rooms import trade_room_name
from .models import Product

User = get_user_model()


def make_user(username):
    return User.objects.create_user(
        username=username, password='pw-1234!', email=f'{username}@example.com', nickname=f'nick_{username}',
    )


class ProductPermissionTests(TestCase):
    # 이미지 없이 만든 상품으로 권한만 검사한다 (수정 폼은 이미지 필수라 403 여부만 확인)
    def setUp(self):
        self.author = make_user('seller')
        self.other = make_user('buyer')
        self.product = Product.objects.create(author=self.author, title='자전거', content='팝니다', price=10000)
        self.edit_url = reverse('trade:product_update', args=[self.product.pk])
        self.delete_url = reverse('trade:product_delete', args=[self.product.pk])

    def test_anonymous_redirected_to_login(self):
        for url in (reverse('trade:product_create'), self.edit_url, self.delete_url):
            res = self.client.post(url)
            self.assertEqual(res.status_code, 302)
            self.assertIn('/login/', res.url)
        self.assertTrue(Product.objects.filter(pk=self.product.pk).exists())

    def test_other_user_cannot_edit_or_delete(self):
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(self.edit_url).status_code, 403)
        self.assertEqual(self.client.post(self.edit_url, {'title': '해킹', 'content': 'x', 'price': 1}).status_code, 403)
        self.assertEqual(self.client.post(self.delete_url).status_code, 403)
        self.product.refresh_from_db()
        self.assertEqual(self.product.title, '자전거')

    def test_author_can_open_edit_and_delete(self):
        self.client.force_login(self.author)
        self.assertEqual(self.client.get(self.edit_url).status_code, 200)
        self.client.post(self.delete_url)
        self.assertFalse(Product.objects.filter(pk=self.product.pk).exists())


class WishlistAndChatTests(TestCase):
    def setUp(self):
        self.author = make_user('seller')
        self.other = make_user('buyer')
        self.product = Product.objects.create(author=self.author, title='자전거', content='팝니다', price=10000)

    def test_wishlist_toggles(self):
        url = reverse('trade:toggle_wishlist', args=[self.product.pk])
        self.client.force_login(self.other)
        self.client.post(url)
        self.assertIn(self.other, self.product.wishlisted_by.all())
        self.client.post(url)
        self.assertNotIn(self.other, self.product.wishlisted_by.all())

    def test_chat_with_seller_goes_to_trade_room(self):
        self.client.force_login(self.other)
        res = self.client.get(reverse('trade:create_trade_chat', args=['seller']))
        self.assertRedirects(res, reverse('message:room', args=[trade_room_name(self.other.id, self.author.id)]),
                             fetch_redirect_response=False)

    def test_cannot_chat_with_self(self):
        self.client.force_login(self.author)
        res = self.client.get(reverse('trade:create_trade_chat', args=['seller']))
        self.assertRedirects(res, reverse('trade:product_list'), fetch_redirect_response=False)
