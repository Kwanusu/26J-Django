from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from rest_framework_simplejwt.tokens import RefreshToken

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

    def _auth(self, user):
        # The API authenticates with JWT only (settings.REST_FRAMEWORK), not sessions.
        return {"HTTP_AUTHORIZATION": f"Bearer {RefreshToken.for_user(user).access_token}"}

    def test_author_role_can_create_via_api_and_viewer_cannot(self):
        author = make_user("writer", Role.AUTHOR)
        response = self.client.post(reverse("blogs-list"), {"title": "API", "body": "b", "author": make_article(author).author_id},
                                    **self._auth(author))
        self.assertEqual(response.status_code, 201)
        response = self.client.post(reverse("blogs-list"), {"title": "API2", "body": "b", "author": 1},
                                    **self._auth(make_user("viewer")))
        self.assertEqual(response.status_code, 403)

    def test_author_need_not_send_author_id_and_is_saved_as_themselves(self):
        author = make_user("writer", Role.AUTHOR)
        make_article(author)    # gives the user an Author profile
        response = self.client.post(reverse("blogs-list"), {"title": "Mine", "body": "b"}, **self._auth(author))
        self.assertEqual(response.status_code, 201)
        self.assertEqual(Article.objects.get(title="Mine").author.user, author)
        self.assertIn("id", response.json())

    def test_editor_must_name_an_author(self):
        response = self.client.post(reverse("blogs-list"), {"title": "X", "body": "b"}, **self._auth(make_user("ed", Role.EDITOR)))
        self.assertEqual(response.status_code, 400)
        self.assertIn("author", response.json())

    def test_drafts_are_hidden_from_the_public_but_not_their_author_or_editors(self):
        author = make_user("writer", Role.AUTHOR)
        draft = make_article(author, "Draft", published=False)
        make_article(author, "Live")
        titles = lambda r: {a["title"] for a in r.json()["results"]}
        self.assertEqual(titles(self.client.get(reverse("blogs-list"))), {"Live"})
        self.assertEqual(self.client.get(reverse("blogs-detail", args=[draft.pk])).status_code, 404)
        self.assertEqual(titles(self.client.get(reverse("blogs-list"), **self._auth(author))), {"Live", "Draft"})
        self.assertEqual(titles(self.client.get(reverse("blogs-list"), **self._auth(make_user("other", Role.AUTHOR)))), {"Live"})
        self.assertEqual(titles(self.client.get(reverse("blogs-list"), **self._auth(make_user("ed", Role.EDITOR)))), {"Live", "Draft"})


class ApiLogoutTests(TestCase):
    def test_logout_blacklists_the_refresh_token(self):
        refresh = str(RefreshToken.for_user(make_user("u")))
        response = self.client.post(reverse("api_logout"), {"refresh": refresh}, content_type="application/json")
        self.assertEqual(response.status_code, 205)
        again = self.client.post(reverse("api_logout"), {"refresh": refresh}, content_type="application/json")
        self.assertEqual(again.status_code, 400)
        self.assertIn("detail", again.json())

    def test_site_and_api_logout_have_different_urls(self):
        self.assertEqual(reverse("logout"), "/accounts/logout/")
        self.assertEqual(reverse("api_logout"), "/api/logout/")


class LoadDataSignalTests(TestCase):
    """Fixtures must load as-is: no duplicate Profiles, no group changes, no emails."""

    def test_loading_a_dump_does_not_duplicate_profiles_or_email_subscribers(self):
        from django.core import mail, serializers
        from blogs.models import Subscriber
        source = make_user("dumped", Role.EDITOR)
        make_article(source, "Dumped")
        Subscriber.objects.create(email="sub@example.com")
        objects = [source, source.profile, *Article.objects.all(), *Author.objects.all()]
        dump = serializers.serialize("json", objects)
        Article.objects.all().delete(); Author.objects.all().delete(); source.delete()
        mail.outbox.clear()

        for obj in serializers.deserialize("json", dump):
            obj.save()      # same code path as `manage.py loaddata` (raw=True)

        loaded = User.objects.get(username="dumped")
        self.assertEqual(loaded.profile.role, Role.EDITOR)
        self.assertEqual(Article.objects.count(), 1)
        self.assertEqual(mail.outbox, [])
