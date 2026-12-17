"""board·trade 가 함께 쓰는 뷰 공통 기능."""
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.db.models import F


class AuthorRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    """작성자 본인만 접근 허용. 비로그인 → 로그인 페이지, 다른 사용자 → 403.

    모델마다 작성자 필드 이름이 달라서(Post.user, Product.author) author_field 로 지정한다.
    """
    author_field = 'user'

    def test_func(self):
        # <필드>_id 로 비교해서 작성자 User 를 추가로 조회하지 않는다
        return getattr(self.get_object(), f'{self.author_field}_id') == self.request.user.pk


class IncrementViewsMixin:
    """상세 페이지를 열 때마다 조회수 +1.

    UPDATE ... SET views = views + 1 한 번으로 처리한다 (동시 요청에도 누락 없음).
    예전 방식(save(update_fields) → refresh_from_db)은 쿼리가 2개 더 들고 모델 save() 로직까지 탔다.
    """
    def get_object(self, queryset=None):
        obj = super().get_object(queryset)
        type(obj).objects.filter(pk=obj.pk).update(views=F('views') + 1)
        obj.views += 1  # 화면 표시용. DB 값은 위 UPDATE 가 정확히 반영한다
        return obj
