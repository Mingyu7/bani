
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.db.models import F
from django.urls import reverse_lazy
from django.views.generic import ListView, DetailView, CreateView, UpdateView, DeleteView
from .models import Product
from .forms import ProductForm
from django.shortcuts import redirect
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
from django.contrib.auth import get_user_model

User = get_user_model()

class ProductListView(ListView):
    model = Product
    context_object_name = 'products'
    paginate_by = 8
    template_name = 'trade/product_list.html'

    def get_queryset(self):
        queryset = super().get_queryset().order_by('-created_at') # Default sort
        
        # Search
        search_query = self.request.GET.get('search', '')
        if search_query:
            queryset = queryset.filter(title__icontains=search_query)

        # Sort
        sort_by = self.request.GET.get('sort', 'latest')
        if sort_by == 'oldest':
            queryset = queryset.order_by('created_at')
        else: # 'latest' or default
            queryset = queryset.order_by('-created_at')

        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['search_query'] = self.request.GET.get('search', '')
        context['sort_by'] = self.request.GET.get('sort', 'latest')
        return context

from django.db.models import F


class ProductDetailView(DetailView):
    model = Product
    template_name = 'trade/product_detail.html'

    def get_object(self, queryset=None):
        item = super().get_object(queryset)
        item.views = F('views') + 1
        item.save(update_fields=['views'])
        item.refresh_from_db()
        return item

class ProductCreateView(LoginRequiredMixin, CreateView):
    model = Product
    form_class = ProductForm
    template_name = 'trade/product_form.html'

    def form_valid(self, form):
        form.instance.author = self.request.user
        return super().form_valid(form)

    def get_success_url(self):
        return reverse_lazy('trade:product_detail', kwargs={'pk': self.object.pk})

class ProductUpdateView(LoginRequiredMixin, UserPassesTestMixin, UpdateView):
    model = Product
    form_class = ProductForm
    template_name = 'trade/product_form.html'

    def test_func(self):
        product = self.get_object()
        return self.request.user == product.author

    def get_success_url(self):
        return reverse_lazy('trade:product_detail', kwargs={'pk': self.object.pk})

class ProductDeleteView(LoginRequiredMixin, UserPassesTestMixin, DeleteView):
    model = Product
    template_name = 'trade/product_confirm_delete.html'
    success_url = reverse_lazy('trade:product_list')

    def test_func(self):
        product = self.get_object()
        return self.request.user == product.author

from django.shortcuts import redirect, get_object_or_404
from django.contrib import messages
from message.rooms import trade_room_name


@login_required
@require_POST  # GET 링크/이미지만으로 남의 찜이 바뀌지 않도록
def toggle_wishlist(request, product_pk):
    product = get_object_or_404(Product, pk=product_pk)
    user = request.user

    if user in product.wishlisted_by.all():
        product.wishlisted_by.remove(user)
    else:
        product.wishlisted_by.add(user)
    
    return redirect('trade:product_detail', pk=product_pk)


@login_required
def create_trade_chat(request, username):
    other_user = get_object_or_404(User, username=username)
    if other_user == request.user:
        messages.error(request, '내가 올린 상품에는 채팅할 수 없습니다.')
        return redirect('trade:product_list')

    return redirect('message:room', room_name=trade_room_name(request.user.id, other_user.id))


