from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from .models import Comment, Post

User = get_user_model()


def make_user(username, **extra):
    return User.objects.create_user(
        username=username, password='pw-1234!', email=f'{username}@example.com', nickname=f'nick_{username}', **extra,
    )


class PostPermissionTests(TestCase):
    def setUp(self):
        self.author = make_user('author')
        self.other = make_user('other')
        self.post = Post.objects.create(user=self.author, title='원래 제목', content='본문')
        self.edit_url = reverse('board:post_update', args=[self.post.pk])
        self.delete_url = reverse('board:post_delete', args=[self.post.pk])

    def test_anonymous_redirected_to_login(self):
        for url in (reverse('board:post_create'), self.edit_url, self.delete_url):
            res = self.client.post(url, {'title': 'x', 'content': 'x'})
            self.assertEqual(res.status_code, 302)
            self.assertIn('/login/', res.url)
        self.assertTrue(Post.objects.filter(pk=self.post.pk, title='원래 제목').exists())

    def test_other_user_cannot_edit_or_delete(self):
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(self.edit_url, {'title': '해킹', 'content': 'x'}).status_code, 403)
        self.assertEqual(self.client.post(self.delete_url).status_code, 403)
        self.post.refresh_from_db()
        self.assertEqual(self.post.title, '원래 제목')

    def test_author_can_edit_and_delete(self):
        self.client.force_login(self.author)
        self.client.post(self.edit_url, {'title': '새 제목', 'content': '본문'})
        self.post.refresh_from_db()
        self.assertEqual(self.post.title, '새 제목')
        self.client.post(self.delete_url)
        self.assertFalse(Post.objects.filter(pk=self.post.pk).exists())

    def test_create_sets_author_and_staff_post_is_notice(self):
        self.client.force_login(self.other)
        self.client.post(reverse('board:post_create'), {'title': '일반 글', 'content': 'x'})
        staff = make_user('staff', is_staff=True)
        self.client.force_login(staff)
        self.client.post(reverse('board:post_create'), {'title': '공지', 'content': 'x'})
        self.assertEqual(Post.objects.get(title='일반 글').user, self.other)
        self.assertFalse(Post.objects.get(title='일반 글').is_pinned_notice)
        self.assertTrue(Post.objects.get(title='공지').is_pinned_notice)


class CommentPermissionTests(TestCase):
    def setUp(self):
        self.author = make_user('author')
        self.other = make_user('other')
        self.post = Post.objects.create(user=self.author, title='글', content='본문')
        self.comment = Comment.objects.create(post=self.post, user=self.author, content='원래 댓글')
        args = [self.post.pk, self.comment.pk]
        self.edit_url = reverse('board:comment_update', args=args)
        self.delete_url = reverse('board:comment_delete', args=args)

    def test_other_user_cannot_edit_or_delete(self):
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(self.edit_url, {'content': '해킹'}).status_code, 403)
        self.assertEqual(self.client.post(self.delete_url).status_code, 403)
        self.comment.refresh_from_db()
        self.assertEqual(self.comment.content, '원래 댓글')

    def test_author_can_edit_and_delete(self):
        self.client.force_login(self.author)
        self.client.post(self.edit_url, {'content': '고친 댓글'})
        self.comment.refresh_from_db()
        self.assertEqual(self.comment.content, '고친 댓글')
        self.client.post(self.delete_url)
        self.assertFalse(Comment.objects.filter(pk=self.comment.pk).exists())

    def test_create_comment_requires_login_and_sets_user(self):
        url = reverse('board:comment_create', args=[self.post.pk])
        self.client.post(url, {'content': '익명'})
        self.assertFalse(Comment.objects.filter(content='익명').exists())
        self.client.force_login(self.other)
        self.client.post(url, {'content': '댓글'})
        c = Comment.objects.get(content='댓글')
        self.assertEqual((c.user, c.post), (self.other, self.post))



class QueryCountTests(TestCase):
    """글·댓글이 늘어도 쿼리 수가 늘지 않는지 확인 (N+1 회귀 방지)."""

    def make_posts(self, start, n):
        for i in range(start, start + n):
            Post.objects.create(user=make_user(f'w{i}'), title=f'글{i}', content='x')

    def count_queries(self, url):
        with CaptureQueriesContext(connection) as q:
            res = self.client.get(url)
        return len(q), res

    def test_list_query_count_does_not_grow(self):
        self.make_posts(0, 3)
        few, _ = self.count_queries(reverse('board:post_list'))
        self.make_posts(3, 7)  # 3개 → 10개 (한 페이지 안)
        many, _ = self.count_queries(reverse('board:post_list'))
        self.assertEqual(many, few)

    def test_list_is_paginated_and_shows_nickname(self):
        self.make_posts(0, 12)
        res = self.client.get(reverse('board:post_list'))
        self.assertEqual(len(res.context['posts']), 10)
        self.assertTrue(res.context['is_paginated'])
        self.assertContains(res, '작성자: nick_w11 ')
        self.assertNotContains(res, '작성자: w11 ')  # 로그인 아이디 노출 금지

    def test_detail_query_count_does_not_grow_with_comments(self):
        post = Post.objects.create(user=make_user('author'), title='글', content='x')
        url = reverse('board:post_detail', args=[post.pk])
        Comment.objects.create(post=post, user=make_user('c0'), content='x')
        one, _ = self.count_queries(url)
        for i in range(1, 20):
            Comment.objects.create(post=post, user=make_user(f'c{i}'), content='x')
        twenty, res = self.count_queries(url)
        self.assertEqual(twenty, one)
        self.assertContains(res, '댓글 (20)')

    def test_view_count_increments(self):
        post = Post.objects.create(user=make_user('author'), title='글', content='x')
        for _ in range(3):
            res = self.client.get(reverse('board:post_detail', args=[post.pk]))
        self.assertEqual(res.context['post'].views, 3)
        post.refresh_from_db()
        self.assertEqual(post.views, 3)
