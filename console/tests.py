import csv
import io

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from accounts.models import AuditLog, Role
from blogs.models import Article, Author, Like, Rating, Subscriber

User = get_user_model()
PASSWORD = "S3cure-pass-phrase!"


def make_user(username, role=Role.VIEWER, **extra):
    user = User.objects.create_user(username=username, email=f"{username}@example.com", password=PASSWORD, **extra)
    user.profile.role = role
    user.profile.save()
    return user


class AccessTests(TestCase):
    URLS = ["console_home", "console_users", "console_articles", "console_comments", "console_subscribers",
            "console_subscribers_export", "console_activity"]

    def test_anonymous_goes_to_login(self):
        for name in self.URLS:
            response = self.client.get(reverse(name))
            self.assertEqual(response.status_code, 302, name)
            self.assertIn(reverse("login"), response["Location"])

    def test_every_other_role_is_forbidden(self):
        for role in (Role.EDITOR, Role.AUTHOR, Role.VIEWER):
            self.client.force_login(make_user(f"u_{role}", role))
            for name in self.URLS:
                self.assertEqual(self.client.get(reverse(name)).status_code, 403, f"{role} {name}")

    def test_admin_role_can_open_every_page(self):
        self.client.force_login(make_user("boss", Role.ADMIN))
        for name in self.URLS:
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)

    def test_actions_are_post_only_and_admin_only(self):
        target = make_user("target")
        url = reverse("console_user_toggle_active", args=[target.pk])
        self.client.force_login(make_user("ed", Role.EDITOR))
        self.assertEqual(self.client.post(url).status_code, 403)
        self.client.force_login(make_user("boss", Role.ADMIN))
        self.assertEqual(self.client.get(url).status_code, 405)


class DjangoAdminSuperuserOnlyTests(TestCase):
    def test_staff_admin_role_and_regular_users_cannot_use_django_admin(self):
        staff_admin = make_user("staffer", Role.ADMIN, is_staff=True)
        for user in (staff_admin, make_user("plain")):
            self.client.force_login(user)
            response = self.client.get("/admin/", follow=True)
            self.assertNotContains(response, "Site administration")
            self.assertEqual(self.client.get("/admin/auth/user/").status_code, 302)

    def test_superuser_can_use_django_admin(self):
        self.client.force_login(User.objects.create_superuser("root", "root@example.com", PASSWORD))
        self.assertContains(self.client.get("/admin/"), "administration")
        self.assertEqual(self.client.get("/admin/auth/user/").status_code, 200)

    def test_dashboard_links_to_django_admin_for_superusers_only(self):
        self.client.force_login(make_user("boss", Role.ADMIN))
        self.assertNotContains(self.client.get(reverse("console_home")), "Django admin")
        root = User.objects.create_superuser("root", "root@example.com", PASSWORD)
        self.client.force_login(root)
        self.assertContains(self.client.get(reverse("console_home")), "Django admin")


class OverviewTests(TestCase):
    def test_stats_are_computed(self):
        admin = make_user("boss", Role.ADMIN)
        author = make_user("writer", Role.AUTHOR)
        a = Author.objects.create(user=author, first_name="W", last_name="R", email="w@example.com")
        live = Article.objects.create(title="Live", body="b", author=a, is_published=True)
        Article.objects.create(title="Draft", body="b", author=a)
        Like.objects.create(user=admin, article=live)
        Rating.objects.create(user=admin, article=live, stars=4)
        Rating.objects.create(user=author, article=live, stars=5)
        Subscriber.objects.create(email="s@example.com")
        self.client.force_login(admin)
        stats = self.client.get(reverse("console_home")).context["stats"]
        self.assertEqual((stats["users"], stats["published"], stats["drafts"]), (2, 1, 1))
        self.assertEqual((stats["likes"], stats["ratings"], stats["subscribers"]), (1, 2, 1))
        self.assertAlmostEqual(stats["average_rating"], 4.5)


