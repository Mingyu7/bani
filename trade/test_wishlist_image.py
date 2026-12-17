import io
import os
import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from .models import Product

User = get_user_model()
MEDIA = tempfile.mkdtemp()


def jpeg(name='a.jpg', size=(50, 50)):
    buf = io.BytesIO()
    Image.new('RGB', size, 'red').save(buf, 'JPEG')
    return SimpleUploadedFile(name, buf.getvalue(), 'image/jpeg')


def files_on_disk():
    return sum(len(fs) for _, _, fs in os.walk(MEDIA))


@override_settings(MEDIA_ROOT=MEDIA)
class WishlistPostOnlyTests(TestCase):
    def setUp(self):
        self.seller = User.objects.create_user(username='seller', password='pw', email='s@x.com', nickname='판매자')
        self.buyer = User.objects.create_user(username='buyer', password='pw', email='b@x.com', nickname='구매자')
        self.product = Product.objects.create(author=self.seller, title='자전거', content='x', price=1)
        self.url = reverse('trade:toggle_wishlist', args=[self.product.pk])
        self.client.force_login(self.buyer)

    def test_get_does_not_toggle(self):
        self.assertEqual(self.client.get(self.url).status_code, 405)
        self.assertFalse(self.product.wishlisted_by.exists())

    def test_post_toggles(self):
        self.client.post(self.url)
        self.assertIn(self.buyer, self.product.wishlisted_by.all())
        self.client.post(self.url)
        self.assertNotIn(self.buyer, self.product.wishlisted_by.all())

    def test_detail_page_uses_post_form(self):
        res = self.client.get(reverse('trade:product_detail', args=[self.product.pk]))
        self.assertContains(res, f'<form method="post" action="{self.url}">', html=False)


@override_settings(MEDIA_ROOT=MEDIA)
class ProductImageEditTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        shutil.rmtree(MEDIA, ignore_errors=True)
        self.seller = User.objects.create_user(username='seller', password='pw', email='s@x.com', nickname='판매자')
        self.client.force_login(self.seller)
        self.client.post(reverse('trade:product_create'),
                         {'title': '자전거', 'content': 'x', 'price': 1, 'image': jpeg(size=(2000, 1000))})
        self.product = Product.objects.get()
        self.edit_url = reverse('trade:product_update', args=[self.product.pk])

    def test_new_upload_is_resized(self):
        self.assertEqual(files_on_disk(), 1)
        with Image.open(self.product.image.path) as img:
            self.assertEqual(img.size, (1024, 512))

    def test_edit_without_image_keeps_same_file(self):
        before = self.product.image.name
        res = self.client.post(self.edit_url, {'title': '새 제목', 'content': 'x', 'price': 2})
        self.assertEqual(res.status_code, 302)
        self.product.refresh_from_db()
        self.assertEqual((self.product.title, self.product.image.name), ('새 제목', before))
        self.assertEqual(files_on_disk(), 1)

    def test_detail_views_do_not_touch_image(self):
        before = self.product.image.name
        for _ in range(3):
            self.client.get(reverse('trade:product_detail', args=[self.product.pk]))
        self.product.refresh_from_db()
        self.assertEqual((self.product.views, self.product.image.name), (3, before))
        self.assertEqual(files_on_disk(), 1)

    def test_edit_with_new_image_replaces_it(self):
        before = self.product.image.name
        self.client.post(self.edit_url, {'title': '자전거', 'content': 'x', 'price': 1, 'image': jpeg('b.jpg')})
        self.product.refresh_from_db()
        self.assertNotEqual(self.product.image.name, before)
        self.assertTrue(self.product.image.name.endswith('-b.jpg'))

    def test_replacing_image_deletes_old_file(self):
        old_path = self.product.image.path
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(self.edit_url, {'title': '자전거', 'content': 'x', 'price': 1, 'image': jpeg('b.jpg')})
        self.assertFalse(os.path.exists(old_path))
        self.assertEqual(files_on_disk(), 1)

    def test_deleting_product_deletes_image(self):
        path = self.product.image.path
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse('trade:product_delete', args=[self.product.pk]))
        self.assertFalse(Product.objects.exists())
        self.assertFalse(os.path.exists(path))

    def test_deleting_author_deletes_product_images(self):
        path = self.product.image.path
        with self.captureOnCommitCallbacks(execute=True):
            self.seller.delete()
        self.assertFalse(os.path.exists(path))

    def test_file_kept_if_delete_is_rolled_back(self):
        from django.db import transaction
        path = self.product.image.path
        with self.captureOnCommitCallbacks(execute=True):
            with self.assertRaises(RuntimeError), transaction.atomic():
                self.product.delete()
                raise RuntimeError('롤백')
        self.assertTrue(os.path.exists(path))
