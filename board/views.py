from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import get_object_or_404
from django.urls import reverse_lazy, reverse
from django.views.generic import ListView, DetailView, CreateView, UpdateView, DeleteView
from core.mixins import AuthorRequiredMixin, IncrementViewsMixin
from .models import Post, Comment
from .forms import CommentForm

class PostListView(ListView):
    model = Post
    template_name = 'board/post_list.html'
    context_object_name = 'posts'
    paginate_by = 10

    def get_queryset(self):
        # select_related: 목록의 작성자 닉네임을 글마다 따로 조회하지 않도록 JOIN 으로 함께 가져온다 (N+1 방지)
        return Post.objects.select_related('user').order_by('-is_pinned_notice', '-created_at')


class PostDetailView(IncrementViewsMixin, DetailView):
    model = Post
    template_name = 'board/post_detail.html'
    queryset = Post.objects.select_related('user')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['comment_form'] = CommentForm()
        # 댓글 작성자도 JOIN 으로 한 번에 (댓글 수만큼 쿼리가 늘던 N+1 방지)
        context['comments'] = list(self.object.comments.select_related('user'))
        return context

class CommentCreateView(LoginRequiredMixin, CreateView):
    model = Comment
    form_class = CommentForm

    def form_valid(self, form):
        post = get_object_or_404(Post, pk=self.kwargs['pk'])
        form.instance.user = self.request.user
        form.instance.post = post
        return super().form_valid(form)

    def get_success_url(self):
        return reverse('board:post_detail', kwargs={'pk': self.kwargs['pk']})

class PostCreateView(LoginRequiredMixin, CreateView):
    model = Post
    fields = ['title', 'content']
    template_name = 'board/post_form.html'
    success_url = reverse_lazy('board:post_list')

    def form_valid(self, form):
        form.instance.user = self.request.user
        if self.request.user.is_staff:
            form.instance.is_pinned_notice = True
        return super().form_valid(form)

class PostUpdateView(AuthorRequiredMixin, UpdateView):
    model = Post
    fields = ['title', 'content']
    template_name = 'board/post_form.html'

    def get_success_url(self):
        return reverse('board:post_detail', kwargs={'pk': self.object.pk})

class PostDeleteView(AuthorRequiredMixin, DeleteView):
    model = Post
    template_name = 'board/post_confirm_delete.html'
    success_url = reverse_lazy('board:post_list')

class CommentUpdateView(AuthorRequiredMixin, UpdateView):
    model = Comment
    form_class = CommentForm
    template_name = 'board/post_form.html' # Reuse post form template

    def get_success_url(self):
        return reverse('board:post_detail', kwargs={'pk': self.object.post.pk})

class CommentDeleteView(AuthorRequiredMixin, DeleteView):
    model = Comment
    template_name = 'board/comment_confirm_delete.html'

    def get_success_url(self):
        return reverse('board:post_detail', kwargs={'pk': self.object.post.pk})
