from allauth.account.adapter import DefaultAccountAdapter
from allauth.account.utils import get_next_redirect_url
from allauth.core.exceptions import ImmediateHttpResponse
from django.conf import settings
from django.shortcuts import redirect, resolve_url

from .models import Profile
from .views import (SESSION_PENDING_BACKEND, SESSION_PENDING_NEXT,
                    SESSION_PENDING_TRIES, SESSION_PENDING_USER)


class AccountAdapter(DefaultAccountAdapter):
    """Make "Continue with Google" respect two-factor authentication.

    allauth logs users in itself, bypassing accounts.views.LoginView, so without
    this hook a user with 2FA could skip the code by signing in with Google.
    Here, before the real login happens, we park the user in the session and send
    them to the same code page the password login uses.
    """

    def login(self, request, user):
        profile = Profile.objects.filter(user=user).first()
        if profile and profile.two_factor_enabled:
            backend = getattr(user, 'backend', None) or 'allauth.account.auth_backends.AuthenticationBackend'
            request.session[SESSION_PENDING_USER] = user.pk
            request.session[SESSION_PENDING_BACKEND] = backend
            request.session[SESSION_PENDING_NEXT] = get_next_redirect_url(request) or resolve_url(settings.LOGIN_REDIRECT_URL)
            request.session[SESSION_PENDING_TRIES] = 0
            raise ImmediateHttpResponse(redirect('two_factor_verify'))
        super().login(request, user)
