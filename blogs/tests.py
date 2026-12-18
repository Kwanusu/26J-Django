import datetime

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import Role
from .models import Article, Author, Comment, Subscriber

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


class LikeAndRatingTests(TestCase):
    def setUp(self):
        author = Author.objects.create(first_name="A", last_name="B", email="ab@example.com")
        self.article = Article.objects.create(title="Post", body="text", author=author, is_published=True)
        self.draft = Article.objects.create(title="Draft", body="text", author=author, is_published=False)
        self.u1 = User.objects.create_user("u1", "u1@example.com", "S3cure-pass-phrase!")
        self.u2 = User.objects.create_user("u2", "u2@example.com", "S3cure-pass-phrase!")
        self.like = reverse("like_article", args=[self.article.pk])
        self.rate = reverse("rate_article", args=[self.article.pk])

    def test_like_toggles_and_counts(self):
        self.client.force_login(self.u1)
        self.client.post(self.like)
        self.assertEqual(self.article.likes.count(), 1)
        self.client.post(self.like)
        self.assertEqual(self.article.likes.count(), 0)

    def test_rating_set_change_and_clear(self):
        self.client.force_login(self.u1)
        self.client.post(self.rate, {"stars": 4})
        self.client.post(self.rate, {"stars": 2})           # changing replaces, never duplicates
        self.assertEqual(list(self.article.ratings.values_list("stars", flat=True)), [2])
        self.client.post(self.rate, {"stars": 2})           # same star again removes it
        self.assertEqual(self.article.ratings.count(), 0)

    def test_invalid_stars_rejected(self):
        self.client.force_login(self.u1)
        for bad in ("0", "6", "x", ""):
            self.assertEqual(self.client.post(self.rate, {"stars": bad}).status_code, 400)
        self.assertEqual(self.article.ratings.count(), 0)

    def test_anonymous_is_sent_to_login_or_gets_401_for_ajax(self):
        response = self.client.post(self.like, {"next": "/"})
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response["Location"])
        ajax = self.client.post(self.like, HTTP_X_REQUESTED_WITH="XMLHttpRequest")
        self.assertEqual(ajax.status_code, 401)
        self.assertEqual(self.article.likes.count(), 0)

    def test_get_not_allowed_and_drafts_not_ratable(self):
        self.client.force_login(self.u1)
        self.assertEqual(self.client.get(self.like).status_code, 405)
        self.assertEqual(self.client.post(reverse("like_article", args=[self.draft.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("rate_article", args=[self.draft.pk]), {"stars": 5}).status_code, 404)

    def test_average_and_counts_on_home_and_api(self):
        for user, stars in ((self.u1, 5), (self.u2, 2)):
            self.client.force_login(user)
            self.client.post(self.rate, {"stars": stars})
            self.client.post(self.like)
        article = self.client.get(reverse("home")).context["articles"][0]
        self.assertEqual((article.like_count, article.rating_count), (2, 2))
        self.assertAlmostEqual(article.average_rating, 3.5)
        self.assertEqual(article.my_rating, 2)
        self.assertTrue(article.liked)
        data = self.client.get(reverse("blogs-detail", args=[self.article.pk])).json()
        self.assertEqual((data["like_count"], data["rating_count"], data["average_rating"]), (2, 2, 3.5))

    def test_ajax_returns_refreshed_widget_and_redirect_is_safe(self):
        self.client.force_login(self.u1)
        html = self.client.post(self.like, HTTP_X_REQUESTED_WITH="XMLHttpRequest").content.decode()
        self.assertIn(f'id="engagement-{self.article.pk}"', html)
        self.assertIn('aria-pressed="true"', html)
        response = self.client.post(self.like, {"next": "https://evil.example/"})
        self.assertRedirects(response, reverse("home"))


class ArticleDetailTests(TestCase):
    def setUp(self):
        self.writer = User.objects.create_user("writer", "w@example.com", "S3cure-pass-phrase!")
        self.writer.profile.role = Role.AUTHOR
        self.writer.profile.save()
        self.author = Author.objects.create(user=self.writer, first_name="Wanjiru", last_name="K", email="w@example.com")
        body = "First paragraph.\n\nSecond paragraph with <b>tags</b>. " + "word " * 450
        self.article = Article.objects.create(title="Long read", body=body, author=self.author, is_published=True)
        self.draft = Article.objects.create(title="Secret draft", body="hidden", author=self.author)

    def test_shows_full_text_escaped_with_meta_and_icons(self):
        response = self.client.get(reverse("article_detail", args=[self.article.pk]))
        self.assertContains(response, "Long read")
        self.assertContains(response, "Second paragraph with &lt;b&gt;tags&lt;/b&gt;")   # escaped, full body
        self.assertContains(response, "Wanjiru K")
        self.assertContains(response, "2 min read")
        self.assertContains(response, reverse("like_article", args=[self.article.pk]))
        self.assertContains(response, reverse("rate_article", args=[self.article.pk]))
        self.assertContains(response, "Log in</a> to like or rate")

    def test_like_and_rate_from_detail_page_return_to_it(self):
        self.client.force_login(self.writer)
        url = reverse("article_detail", args=[self.article.pk])
        response = self.client.post(reverse("like_article", args=[self.article.pk]), {"next": url})
        self.assertRedirects(response, url)
        page = self.client.get(url)
        self.assertEqual(page.context["article"].like_count, 1)
        self.assertTrue(page.context["article"].liked)

    def test_drafts_are_hidden_except_from_editors_and_owner(self):
        url = reverse("article_detail", args=[self.draft.pk])
        self.assertEqual(self.client.get(url).status_code, 404)
        other = User.objects.create_user("other", "o@example.com", "S3cure-pass-phrase!")
        self.client.force_login(other)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(self.writer)
        response = self.client.get(url)
        self.assertContains(response, "Draft preview")
        self.assertNotContains(response, reverse("like_article", args=[self.draft.pk]))

    def test_home_cards_link_to_the_detail_page(self):
        self.assertContains(self.client.get(reverse("home")), reverse("article_detail", args=[self.article.pk]))

    def test_missing_article_is_404(self):
        self.assertEqual(self.client.get(reverse("article_detail", args=[99999])).status_code, 404)


class CommentTests(TestCase):
    def setUp(self):
        mk = lambda name, role=Role.VIEWER: self._user(name, role)
        self.reader = mk("reader")
        self.other = mk("other")
        self.editor = mk("editor", Role.EDITOR)
        author = Author.objects.create(first_name="A", last_name="B", email="ab@example.com")
        self.article = Article.objects.create(title="Post", body="text", author=author, is_published=True)
        self.draft = Article.objects.create(title="Draft", body="text", author=author)
        self.add = reverse("add_comment", args=[self.article.pk])
        self.detail = reverse("article_detail", args=[self.article.pk])

    def _user(self, name, role):
        user = User.objects.create_user(name, f"{name}@example.com", "S3cure-pass-phrase!")
        user.profile.role = role
        user.profile.save()
        return user

    def test_logged_in_user_can_comment_and_it_shows_on_the_page(self):
        self.client.force_login(self.reader)
        response = self.client.post(self.add, {"body": "  Great read <script>x</script>  "})
        self.assertRedirects(response, self.detail + "#comments")
        comment = self.article.comments.get()
        self.assertEqual(comment.body, "Great read <script>x</script>")
        page = self.client.get(self.detail)
        self.assertContains(page, "Great read &lt;script&gt;x&lt;/script&gt;")      # escaped
        self.assertContains(page, "Comments <span")
        self.assertEqual(page.context["article"].comment_count, 1)

    def test_anonymous_must_log_in(self):
        response = self.client.post(self.add, {"body": "hi"})
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response["Location"])
        self.assertEqual(Comment.objects.count(), 0)
        self.assertContains(self.client.get(self.detail), "to join the conversation")

    def test_blank_and_too_long_comments_are_rejected_with_the_form_redisplayed(self):
        self.client.force_login(self.reader)
        for body in ("   ", "x" * 1001):
            response = self.client.post(self.add, {"body": body})
            self.assertEqual(response.status_code, 400)
            self.assertContains(response, "Post comment", status_code=400)
        self.assertEqual(Comment.objects.count(), 0)

    def test_cannot_comment_on_drafts(self):
        self.client.force_login(self.reader)
        self.assertEqual(self.client.post(reverse("add_comment", args=[self.draft.pk]), {"body": "hi"}).status_code, 404)

    def test_delete_rules_owner_moderator_stranger(self):
        comment = Comment.objects.create(article=self.article, user=self.reader, body="mine")
        url = reverse("delete_comment", args=[comment.pk])
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(url).status_code, 403)
        self.assertNotContains(self.client.get(self.detail), url)                   # no delete button either
        self.client.force_login(self.editor)
        self.assertContains(self.client.get(self.detail), url)
        self.client.post(url)
        self.assertEqual(Comment.objects.count(), 0)
        again = Comment.objects.create(article=self.article, user=self.reader, body="mine")
        self.client.force_login(self.reader)
        self.client.post(reverse("delete_comment", args=[again.pk]))
        self.assertEqual(Comment.objects.count(), 0)

    def test_get_not_allowed(self):
        self.client.force_login(self.reader)
        self.assertEqual(self.client.get(self.add).status_code, 405)

    def test_comment_count_on_home_card_and_api(self):
        Comment.objects.create(article=self.article, user=self.reader, body="a")
        Comment.objects.create(article=self.article, user=self.other, body="b")
        self.assertEqual(self.client.get(reverse("home")).context["articles"][0].comment_count, 2)
        self.assertEqual(self.client.get(reverse("blogs-detail", args=[self.article.pk])).json()["comment_count"], 2)

    def test_deleting_article_removes_its_comments(self):
        Comment.objects.create(article=self.article, user=self.reader, body="a")
        self.article.delete()
        self.assertEqual(Comment.objects.count(), 0)