class UserManagementTests(TestCase):
    def setUp(self):
        self.admin = make_user("boss", Role.ADMIN)
        self.client.force_login(self.admin)

    def test_search_and_role_filter(self):
        make_user("alice", Role.AUTHOR)
        make_user("bob")
        listing = lambda **p: {u.username for u in self.client.get(reverse("console_users"), p).context["page"]}
        self.assertEqual(listing(q="ali"), {"alice"})
        self.assertEqual(listing(role="author"), {"alice"})
        self.assertEqual(listing(q="example.com"), {"boss", "alice", "bob"})

    def test_role_change_redirects_back_and_blocks_self_change(self):
        target = make_user("target")
        back = reverse("console_users") + "?q=tar"
        response = self.client.post(reverse("user_role_update", args=[target.pk]), {"role": "editor", "next": back})
        self.assertRedirects(response, back)
        target.profile.refresh_from_db()
        self.assertEqual(target.profile.role, Role.EDITOR)
        self.client.post(reverse("user_role_update", args=[self.admin.pk]), {"role": "viewer"})
        self.admin.profile.refresh_from_db()
        self.assertEqual(self.admin.profile.role, Role.ADMIN)

    def test_open_redirect_is_ignored(self):
        target = make_user("target")
        response = self.client.post(reverse("user_role_update", args=[target.pk]),
                                    {"role": "editor", "next": "https://evil.example/"})
        self.assertRedirects(response, reverse("console_users"))

    def test_deactivate_and_reactivate_with_audit_entry(self):
        target = make_user("target")
        url = reverse("console_user_toggle_active", args=[target.pk])
        self.client.post(url)
        target.refresh_from_db()
        self.assertFalse(target.is_active)
        self.assertTrue(AuditLog.objects.filter(event=AuditLog.Event.ACCOUNT_STATUS, username="target",
                                                detail="deactivated by boss").exists())
        self.client.post(url)
        target.refresh_from_db()
        self.assertTrue(target.is_active)

    def test_cannot_deactivate_self_or_superuser(self):
        root = User.objects.create_superuser("root", "root@example.com", PASSWORD)
        self.client.post(reverse("console_user_toggle_active", args=[self.admin.pk]))
        self.client.post(reverse("console_user_toggle_active", args=[root.pk]))
        self.admin.refresh_from_db()
        root.refresh_from_db()
        self.assertTrue(self.admin.is_active and root.is_active)

    def test_deactivated_user_cannot_log_in(self):
        target = make_user("target")
        self.client.post(reverse("console_user_toggle_active", args=[target.pk]))
        self.client.logout()
        self.client.post(reverse("login"), {"username": "target", "password": PASSWORD})
        self.assertNotIn("_auth_user_id", self.client.session)


class ContentManagementTests(TestCase):
    def setUp(self):
        self.client.force_login(make_user("boss", Role.ADMIN))
        author = Author.objects.create(first_name="A", last_name="B", email="ab@example.com")
        self.article = Article.objects.create(title="Hello", body="b", author=author)

    def test_publish_toggle_and_delete(self):
        self.client.post(reverse("console_article_toggle_publish", args=[self.article.pk]))
        self.article.refresh_from_db()
        self.assertTrue(self.article.is_published)
        self.client.post(reverse("console_article_delete", args=[self.article.pk]))
        self.assertFalse(Article.objects.filter(pk=self.article.pk).exists())

    def test_article_status_filter(self):
        titles = lambda s: [a.title for a in self.client.get(reverse("console_articles"), {"status": s}).context["page"]]
        self.assertEqual(titles("draft"), ["Hello"])
        self.assertEqual(titles("published"), [])

    def test_subscriber_remove_and_csv_export(self):
        sub = Subscriber.objects.create(email="keep@example.com")
        gone = Subscriber.objects.create(email="gone@example.com")
        self.client.post(reverse("console_subscriber_delete", args=[gone.pk]))
        rows = list(csv.reader(io.StringIO(self.client.get(reverse("console_subscribers_export")).content.decode())))
        self.assertEqual(rows[0], ["email", "subscribed_at"])
        self.assertEqual([r[0] for r in rows[1:]], [sub.email])

    def test_activity_filter(self):
        AuditLog.objects.create(event=AuditLog.Event.LOGIN_FAILED, username="x")
        page = self.client.get(reverse("console_activity"), {"event": "login_failed"}).context["page"]
        self.assertEqual([e.username for e in page], ["x"])
