from django.conf import settings
from django.db import models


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
    bio = models.TextField(blank=True)
    phone = models.CharField(max_length=20, blank=True)
    two_factor_enabled = models.BooleanField(default=False)
    totp_secret = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Profile of {self.user.get_username()}"
