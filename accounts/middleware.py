from datetime import timedelta

from django.conf import settings
from django.contrib.auth.views import redirect_to_login
from django.db.models import Q
from django.shortcuts import render
from django.utils import timezone

from .models import Profile
from .permissions import user_has_role


class RoleAccessMiddleware:
    """Enforce role rules by URL prefix, before the view runs.

    Configure in settings.py::

        ROLE_PROTECTED_PATHS = {"/accounts/users/": ("admin",)}

    This is a safety net on top of the per-view decorators: protecting a whole
    section needs one line of config instead of a decorator on every view.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        allowed = self._roles_for(request.path_info)
        if allowed is not None:
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            if not user_has_role(request.user, *allowed):
                return render(request, "403.html", status=403)
        return self.get_response(request)

    @staticmethod
    def _roles_for(path):
        """Roles for the longest configured prefix matching `path`, else None."""
        rules = getattr(settings, "ROLE_PROTECTED_PATHS", {})
        matches = [prefix for prefix in rules if path.startswith(prefix)]
        return rules[max(matches, key=len)] if matches else None


class LastSeenMiddleware:
    """Stamp Profile.last_seen for logged-in users, at most once per interval.

    The throttle keeps this to roughly one extra UPDATE per user every
    LAST_SEEN_INTERVAL seconds instead of one per request.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            interval = getattr(settings, "LAST_SEEN_INTERVAL", 300)
            cutoff = timezone.now() - timedelta(seconds=interval)
            Profile.objects.filter(user=user).filter(
                Q(last_seen__isnull=True) | Q(last_seen__lt=cutoff)
            ).update(last_seen=timezone.now())
        return self.get_response(request)