@override_settings(DEBUG=False, ALLOWED_HOSTS=["testserver"])
class NotFoundPageTests(TestCase):
    def test_custom_404_page_is_used_and_keeps_the_site_layout(self):
        response = self.client.get("/definitely/not/here/")
        self.assertEqual(response.status_code, 404)
        self.assertContains(response, "We can't find that page", status_code=404)
        self.assertContains(response, "/definitely/not/here/", status_code=404)      # shows the path
        self.assertContains(response, reverse("home"), status_code=404)
        self.assertContains(response, "<nav", status_code=404)                       # navbar is rendered

    def test_missing_article_and_logged_in_user_get_the_same_page(self):
        user = User.objects.create_user("u", "u@example.com", "S3cure-pass-phrase!")
        self.client.force_login(user)
        response = self.client.get(reverse("article_detail", args=[12345]))
        self.assertContains(response, "We can't find that page", status_code=404)
        self.assertContains(response, reverse("dashboard"), status_code=404)


class ApiDocsTests(TestCase):
    """Swagger UI + raw schema (drf-spectacular) and ReDoc (drf-yasg)."""

    def test_schema_swagger_and_redoc_are_served(self):
        self.assertEqual(self.client.get(reverse('schema')).status_code, 200)
        self.assertContains(self.client.get(reverse('swagger-ui')), 'swagger-ui')
        self.assertContains(self.client.get(reverse('redoc')), 'redoc')

    def test_redoc_has_a_schema_to_draw(self):
        # An empty/blank ReDoc page means this JSON is missing or broken.
        schema = self.client.get(reverse('redoc'), {'format': 'openapi'}).json()
        self.assertIn('/v1/blogs/', schema['paths'])
        self.assertIn('/api/logout/', schema['paths'])

    def test_urls_and_names_are_unique(self):
        self.assertEqual(reverse('swagger-ui'), '/api/docs/')
        self.assertEqual(reverse('redoc'), '/api/redoc/')
        self.assertEqual(reverse('schema'), '/api/schema/')
        for old in ('/swagger/', '/redoc/', '/swagger.json', '/api/schema/swagger-ui/'):
            self.assertEqual(self.client.get(old).status_code, 404, old)

    def test_schema_describes_the_blog_endpoints(self):
        schema = self.client.get(reverse('schema'), {'format': 'json'}).json()
        self.assertIn('/v1/blogs/', schema['paths'])
        self.assertIn('/api/logout/', schema['paths'])   # plain APIViews need extend_schema to appear


