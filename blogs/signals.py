from django.conf import settings
from django.core.mail import send_mass_mail
from django.db import transaction
from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver

from .models import Article, Subscriber


@receiver(pre_save, sender=Article)
def remember_publish_state(sender, instance, **kwargs):
    """Record whether the article was already published before this save."""
    instance._was_published = bool(
        instance.pk
        and Article.objects.filter(pk=instance.pk, is_published=True).exists()
    )


@receiver(post_save, sender=Article)
def notify_subscribers(sender, instance, raw=False, **kwargs):
    """Email newsletter subscribers the first time an article becomes published."""
    if raw:      # loading fixtures/dumps must never email anyone
        return
    if instance.is_published and not getattr(instance, "_was_published", False):
        transaction.on_commit(lambda: _send_notifications(instance))


def _send_notifications(article):
    recipients = list(Subscriber.objects.values_list("email", flat=True))
    if not recipients:
        return
    subject = f"[{settings.SITE_NAME}] New article: {article.title}"
    body = f"{article.title}\n\n{article.body[:300]}\n\nRead more: {settings.SITE_URL}/"
    send_mass_mail(
        [(subject, body, settings.DEFAULT_FROM_EMAIL, [email]) for email in recipients],
        fail_silently=True,
    )
