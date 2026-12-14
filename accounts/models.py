from cloudinary.models import CloudinaryField
from django.conf import settings
from django.db import models


class Role(models.TextChoices):
    ADMIN = "admin", "Admin"
    EDITOR = "editor", "Editor"
    AUTHOR = "author", "Author"
    VIEWER = "viewer", "Viewer"


# Django groups that each role belongs to. The DRF permission classes in
# blogs/views.py check these group names, so roles are mirrored onto them.
ROLE_GROUPS = {
    Role.ADMIN: ("Editor",),
    Role.EDITOR: ("Editor",),
    Role.AUTHOR: ("Author",),
    Role.VIEWER: ("Viewer",),
}
MANAGED_GROUPS = ("Editor", "Author", "Viewer")


class Profile(models.Model):
    """Extra data attached to the built-in User (one-to-one).

    Swapping AUTH_USER_MODEL after the first migration is not supported by
    Django, so the project extends the existing user with a profile instead.
    """

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
    )
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.VIEWER)
    avatar = CloudinaryField("avatar", folder="blogs/avatars", null=True, blank=True)
    bio = models.TextField(blank=True)
    phone = models.CharField(max_length=20, blank=True)
    two_factor_enabled = models.BooleanField(default=False)
    totp_secret = models.CharField(max_length=64, blank=True)
    last_seen = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Profile of {self.user.get_username()}"

    def _has_avatar(self):
        return hasattr(self.avatar, "build_url")

    def _avatar(self, size):
        return self.avatar.build_url(width=size, height=size, crop="fill", gravity="face",
                                     fetch_format="auto", quality="auto") if self._has_avatar() else None

    @property
    def avatar_url(self):
        """96px square avatar, or None."""
        return self._avatar(96)

    @property
    def avatar_large_url(self):
        return self._avatar(240)

    def has_role(self, *roles):
        """True if the user's role is one of `roles` (superusers pass everything)."""
        return self.user.is_superuser or self.role in roles

    @property
    def is_admin(self):
        return self.has_role(Role.ADMIN)

    @property
    def can_write_any_article(self):
        return self.has_role(Role.ADMIN, Role.EDITOR)


class AuditLog(models.Model):
    """Security-relevant events, written by the signal receivers in signals.py."""

    class Event(models.TextChoices):
        LOGIN = "login", "Login"
        LOGOUT = "logout", "Logout"
        LOGIN_FAILED = "login_failed", "Login failed"
        ROLE_CHANGED = "role_changed", "Role changed"
        ACCOUNT_STATUS = "account_status", "Account status changed"

    event = models.CharField(max_length=20, choices=Event.choices)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="audit_logs",
    )
    username = models.CharField(max_length=150, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    detail = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.get_event_display()} - {self.username or 'anonymous'} @ {self.created_at:%Y-%m-%d %H:%M}"
