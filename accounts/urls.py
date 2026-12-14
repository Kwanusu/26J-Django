from django.conf import settings
from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

RESET_HOURS = settings.PASSWORD_RESET_TIMEOUT // 3600
RESET_EMAIL_CONTEXT = {
    'site_name': settings.SITE_NAME,
    'protocol': 'https' if settings.SITE_USES_HTTPS else 'http',
    'reset_hours': RESET_HOURS,
}

urlpatterns = [
    path('login/', views.LoginView.as_view(), name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('profile/', views.profile, name='profile'),
    path('2fa/verify/', views.two_factor_verify, name='two_factor_verify'),
    path('2fa/setup/', views.two_factor_setup, name='two_factor_setup'),
    path('2fa/disable/', views.two_factor_disable, name='two_factor_disable'),
    path('register/', views.register, name='register'),
    # Password reset (forgotten password, via emailed link).
    # Template names are explicit because django.contrib.admin ships templates
    # with the same registration/password_* names and would otherwise win.
    path('password-reset/', auth_views.PasswordResetView.as_view(
        template_name='accounts/password/reset_form.html',
        email_template_name='accounts/password/reset_email.html',
        html_email_template_name='accounts/password/reset_email_html.html',
        subject_template_name='accounts/password/reset_subject.txt',
        from_email=settings.DEFAULT_FROM_EMAIL,
        extra_email_context=RESET_EMAIL_CONTEXT,
    ), name='password_reset'),
    path('password-reset/done/', auth_views.PasswordResetDoneView.as_view(
        template_name='accounts/password/reset_done.html',
        extra_context={'reset_hours': RESET_HOURS},
    ), name='password_reset_done'),
    path('reset/<uidb64>/<token>/', auth_views.PasswordResetConfirmView.as_view(
        template_name='accounts/password/reset_confirm.html',
    ), name='password_reset_confirm'),
    path('reset/done/', auth_views.PasswordResetCompleteView.as_view(
        template_name='accounts/password/reset_complete.html',
    ), name='password_reset_complete'),
    # Password change (logged-in users)
    path('password-change/', auth_views.PasswordChangeView.as_view(
        template_name='accounts/password/change_form.html',
    ), name='password_change'),
    path('password-change/done/', auth_views.PasswordChangeDoneView.as_view(
        template_name='accounts/password/change_done.html',
    ), name='password_change_done'),
    # Role management (the UI lives in the admin dashboard, /manage/users/)
    path('users/', views.user_list, name='user_list'),
    path('users/<int:pk>/role/', views.user_role_update, name='user_role_update'),
]
