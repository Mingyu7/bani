from django.contrib.auth import get_user_model
from django.test import TestCase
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
