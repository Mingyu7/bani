from django.contrib.auth import views as auth_views
from django.contrib.messages.views import SuccessMessageMixin
from django.urls import reverse_lazy
from django.views.generic import CreateView, UpdateView
from django.contrib.auth.mixins import LoginRequiredMixin
from .forms import CustomUserCreationForm, CustomSetPasswordForm, ProfileUpdateForm
from django.http import JsonResponse
from .models import User

class SignUpView(CreateView):
    form_class = CustomUserCreationForm
    success_url = reverse_lazy('users:login')
    template_name = 'users/signup.html'

class ProfileUpdateView(LoginRequiredMixin, UpdateView):
    model = User
    form_class = ProfileUpdateForm
    template_name = 'users/profile_update.html'
    success_url = reverse_lazy('mypage:mypage')

    def get_object(self, queryset=None):
        # Ensure the user can only edit their own profile
        return self.request.user

def check_username(request):
    username = request.GET.get('username', None)
    data = {
        'is_taken': User.objects.filter(username__iexact=username).exists()
    }
    return JsonResponse(data)


class PasswordResetRequestView(SuccessMessageMixin, auth_views.PasswordResetView):
    # 가입되지 않은 이메일이어도 같은 문구를 보여준다 (가입 여부 노출 방지)
    template_name = 'users/find_password.html'
    email_template_name = 'users/password_reset_email.txt'
    subject_template_name = 'users/password_reset_subject.txt'
    success_url = reverse_lazy('users:login')
    success_message = '입력한 이메일이 가입된 주소라면 비밀번호 재설정 링크를 보냈습니다. 메일을 확인하세요.'


class PasswordResetConfirmView(SuccessMessageMixin, auth_views.PasswordResetConfirmView):
    template_name = 'users/reset_password_confirm.html'
    form_class = CustomSetPasswordForm
    success_url = reverse_lazy('users:login')
    success_message = '비밀번호가 변경되었습니다. 새 비밀번호로 로그인하세요.'
