from django.conf import settings
from django.contrib.auth.views import redirect_to_login
from django.shortcuts import render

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
