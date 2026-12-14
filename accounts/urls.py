from django.conf import settings
from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    path('login/', views.LoginView.as_view(), name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('profile/', views.profile, name='profile'),
    path('2fa/verify/', views.two_factor_verify, name='two_factor_verify'),
    path('2fa/setup/', views.two_factor_setup, name='two_factor_setup'),
    path('2fa/disable/', views.two_factor_disable, name='two_factor_disable'),
    path('register/', views.register, name='register'),
    # Password reset (forgotten password, via emailed link)
    path('password-reset/', auth_views.PasswordResetView.as_view(
        from_email=settings.DEFAULT_FROM_EMAIL, extra_email_context={
            'site_name': settings.SITE_NAME,
            'protocol': 'https' if settings.SITE_USES_HTTPS else 'http',
        },
    ), name='password_reset'),
    path('password-reset/done/', auth_views.PasswordResetDoneView.as_view(), name='password_reset_done'),
    path('reset/<uidb64>/<token>/', auth_views.PasswordResetConfirmView.as_view(), name='password_reset_confirm'),
    path('reset/done/', auth_views.PasswordResetCompleteView.as_view(), name='password_reset_complete'),
    # Password change (logged-in users)
    path('password-change/', auth_views.PasswordChangeView.as_view(), name='password_change'),
    path('password-change/done/', auth_views.PasswordChangeDoneView.as_view(), name='password_change_done'),
    # Role management
    path('users/', views.user_list, name='user_list'),
    path('users/<int:pk>/role/', views.user_role_update, name='user_role_update'),
]
