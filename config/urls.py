"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from allauth.urls import build_provider_urlpatterns
from django.conf import settings
from django.urls import path, include
from django.views.defaults import page_not_found
from accounts.api import GoogleLoginView, MeView, ProfileView, RegisterView, TokenObtainPairView
from rest_framework_simplejwt.views import TokenRefreshView, TokenVerifyView

urlpatterns = [
    path('admin/', admin.site.urls),
    path('manage/', include('console.urls')),
    path('accounts/', include('accounts.urls')),
    path('api/token/', TokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('api/token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    path('api/token/verify/', TokenVerifyView.as_view(), name='token_verify'),
    path('api/auth/google/', GoogleLoginView.as_view(), name='api_google_login'),
    path('api/auth/register/', RegisterView.as_view(), name='api_register'),
    path('api/me/', MeView.as_view(), name='api_me'),
    path('api/profile/', ProfileView.as_view(), name='api_profile'),
    path('api/console/', include('console.api_urls')),
    # Google (and other provider) OAuth endpoints live under /accounts/ so the
    # callback is /accounts/google/login/callback/ (the URI registered with Google).
    path('accounts/', include(build_provider_urlpatterns())),
    path('accounts/', include('allauth.socialaccount.urls')),
    # allauth's own account pages, only needed so its internal URL names resolve.
    path('social/', include('allauth.account.urls')),
    path('', include('payments.urls')),
    path('', include('blogs.urls')),
]

if settings.DEBUG:
    # With DEBUG on Django shows its technical 404; this route previews the real page.
    urlpatterns += [
        path('__404__/', lambda request: page_not_found(request, Exception('preview'))),
    ]
