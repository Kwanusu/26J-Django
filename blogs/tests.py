import datetime

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import Role
from .models import Article, Author, Subscriber

User = get_user_model()


class PublishNotificationSignalTests(TestCase):
    """Subscribers are emailed once, the first time an article is published."""

    def setUp(self):
        self.author = Author.objects.create(first_name="A", last_name="B", email="ab@example.com")
        Subscriber.objects.create(email="one@example.com")
        Subscriber.objects.create(email="two@example.com")

    def create(self, **kwargs):
        with self.captureOnCommitCallbacks(execute=True):
            return Article.objects.create(title="Hello", body="text", author=self.author, **kwargs)

    def test_published_article_emails_every_subscriber(self):
        self.create(is_published=True)
        self.assertEqual(sorted(m.to[0] for m in mail.outbox), ["one@example.com", "two@example.com"])
        self.assertIn("Hello", mail.outbox[0].subject)

    def test_draft_sends_nothing_until_published(self):
        article = self.create(is_published=False)
        self.assertEqual(len(mail.outbox), 0)
        article.is_published = True
        with self.captureOnCommitCallbacks(execute=True):
            article.save()
        self.assertEqual(len(mail.outbox), 2)

    def test_resaving_a_published_article_does_not_resend(self):
        article = self.create(is_published=True)
        mail.outbox.clear()
        article.title = "Edited"
        with self.captureOnCommitCallbacks(execute=True):
            article.save()
        self.assertEqual(len(mail.outbox), 0)


class LastSeenMiddlewareTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("u", "u@example.com", "S3cure-pass-phrase!")
        self.client.force_login(self.user)

    def last_seen(self):
        self.user.profile.refresh_from_db()
        return self.user.profile.last_seen

    def test_last_seen_set_then_throttled(self):
        self.assertIsNone(self.last_seen())
        self.client.get(reverse("home"))
        first = self.last_seen()
        self.assertIsNotNone(first)
        self.client.get(reverse("home"))
        self.assertEqual(self.last_seen(), first)          # within the interval: no update

    def test_last_seen_refreshed_after_interval(self):
        old = timezone.now() - datetime.timedelta(hours=1)
        type(self.user.profile).objects.filter(pk=self.user.profile.pk).update(last_seen=old)
        self.client.get(reverse("home"))
        self.assertGreater(self.last_seen(), old)

    def test_anonymous_requests_are_ignored(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse("home")).status_code, 200)


@override_settings(ROLE_PROTECTED_PATHS={"/accounts/": (Role.ADMIN,), "/accounts/login/": (Role.VIEWER,)})
class RoleAccessMiddlewareTests(TestCase):
    def test_longest_prefix_wins(self):
        from accounts.middleware import RoleAccessMiddleware
        self.assertEqual(RoleAccessMiddleware._roles_for("/accounts/login/"), (Role.VIEWER,))
        self.assertEqual(RoleAccessMiddleware._roles_for("/accounts/users/"), (Role.ADMIN,))
        self.assertIsNone(RoleAccessMiddleware._roles_for("/about/"))

    def test_unprotected_path_is_open(self):
        self.assertEqual(self.client.get(reverse("about")).status_code, 200)

    def test_protected_path_redirects_anonymous_and_blocks_wrong_role(self):
        self.assertEqual(self.client.get("/accounts/profile/").status_code, 302)
        user = User.objects.create_user("v", "v@example.com", "S3cure-pass-phrase!")
        self.client.force_login(user)
        self.assertEqual(self.client.get("/accounts/profile/").status_code, 403)
