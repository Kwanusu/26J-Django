from .models import Profile


def get_role(user):
    """The user's role, looked up once per request and cached on the user object."""
    if not hasattr(user, "_role_cache"):
        user._role_cache = (
            Profile.objects.filter(user=user).values_list("role", flat=True).first()
        )
    return user._role_cache


def user_has_role(user, *roles):
    """True if an authenticated user holds one of `roles` (superusers always do)."""
    if not user or not user.is_authenticated:
        return False
    return user.is_superuser or get_role(user) in roles
