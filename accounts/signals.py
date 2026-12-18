from django.conf import settings
from django.contrib.auth.models import Group
from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed
from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver

from .models import MANAGED_GROUPS, ROLE_GROUPS, AuditLog, Profile


# --- Profiles and roles ------------------------------------------------------

@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def create_profile(sender, instance, created, raw=False, **kwargs):
    """Every new user gets a Profile automatically (not while loading fixtures: they carry their own)."""
    if created and not raw:
        Profile.objects.get_or_create(user=instance)


@receiver(pre_save, sender=Profile)
def remember_previous_role(sender, instance, **kwargs):
    instance._previous_role = (
        Profile.objects.filter(pk=instance.pk).values_list("role", flat=True).first()
        if instance.pk else None
    )


@receiver(post_save, sender=Profile)
def sync_role_groups(sender, instance, created, raw=False, **kwargs):
    """Mirror Profile.role onto Django groups so DRF's group checks keep working."""
    if raw:      # loaddata supplies the group memberships itself
        return
    user = instance.user
    wanted = set(ROLE_GROUPS[instance.role])
    current = set(user.groups.filter(name__in=MANAGED_GROUPS).values_list("name", flat=True))
    stale = Group.objects.filter(name__in=current - wanted)   # filter, not get: a deleted group is fine
    if stale:
        user.groups.remove(*stale)
    for name in wanted - current:
        group, _ = Group.objects.get_or_create(name=name)
        user.groups.add(group)

    previous = getattr(instance, "_previous_role", None)
    if not created and previous and previous != instance.role:
        AuditLog.objects.create(
            event=AuditLog.Event.ROLE_CHANGED,
            user=user,
            username=user.get_username(),
            detail=f"{previous} -> {instance.role}",
        )


# --- Audit trail -------------------------------------------------------------

def _client_ip(request):
    if request is None:
        return None
    # X-Forwarded-For is client-controlled: only believe it behind a proxy you run
    # (set TRUST_X_FORWARDED_FOR=True in .env then), else anyone could forge their IP.
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR") if settings.TRUST_X_FORWARDED_FOR else None
    return (forwarded.split(",")[0].strip() if forwarded else request.META.get("REMOTE_ADDR")) or None


@receiver(user_logged_in)
def log_login(sender, request, user, **kwargs):
    AuditLog.objects.create(
        event=AuditLog.Event.LOGIN, user=user, username=user.get_username(),
        ip_address=_client_ip(request),
    )


@receiver(user_logged_out)
def log_logout(sender, request, user, **kwargs):
    if user is not None:
        AuditLog.objects.create(
            event=AuditLog.Event.LOGOUT, user=user, username=user.get_username(),
            ip_address=_client_ip(request),
        )


@receiver(user_login_failed)
def log_failed_login(sender, credentials, request=None, **kwargs):
    AuditLog.objects.create(
        event=AuditLog.Event.LOGIN_FAILED,
        username=str(credentials.get("username", ""))[:150],
        ip_address=_client_ip(request),
    )