class CorsAndAuthorPrivacyTests(TestCase):
    """The React front end lives on another origin; it must be allowed, and nobody else."""

    @override_settings(CORS_ALLOWED_ORIGINS=['http://localhost:5173'])
    def test_front_end_origin_is_allowed_and_others_are_not(self):
        ok = self.client.get(reverse('blogs-list'), HTTP_ORIGIN='http://localhost:5173')
        self.assertEqual(ok.headers.get('Access-Control-Allow-Origin'), 'http://localhost:5173')
        evil = self.client.get(reverse('blogs-list'), HTTP_ORIGIN='https://evil.example')
        self.assertNotIn('Access-Control-Allow-Origin', evil.headers)

    @override_settings(CORS_ALLOWED_ORIGINS=['http://localhost:5173'])
    def test_preflight_for_authenticated_requests(self):
        response = self.client.options(reverse('api_payment_create'), HTTP_ORIGIN='http://localhost:5173',
                                       HTTP_ACCESS_CONTROL_REQUEST_METHOD='POST',
                                       HTTP_ACCESS_CONTROL_REQUEST_HEADERS='authorization,content-type')
        self.assertEqual(response.status_code, 200)
        self.assertIn('authorization', response.headers['Access-Control-Allow-Headers'])

    def test_author_emails_are_hidden_from_the_public_but_not_from_staff(self):
        author = Author.objects.create(first_name='Ada', last_name='L', email='ada@example.com')
        public = self.client.get(reverse('authors-detail', args=[author.pk])).json()
        self.assertNotIn('email', public)
        self.assertEqual(public['first_name'], 'Ada')
        from rest_framework_simplejwt.tokens import RefreshToken
        staff = get_user_model().objects.create_user('boss', 'boss@example.com', 'pw-12345-xyz', is_staff=True)
        token = RefreshToken.for_user(staff).access_token
        seen = self.client.get(reverse('authors-detail', args=[author.pk]), HTTP_AUTHORIZATION=f'Bearer {token}').json()
        self.assertEqual(seen['email'], 'ada@example.com')


class CoverArtTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        author = Author.objects.create(first_name='Ada', last_name='Lovelace', email='ada@example.com')
        cls.article = Article.objects.create(title='A story without a photo', body='x', author=author, is_published=True)

    def test_cover_is_a_cacheable_svg_that_is_stable_per_article(self):
        url = reverse('article_cover', args=[self.article.pk])
        first, second = self.client.get(url), self.client.get(url)
        self.assertEqual(first['Content-Type'], 'image/svg+xml')
        self.assertIn('max-age', first['Cache-Control'])
        self.assertTrue(first.content.startswith(b'<svg'))
        self.assertEqual(first.content, second.content)
        self.assertEqual(self.client.get(reverse('article_cover', args=[9999])).status_code, 404)

    def test_different_titles_get_different_art(self):
        from blogs.covers import cover_svg
        self.assertNotEqual(cover_svg('1:One title'), cover_svg('2:A completely different one'))
        self.assertTrue(all('<svg' in cover_svg(f'{i}:t{i}') for i in range(40)))   # every composition renders

    def test_pages_and_api_always_have_a_picture(self):
        cover = reverse('article_cover', args=[self.article.pk])
        self.assertContains(self.client.get(reverse('home')), cover)
        self.assertContains(self.client.get(reverse('article_detail', args=[self.article.pk])), cover)
        item = self.client.get('/v1/blogs/').json()['results'][0]
        self.assertIsNone(item['image_url'])
        self.assertTrue(item['cover_url'].startswith('http') and item['cover_url'].endswith(cover))
