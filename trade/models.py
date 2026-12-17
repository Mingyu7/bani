from django.conf import settings
from django.db import models, transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver
from users.models import User
from .utils import product_image_upload_path
from PIL import Image, ImageOps
from django.core.files.base import ContentFile
import io

class Product(models.Model):
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    title = models.CharField(max_length=200)
    content = models.TextField()
    price = models.PositiveIntegerField()
    image = models.ImageField(upload_to=product_image_upload_path, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    views = models.PositiveIntegerField(default=0)
    wishlisted_by = models.ManyToManyField(settings.AUTH_USER_MODEL, related_name='wishlist', blank=True)

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        # 새로 올린 이미지만 처리 (수정·조회수 저장 때마다 다시 압축하고 새 파일을 만들던 문제 방지)
        old_image_name = None
        if self.image and not self.image._committed:
            if self.pk:  # 수정하면서 이미지를 바꾸는 경우: 저장 후 예전 파일 삭제
                old_image_name = Product.objects.filter(pk=self.pk).values_list('image', flat=True).first()
            img = Image.open(self.image)
            img = ImageOps.exif_transpose(img)  # Correct orientation
            # Resize image if it's too large
            if img.height > 1024 or img.width > 1024:
                output_size = (1024, 1024)
                img.thumbnail(output_size)

            # Save the image to a BytesIO object
            img_io = io.BytesIO()
            img_format = 'JPEG' if self.image.name.lower().endswith('jpg') or self.image.name.lower().endswith('jpeg') else 'PNG'
            img.save(img_io, format=img_format, quality=85, optimize=True)
            
            # Create a new Django file-like object
            new_image = ContentFile(img_io.getvalue(), name=self.image.name)
            self.image = new_image

        super().save(*args, **kwargs)
        if old_image_name and old_image_name != self.image.name:
            delete_file_after_commit(self.image.storage, old_image_name)


def delete_file_after_commit(storage, name):
    # DB 반영이 확정된 뒤에만 지운다 (롤백되면 파일이 남아 있어야 하므로)
    transaction.on_commit(lambda: storage.delete(name))


@receiver(post_delete, sender=Product)
def delete_product_image(sender, instance, **kwargs):
    # 상품 삭제(작성자 탈퇴로 인한 연쇄 삭제 포함) 시 이미지 파일도 삭제
    if instance.image:
        delete_file_after_commit(instance.image.storage, instance.image.name)
