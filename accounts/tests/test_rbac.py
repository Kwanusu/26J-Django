from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from accounts.models import AuditLog, Role
from blogs.models import Article, Author

User = get_user_model()
PASSWORD = "S3cure-pass-phrase!"


def make_user(username, role=Role.VIEWER, **extra):
    user = User.objects.create_user(username=username, email=f"{username}@example.com", password=PASSWORD, **extra)
    user.profile.role = role
    user.profile.save()
    return user


def make_article(user, title="Post", published=True):
    author, _ = Author.objects.get_or_create(
        user=user, defaults={"first_name": user.username, "last_name": "X", "email": user.email}
    )
    return Article.objects.create(title=title, body="body", author=author, is_published=published)


class RoleModelAndSignalTests(TestCase):
    def test_new_user_is_viewer_in_viewer_group(self):
        user = make_user("v")
        self.assertEqual(user.profile.role, Role.VIEWER)
        self.assertEqual(set(user.groups.values_list("name", flat=True)), {"Viewer"})

    def test_role_change_moves_groups_and_writes_audit_log(self):
        user = make_user("a")
        user.profile.role = Role.AUTHOR
        user.profile.save()
        self.assertEqual(set(user.groups.values_list("name", flat=True)), {"Author"})
        log = AuditLog.objects.get(event=AuditLog.Event.ROLE_CHANGED)
        self.assertEqual(log.detail, "viewer -> author")

    def test_login_and_failed_login_are_logged(self):
        make_user("a")
        self.client.post(reverse("login"), {"username": "a", "password": "wrong"})
        self.client.post(reverse("login"), {"username": "a", "password": PASSWORD})
        self.assertTrue(AuditLog.objects.filter(event=AuditLog.Event.LOGIN_FAILED, username="a").exists())
        self.assertTrue(AuditLog.objects.filter(event=AuditLog.Event.LOGIN, username="a").exists())


class RoleProtectionTests(TestCase):
    def test_role_management_is_admin_only(self):
        url = reverse("user_list")
        self.assertEqual(self.client.get(url).status_code, 302)           # anonymous -> login
        self.client.force_login(make_user("editor", Role.EDITOR))
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(make_user("boss", Role.ADMIN))
        self.assertRedirects(self.client.get(url), reverse("console_users"))   # moved to the dashboard

    def test_admin_can_change_role(self):
        target = make_user("target")
        self.client.force_login(make_user("boss", Role.ADMIN))
        self.client.post(reverse("user_role_update", args=[target.pk]), {"role": "author"})
        target.profile.refresh_from_db()
        self.assertEqual(target.profile.role, Role.AUTHOR)

    def test_non_admin_cannot_change_role(self):
        target = make_user("target")
        self.client.force_login(make_user("author", Role.AUTHOR))
        response = self.client.post(reverse("user_role_update", args=[target.pk]), {"role": "admin"})
        self.assertEqual(response.status_code, 403)
        target.profile.refresh_from_db()
        self.assertEqual(target.profile.role, Role.VIEWER)

    def test_add_blog_needs_writer_role(self):
        url = reverse("add_blog")
        self.client.force_login(make_user("viewer"))
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(make_user("writer", Role.AUTHOR))
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_navbar_hides_links_by_role(self):
        self.client.force_login(make_user("viewer"))
        html = self.client.get(reverse("home")).content.decode()
        self.assertNotIn(reverse("add_blog"), html)
        self.assertNotIn(reverse("console_home"), html)
        self.client.force_login(make_user("boss", Role.ADMIN))
        html = self.client.get(reverse("home")).content.decode()
        self.assertIn(reverse("add_blog"), html)
        self.assertIn(reverse("console_home"), html)


class RoleDashboardTests(TestCase):
    def setUp(self):
        self.alice = make_user("alice", Role.AUTHOR)
        self.bob = make_user("bob", Role.AUTHOR)
        self.alice_post = make_article(self.alice, "Alice post")
        self.bob_post = make_article(self.bob, "Bob post")
        self.bob_draft = make_article(self.bob, "Bob draft", published=False)

    def titles(self, user):
        self.client.force_login(user)
        return {a.title for a, _ in self.client.get(reverse("dashboard")).context["rows"]}

    def test_each_role_sees_its_scope(self):
        self.assertEqual(self.titles(self.alice), {"Alice post"})
        self.assertEqual(self.titles(make_user("ed", Role.EDITOR)), {"Alice post", "Bob post", "Bob draft"})
        self.assertEqual(self.titles(make_user("viewer")), {"Alice post", "Bob post"})

    def test_author_cannot_edit_or_delete_someone_elses_article(self):
        self.client.force_login(self.alice)
        self.assertEqual(self.client.get(reverse("edit_blog", args=[self.bob_post.pk])).status_code, 403)
        self.assertEqual(self.client.post(reverse("delete_blog", args=[self.bob_post.pk])).status_code, 403)
        self.assertTrue(Article.objects.filter(pk=self.bob_post.pk).exists())

    def test_author_can_edit_and_delete_own_article(self):
        self.client.force_login(self.alice)
        response = self.client.post(reverse("edit_blog", args=[self.alice_post.pk]),
                                    {"title": "Renamed", "body": "new", "is_published": "on"})
        self.assertRedirects(response, reverse("dashboard"))
        self.alice_post.refresh_from_db()
        self.assertEqual(self.alice_post.title, "Renamed")
        self.client.post(reverse("delete_blog", args=[self.alice_post.pk]))
        self.assertFalse(Article.objects.filter(pk=self.alice_post.pk).exists())

    def test_editor_can_edit_any_article(self):
        self.client.force_login(make_user("ed", Role.EDITOR))
        self.assertEqual(self.client.get(reverse("edit_blog", args=[self.bob_post.pk])).status_code, 200)

    def test_author_posts_are_attributed_to_themselves(self):
        self.client.force_login(self.alice)
        self.client.post(reverse("add_blog"), {"title": "Mine", "body": "text"})
        self.assertEqual(Article.objects.get(title="Mine").author.user, self.alice)

    def test_author_gets_author_profile_created_on_first_post(self):
        newbie = make_user("newbie", Role.AUTHOR)
        self.client.force_login(newbie)
        self.client.post(reverse("add_blog"), {"title": "First", "body": "text"})
        self.assertEqual(Article.objects.get(title="First").author.user, newbie)


class ApiGroupCompatibilityTests(TestCase):
    """Roles must still satisfy the DRF permission classes, which check groups."""

    def test_author_role_can_create_via_api_and_viewer_cannot(self):
        author = make_user("writer", Role.AUTHOR)
        self.client.force_login(author)
        response = self.client.post(reverse("blogs-list"), {"title": "API", "body": "b", "author": make_article(author).author_id})
        self.assertEqual(response.status_code, 201)
        self.client.force_login(make_user("viewer"))
        response = self.client.post(reverse("blogs-list"), {"title": "API2", "body": "b", "author": 1})
        self.assertEqual(response.status_code, 403)
