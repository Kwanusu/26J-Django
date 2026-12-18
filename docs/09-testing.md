# 09 - Testing Django Applications (Lesson 18)

Automated tests are small programs that use your application the way a user
would and then check the result. They let you change code on Friday afternoon
without being afraid of what you broke. This guide teaches Django's test tools
using the real tests that ship with this project.

## What you will learn

- Why we test and what a good test looks like (Arrange, Act, Assert).
- How Django's test runner works: `TestCase`, the test database, `setUp`.
- The test `Client`: `get`, `post`, `force_login`, `follow`, `context`, `.json()`.
- The assertions you will use daily: `assertEqual`, `assertContains`,
  `assertRedirects`, `assertRaises`, `assertIn`.
- How to test views, forms, models, permissions, middleware, signals, emails
  and the JSON API.
- How to fake slow or paid services with `unittest.mock` (Cloudinary, M-Pesa).
- How to run one test, one class, one file, or everything, and how to read a
  failure.
- How the project's settings keep the suite independent of your `.env` (test
  database, static files) and which notes still apply on your machine.

## Prerequisites

- You can read Python classes and functions.
- You have completed [01-project-setup-and-settings.md](01-project-setup-and-settings.md)
  and can run `python manage.py runserver`.
- Helpful: [06-authentication.md](06-authentication.md),
  [08-middleware-and-signals.md](08-middleware-and-signals.md) and
  [rbac.md](rbac.md), because many tests exercise those features.

---

## 1. Why test?

Without tests, the only way to know your site works is to click through every
page after every change. That does not scale, and humans skip steps. A test
suite is a robot that does the clicking for you in a few seconds (or minutes).

Tests also act as **living documentation**. The test named
`test_resaving_a_published_article_does_not_resend` tells a new developer a
business rule more precisely than a paragraph of prose.

A good test follows **Arrange, Act, Assert**:

```
Arrange   create the data the scenario needs   (users, articles)
Act       do the one thing under test          (client.post(...))
Assert    check the outcome                    (status code, database row, email)
```

## 2. How Django runs tests

Django builds on Python's `unittest`. You write a class that inherits from
`django.test.TestCase`; every method whose name starts with `test` is one test.

When you run `python manage.py test`, Django:

```
1. finds test files        (files named test*.py inside your apps)
2. creates a NEW, EMPTY database called  test_<your db name>
3. runs migrations on it
4. for each test:  BEGIN transaction -> setUp() -> your test -> ROLLBACK
5. drops the test database
```

Two consequences worth memorising:

- **Your real data is never touched.** The tests use a throwaway database.
- **Every test starts from a clean slate.** `TestCase` wraps each test in a
  transaction that is rolled back at the end, so a user created in one test
  does not exist in the next. That is also why you create all the data a test
  needs yourself.

### 2.1 `setUp`: shared Arrange code

`setUp` runs before every test method in the class. From
`accounts/tests/test_auth.py`:

```python
class LoginLogoutTests(TestCase):
    def setUp(self):
        self.user = make_user()
```

`make_user` is a plain helper function defined at the top of the same file:

```python
def make_user(username="amina", email="amina@example.com", **extra):
    return User.objects.create_user(username=username, email=email, password=PASSWORD, **extra)
```

Use plain helper functions for "build me a thing" code. It keeps tests short.

### 2.2 `self.client`

Every `TestCase` has `self.client`, a fake browser that talks to your Django
app **in memory** (no real server, no network):

| Call | What it does |
|------|--------------|
| `self.client.get(url)` | GET request, returns a response object |
| `self.client.post(url, {...})` | POST form data (CSRF checks are skipped by the test client) |
| `self.client.force_login(user)` | Become that user without typing a password |
| `self.client.logout()` | Forget the session |
| `self.client.get(url, follow=True)` | Follow redirects and return the final page |
| `response.status_code` | 200, 302, 403, 404, ... |
| `response.context["name"]` | The template context value (great for checking data) |
| `response.json()` | Parse a JSON response |
| `self.client.session` | The session dictionary of the fake browser |

Always build URLs with `reverse("url_name")` instead of hard-coding
`"/blogs/add/"`, so tests keep working if a path changes
(see [03-urls-views-and-templates.md](03-urls-views-and-templates.md)).

### 2.3 Assertions you will use all the time

| Assertion | Use it to check |
|-----------|-----------------|
| `assertEqual(a, b)` | two values are equal |
| `assertTrue(x)` / `assertFalse(x)` | truthiness |
| `assertIn(item, container)` | substring or membership |
| `assertIsNone(x)` / `assertIsNotNone(x)` | None-ness |
| `assertAlmostEqual(a, b)` | floats (3.5 vs 3.4999999) |
| `assertGreater(a, b)` | ordering, e.g. timestamps |
| `assertRaises(Error)` | code must raise an exception |
| `assertContains(response, text, status_code=200)` | page has `text` **and** the expected status |
| `assertNotContains(response, text)` | page does not contain `text` |
| `assertRedirects(response, url)` | response redirected to `url` (and the target loads) |

`assertContains` is stricter than `assertIn(text, response.content)`: it also
checks the status code and decodes the bytes for you.

---

## 3. Test layout in this repo

Django discovers any file matching `test*.py`. This project uses both a
single file and a package:

| Path | What it covers |
|------|----------------|
| `accounts/tests/test_auth.py` | registration, login by username or email, logout, password reset, profile, 2FA |
| `accounts/tests/test_rbac.py` | roles, groups, audit log, role-protected pages |
| `blogs/tests.py` | publish-notification signal, middleware, likes/ratings, article detail, comments, 404 page |
| `blogs/test_images.py` | Cloudinary uploads with the upload mocked |
| `blogs/test_email_maps.py` | contact/subscribe emails and the Google Maps embed |
| `console/tests.py` | the `/manage/` dashboard and superuser-only Django admin |
| `payments/tests.py` | M-Pesa phone parsing, STK push, callbacks (HTTP mocked) |

`accounts/tests/__init__.py` is an empty file. It makes `tests` a Python
package so the folder can hold several files. **If you create a `tests/`
folder and forget `__init__.py`, Django will silently not find your tests.**

---

## 4. Testing views

The pattern is always: set up data, make a request, assert on the response and
on the database.

From `blogs/tests.py` (comments):

```python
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
```

One test, four checks: the redirect, the stored value (whitespace trimmed),
the template output (HTML escaped, which is a security check; see
[12-deployment-and-security.md](12-deployment-and-security.md)), and the
annotated value given to the template.

### 4.1 Unhappy paths matter more than happy ones

Beginners write the "it works" test and stop. Bugs and security holes live on
the unhappy paths. This project tests each rule from both sides:

```python
    def test_anonymous_must_log_in(self):
        response = self.client.post(self.add, {"body": "hi"})
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response["Location"])
        self.assertEqual(Comment.objects.count(), 0)
        self.assertContains(self.client.get(self.detail), "to join the conversation")
```

Note the last-but-one line: asserting that **nothing was saved**
(`Comment.objects.count() == 0`) is as important as asserting the redirect.

A checklist for every feature:

| Question | Example test in this repo |
|----------|---------------------------|
| Does it work for a valid user? | `test_logged_in_user_can_comment_and_it_shows_on_the_page` |
| What if nobody is logged in? | `test_anonymous_must_log_in` |
| What if the wrong role is logged in? | `test_every_other_role_is_forbidden` (console) |
| What if the input is invalid? | `test_blank_and_too_long_comments_are_rejected_with_the_form_redisplayed` |
| What if the wrong HTTP method is used? | `test_get_not_allowed` (expects 405) |
| What if the object does not exist or is hidden? | `test_cannot_comment_on_drafts` (expects 404) |
| What if it is done twice? | `test_duplicate_callback_is_idempotent` (payments) |

### 4.2 Looping to cover many inputs

`blogs/tests.py` checks several bad star values in one test:

```python
    def test_invalid_stars_rejected(self):
        self.client.force_login(self.u1)
        for bad in ("0", "6", "x", ""):
            self.assertEqual(self.client.post(self.rate, {"stars": bad}).status_code, 400)
        self.assertEqual(self.article.ratings.count(), 0)
```

If the loop fails you will not know which value failed. The console tests add a
message as the third argument so the failure names the culprit:

```python
        for name in self.URLS:
            response = self.client.get(reverse(name))
            self.assertEqual(response.status_code, 302, name)
```

(`subTest` is another option; see the exercises.)

### 4.3 Testing JSON responses and the REST API

The REST endpoints are tested with the same client. In
`test_average_and_counts_on_home_and_api`:

```python
        data = self.client.get(reverse("blogs-detail", args=[self.article.pk])).json()
        self.assertEqual((data["like_count"], data["rating_count"], data["average_rating"]), (2, 2, 3.5))
```

`blogs-detail` is a name generated by the DRF router (see
[05-rest-api.md](05-rest-api.md)).

**Authenticating against a JWT-only API.** The API accepts JWT only (see
`REST_FRAMEWORK` in `settings.py`), not Django sessions. So `client.force_login(user)`,
which sets a session cookie, does **not** authenticate API calls, and a test
written that way gets 401. What was wrong with the old
`ApiGroupCompatibilityTests` was exactly that. They now mint a real access token
for the user and send it as a Bearer header, from `accounts/tests/test_rbac.py`:

```python
from rest_framework_simplejwt.tokens import RefreshToken

class ApiGroupCompatibilityTests(TestCase):
    def _auth(self, user):
        # The API authenticates with JWT only (settings.REST_FRAMEWORK), not sessions.
        return {"HTTP_AUTHORIZATION": f"Bearer {RefreshToken.for_user(user).access_token}"}

    def test_author_need_not_send_author_id_and_is_saved_as_themselves(self):
        author = make_user("writer", Role.AUTHOR)
        make_article(author)    # gives the user an Author profile
        response = self.client.post(reverse("blogs-list"), {"title": "Mine", "body": "b"}, **self._auth(author))
        self.assertEqual(response.status_code, 201)
        self.assertEqual(Article.objects.get(title="Mine").author.user, author)
        self.assertIn("id", response.json())
```

Two ideas to take away. `RefreshToken.for_user(user)` builds a genuine token
without going through the login endpoint, and `.access_token` is the part you put
in the header. And the extra keyword argument `HTTP_AUTHORIZATION=...` is how
Django's test client sets a request header (`HTTP_` plus the header name in
capitals with underscores). The same file tests that drafts stay private and
that logout really blacklists a token:

```python
    def test_logout_blacklists_the_refresh_token(self):
        refresh = str(RefreshToken.for_user(make_user("u")))
        response = self.client.post(reverse("api_logout"), {"refresh": refresh}, content_type="application/json")
        self.assertEqual(response.status_code, 205)
        again = self.client.post(reverse("api_logout"), {"refresh": refresh}, content_type="application/json")
        self.assertEqual(again.status_code, 400)
        self.assertIn("detail", again.json())
```

If you prefer, DRF's own `APIClient` offers a shortcut that skips tokens
entirely (illustrative, not in the repo):

```python
from rest_framework.test import APIClient

client = APIClient()
client.force_authenticate(user=some_user)       # skips tokens entirely
response = client.post("/v1/blogs/", {"title": "T", "body": "B"}, format="json")
```

The project's tests use real tokens because they then also exercise the
authentication class itself.

### 4.4 Testing AJAX behaviour

The like button sends a header, `X-Requested-With: XMLHttpRequest`. The test
client lets you send arbitrary headers as `HTTP_<NAME_WITH_UNDERSCORES>`:

```python
        ajax = self.client.post(self.like, HTTP_X_REQUESTED_WITH="XMLHttpRequest")
        self.assertEqual(ajax.status_code, 401)
```

---

## 5. Testing forms

A form can be tested directly (build it, call `is_valid()`, read `errors`) or
through the view that uses it. This project mostly does the latter, because the
view wiring is the thing that breaks. Example from `blogs/test_images.py`: the
image form rejects a file that is not an image, and rejects an oversize one:

```python
    def test_rejects_non_images_and_oversize_files(self):
        bad_type = self.client.post(reverse("profile"), self.profile_data(
            avatar=png("evil.html", "text/html", b"<script>")))
        self.assertContains(bad_type, "Upload a JPG, PNG, WebP or GIF image.")
        big = self.client.post(reverse("profile"), self.profile_data(
            avatar=png(content=b"0" * (5 * 1024 * 1024 + 1))))
        self.assertContains(big, "larger than 5 MB")
        self.upload.assert_not_called()
```

`SimpleUploadedFile` fabricates an uploaded file in memory:

```python
def png(name="pic.png", content_type="image/png", content=PNG):
    return SimpleUploadedFile(name, content, content_type=content_type)
```

Pass it as a normal value in the POST dict and the test client switches to
`multipart/form-data` for you. See [04-forms.md](04-forms.md) for the form side.

## 6. Testing models and database rules

Model tests check defaults, constraints and relations.
`test_deleting_article_removes_its_comments` verifies `on_delete=CASCADE`:

```python
    def test_deleting_article_removes_its_comments(self):
        Comment.objects.create(article=self.article, user=self.reader, body="a")
        self.article.delete()
        self.assertEqual(Comment.objects.count(), 0)
```

`test_rating_set_change_and_clear` proves the "one rating per user per article"
rule: re-rating replaces instead of duplicating.

After a code path changes the database behind your object's back, reload it:

```python
        user.refresh_from_db()
        self.assertTrue(user.check_password("An0ther-long-pass!"))
```

Forgetting `refresh_from_db()` is the #1 reason a correct feature "fails" its
test: your Python variable still holds the old values.

## 7. Testing permissions and roles

Role rules are the most security-critical logic here, so they are the most
tested. From `console/tests.py`:

```python
    def test_every_other_role_is_forbidden(self):
        for role in (Role.EDITOR, Role.AUTHOR, Role.VIEWER):
            self.client.force_login(make_user(f"u_{role}", role))
            for name in self.URLS:
                self.assertEqual(self.client.get(reverse(name)).status_code, 403, f"{role} {name}")
```

Pattern: **test every role against every protected URL**. The matrix is
anonymous -> 302 to login; wrong role -> 403; right role -> 200. See
[rbac.md](rbac.md) for how the rules are built.

## 8. Testing middleware

Middleware is plain Python, so you can test it through requests or by calling
its helpers. `override_settings` (next section) swaps the rules just for the
test. From `blogs/tests.py`:

```python
@override_settings(ROLE_PROTECTED_PATHS={"/accounts/": (Role.ADMIN,), "/accounts/login/": (Role.VIEWER,)})
class RoleAccessMiddlewareTests(TestCase):
    def test_longest_prefix_wins(self):
        from accounts.middleware import RoleAccessMiddleware
        self.assertEqual(RoleAccessMiddleware._roles_for("/accounts/login/"), (Role.VIEWER,))
        self.assertEqual(RoleAccessMiddleware._roles_for("/accounts/users/"), (Role.ADMIN,))
        self.assertIsNone(RoleAccessMiddleware._roles_for("/about/"))
```

Time-based behaviour (the "last seen" throttle) is tested by backdating data
rather than sleeping:

```python
    def test_last_seen_refreshed_after_interval(self):
        old = timezone.now() - datetime.timedelta(hours=1)
        type(self.user.profile).objects.filter(pk=self.user.profile.pk).update(last_seen=old)
        self.client.get(reverse("home"))
        self.assertGreater(self.last_seen(), old)
```

`.update()` is used on purpose: it writes SQL directly, bypassing `save()` and
its signals. See [08-middleware-and-signals.md](08-middleware-and-signals.md).

## 9. `override_settings`

`@override_settings(NAME=value)` changes a setting for one test method or a
whole class and restores it afterwards. You can use it as a decorator (as
above) or a context manager.

Uses in this repo:

```python
@override_settings(DEBUG=False, ALLOWED_HOSTS=["testserver"])
class NotFoundPageTests(TestCase):
```

(Django's test runner forces `DEBUG=False` anyway; this makes it explicit and
makes `ALLOWED_HOSTS` match the client's host name, `testserver`.)

```python
    @override_settings(GOOGLE_MAPS_API_KEY='')
    def test_contact_page_degrades_without_key(self):
        html = self.client.get(reverse('contact')).content.decode()
        self.assertNotIn('id="map"', html)
```

This is how you test "what if the optional feature is not configured?" without
editing `.env`.

## 10. Testing signals and `transaction.on_commit`

Signals fire automatically when you save models, so the test just saves a
model and looks at the result. There is one trap. `blogs/signals.py` sends the
publish emails inside `transaction.on_commit(...)` so that nobody is emailed
about an article that then fails to save. But `TestCase` never commits (it
rolls back), so `on_commit` callbacks would **never run** in a test. The fix is
`captureOnCommitCallbacks(execute=True)`:

```python
    def create(self, **kwargs):
        with self.captureOnCommitCallbacks(execute=True):
            return Article.objects.create(title="Hello", body="text", author=self.author, **kwargs)

    def test_published_article_emails_every_subscriber(self):
        self.create(is_published=True)
        self.assertEqual(sorted(m.to[0] for m in mail.outbox), ["one@example.com", "two@example.com"])
        self.assertIn("Hello", mail.outbox[0].subject)
```

And the "only once" rule:

```python
    def test_resaving_a_published_article_does_not_resend(self):
        article = self.create(is_published=True)
        mail.outbox.clear()
        article.title = "Edited"
        with self.captureOnCommitCallbacks(execute=True):
            article.save()
        self.assertEqual(len(mail.outbox), 0)
```

Signals that change data directly (role to group syncing, audit log) need no
trick; see `RoleModelAndSignalTests` in `accounts/tests/test_rbac.py`.

**Testing that a signal does *not* act.** Since the receivers return early on
`raw=True`, `LoadDataSignalTests` proves loading data is side-effect free. It
reproduces what `manage.py loaddata` does by serialising objects to JSON,
deleting them, then deserialising and calling `save()` (which sets `raw=True`):

```python
        dump = serializers.serialize("json", objects)
        Article.objects.all().delete(); Author.objects.all().delete(); source.delete()
        mail.outbox.clear()

        for obj in serializers.deserialize("json", dump):
            obj.save()      # same code path as `manage.py loaddata` (raw=True)

        loaded = User.objects.get(username="dumped")
        self.assertEqual(loaded.profile.role, Role.EDITOR)
        self.assertEqual(Article.objects.count(), 1)
        self.assertEqual(mail.outbox, [])
```

(`objects` holds a user, its profile, an article and an author, and a subscriber
exists.) The last assertion is the important one: restoring a published article
must email nobody. See [guide 08](08-middleware-and-signals.md), section 9.1.

## 11. Testing email with `mail.outbox`

During tests Django swaps the real email backend for an in-memory one. Every
message "sent" lands in the list `django.core.mail.outbox`, which is emptied
at the start of each test. Nothing leaves your computer, whatever your `.env`
says.

```python
class EmailTests(TestCase):
    def test_subscribing_sends_welcome_email(self):
        self.client.post(reverse('subscribe'), {'email': 'new@example.com'})
        self.assertTrue(Subscriber.objects.filter(email='new@example.com').exists())
        self.assertEqual(mail.outbox[0].to, ['new@example.com'])
        self.assertEqual(mail.outbox[0].alternatives[0][1], 'text/html')   # multipart: text + HTML
```

Useful attributes of each message: `.subject`, `.body` (plain text), `.to`,
`.reply_to`, `.alternatives` (list of `(content, mimetype)`, where the HTML
part lives). There is also a security test, header injection (a newline in the
name must not create a `Bcc:` header):

```python
    def test_header_injection_is_not_sent(self):
        response = self.client.post(reverse('contact'), {'name': 'Zed\nBcc: evil@example.com', 'email': 'zed@example.com', 'message': 'Hi'})
        self.assertContains(response, 'send your message right now')
        self.assertEqual(mail.outbox, [])
```

The subscribe view is also tested for bad input (`SubscribeTests` in
`blogs/test_email_maps.py`): a missing, empty or malformed email must give a normal
200 page, not a server error, and a repeat sign-up that differs only in case or
spaces counts as a duplicate:

```python
    def test_duplicates_are_detected_ignoring_case_and_spaces(self):
        self.client.post(reverse('subscribe'), {'email': 'Dup@Example.com'})
        response = self.client.post(reverse('subscribe'), {'email': ' dup@example.com '})
        self.assertContains(response, 'already subscribed')
        self.assertEqual(Subscriber.objects.count(), 1)
```

For how emails are built see [integrations.md](integrations.md).

---

## 12. Mocking external services

A unit test must not charge a real phone, upload to a real Cloudinary account,
or depend on Wi-Fi. `unittest.mock` replaces the risky function with a fake
that records how it was called.

Vocabulary:

| Term | Meaning |
|------|---------|
| `mock.patch("dotted.path.to.thing")` | replace `thing` with a `Mock` while the test runs |
| `return_value` | what the fake returns |
| `side_effect` | a function to run instead, or an exception to raise |
| `assert_called_once()`, `assert_not_called()`, `call_args` | check how it was used |

**Golden rule: patch where the code under test looks the thing up, not where it
is defined.** The payments module does `import requests` and calls
`requests.post`, so the test patches `payments.mpesa.requests`.

### 12.1 Example: M-Pesa (`payments/tests.py`)

```python
    @mock.patch('payments.mpesa.requests')
    def test_pay_sends_stk_push_and_stores_checkout_id(self, requests):
        requests.RequestException = Exception
        requests.get.return_value.json.return_value = {'access_token': 'tok'}
        requests.post.return_value.status_code = 200
        requests.post.return_value.json.return_value = {
            'MerchantRequestID': 'm1', 'CheckoutRequestID': 'ws_CO_1', 'ResponseCode': '0'}

        response = self.client.post(reverse('payment_pay'), {'phone': '0712345678', 'amount': '50'})

        payment = Payment.objects.get()
        self.assertRedirects(response, reverse('payment_status', args=[payment.pk]))
        ...
        payload = requests.post.call_args.kwargs['json']
        self.assertEqual(payload['PartyA'], '254712345678')
```

Read it in three parts: (1) script the fake Safaricom responses, (2) run the
real view, (3) inspect what our code *sent* via `call_args`. The decorator
passes the mock in as the `requests` argument.

To simulate an outage, raise from the mock:

```python
    @mock.patch('payments.views.mpesa.stk_push', side_effect=mpesa.MpesaError('Nope'))
    def test_failed_push_marks_payment_failed(self, _):
```

Safaricom's *callback* (they call us) needs no mock at all. The test simply
POSTs the JSON they would send:

```python
    def _post_callback(self, body, token='s3cret'):
        return self.client.post(f"{reverse('mpesa_callback')}?token={token}", body, content_type='application/json')
```

A class-level `@override_settings(**SETTINGS)` supplies fake M-Pesa
credentials, and `setUp` resets the module's token cache
(`mpesa._token.update(value=None, expires=0)`) so tests do not leak state into
each other. **Global state that survives between tests is a classic source of
"passes alone, fails in the suite" bugs.**

### 12.2 Example: Cloudinary (`blogs/test_images.py`)

The fake returns a `CloudinaryResource` shaped like a real upload result:

```python
def fake_upload(file, **options):
    """Stands in for Cloudinary so no network call is made."""
    return CloudinaryResource(public_id=f"{options['folder']}/abc123", version="1700000000",
                              format="png", type="upload", resource_type="image")
```

and is installed in `setUp` with an explicit start/stop, registered for
cleanup so it is removed even if the test crashes:

```python
        patcher = mock.patch("cloudinary.uploader.upload_resource", side_effect=fake_upload)
        self.upload = patcher.start()
        self.addCleanup(patcher.stop)
```

`self.upload.assert_not_called()` in the validation tests proves that bad files
are rejected **before** any network call. `self.upload.call_count == 1`
proves that re-saving a profile without a file does not re-upload.

> **Honest caveat.** The test patches an *internal* Cloudinary function,
> `cloudinary.uploader.upload_resource`. If a future version of the
> `cloudinary` package renames it, the patch fails or, worse, the upload goes to
> the real network. When you upgrade `cloudinary`, run
> `python manage.py test blogs.test_images` first. Also note `setUp` calls
> `cloudinary.config(...)`, which changes process-wide state, so other tests that
> run later in the same process see that configuration.

### 12.3 What NOT to mock

Do not mock your own code just to make a test pass, and do not mock the
database. If you mock too much you are testing the mocks. Mock only the
boundary with the outside world (HTTP, SMTP, clock, file storage).

---

## 13. Running tests

All commands run from the project root (the folder with `manage.py`), with the
virtual environment active.

```bash
# everything (the full suite takes a couple of minutes, see section 15)
python manage.py test

# one app
python manage.py test accounts

# one file (dotted module path, no .py)
python manage.py test blogs.test_images

# one class
python manage.py test blogs.tests.CommentTests

# one method
python manage.py test blogs.tests.CommentTests.test_get_not_allowed

# the tests/ package in accounts
python manage.py test accounts.tests.test_auth.TwoFactorTests
```

Handy flags:

| Flag | Effect |
|------|--------|
| `-v 2` | verbose: names each test and migration |
| `--failfast` | stop at the first failure |
| `--keepdb` | reuse the test database between runs (much faster; run without it after changing migrations) |
| `--parallel` | run tests in several processes (needs a database that allows creating several test databases) |
| `-k "comment"` | run only tests whose name contains `comment` |
| `--reverse` | run in reverse order to expose hidden dependencies between tests |

Windows and macOS/Linux use the same commands. Only the venv activation
differs: `.venv\Scripts\activate` on Windows, `source .venv/bin/activate` on
macOS/Linux.

## 14. Reading a failure

```
FAIL: test_get_not_allowed (blogs.tests.CommentTests.test_get_not_allowed)
----------------------------------------------------------------------
Traceback (most recent call last):
  File ".../blogs/tests.py", line 247, in test_get_not_allowed
    self.assertEqual(self.client.get(self.add).status_code, 405)
AssertionError: 302 != 405
```

(illustrative output; line numbers will differ.) Read it bottom to top:

1. `AssertionError: 302 != 405`: first value is what you **got**, second is
   what you **expected**. Here the view redirected instead of returning
   "method not allowed".
2. The line above names the assertion that failed.
3. The header names the test; paste it into `manage.py test` to rerun it alone.

Two kinds of non-passing result:

| Label | Meaning |
|-------|---------|
| `FAIL` | an assertion was false: behaviour differs from what the test expects |
| `ERROR` | an exception was raised: a bug, a typo, a missing setting or a missing migration |

Debugging tips: `print(response.content.decode())` shows the page the test
got; `print(response.context)` shows template variables; add
`-v 2 --failfast` to focus.

## 15. Honest notes about this project's suite

**It is slow-ish.** Creating users runs password hashing (deliberately
expensive), and almost every test creates one or more users. Expect a couple of
minutes. `--keepdb` and `--parallel` help; so does running only the app you are
working on.

**The test database never touches your real server.** Django normally builds a
`test_<name>` database next to the configured one. With a hosted `DATABASE_URL`
(for example Supabase) that would mean running `CREATE DATABASE test_...` on a
remote server, which is slow and often not permitted, and it is risky to be one
mistake away from production data. So `config/settings.py` ends with a block that
detects a test run and swaps the database:

```python
if 'test' in sys.argv[1:2]:
    DATABASES = {'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': ':memory:'}}
    STORAGES['staticfiles'] = {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'}
```

`sys.argv[1:2]` is the sub-command typed after `manage.py`, so the swap happens
only for `manage.py test`. The suite runs on in-memory SQLite: fast, private to
the run, and independent of your `.env`. *Why the pattern is worth copying:* a
test run should not depend on, or be able to damage, whatever environment the
developer happens to have configured. The trade-off is that tests do not exercise
PostgreSQL-specific behaviour; run the suite against a local Postgres in CI if
that matters to you. (Note the check looks at `sys.argv`, so it does not apply if
you start tests some other way, such as `pytest`; configure that tool's settings
separately.)

**Cloudinary.** Uploads are mocked in `blogs/test_images.py`, so the suite does
not need a real `CLOUDINARY_URL`. Image *URLs* are built locally (no network)
once `cloudinary.config(...)` is called, which is why that test file does it in
`setUp`.

**Static files manifest.** In production `settings.py` selects
`whitenoise.storage.CompressedManifestStaticFilesStorage`. That storage looks up
every `{% static %}` file in a manifest (`staticfiles.json`) that only
`collectstatic` creates, and raises `ValueError: Missing staticfiles manifest
entry ...` if the entry is missing and `DEBUG` is `False` (tests always run with
`DEBUG=False`). The project's own templates do not use `{% static %}` (Tailwind
is loaded from a CDN), but **the Django admin's templates do**, so a test that
renders an admin page (for example `test_superuser_can_use_django_admin` in
`console/tests.py`) used to fail on a fresh checkout. The test block shown above
fixes it by switching to the plain `StaticFilesStorage` during `manage.py test`,
so no `collectstatic` is needed. (`staticfiles/`, the output folder, is in
`.gitignore`: it is generated, not source.) If you ever need the same idea for
one class only, `@override_settings(STORAGES=...)` does it locally.

**Environment-independent assertions.** `PasswordResetTests` builds its expected
text from the same setting the code uses:

```python
self.assertIn(f"{settings.SITE_URL}/accounts/reset/", mail.outbox[0].body)
```

It used to hard-code `http://localhost:8000/accounts/reset/`, which failed on any
machine whose `.env` set `SITE_URL` to an ngrok or production address even though
the code was right. The lesson: when the code reads a setting, the test should
read the same setting (or pin it with `@override_settings`) rather than assume a
default.

---

## Try it yourself

1. Run only the comment tests and read the output:
   ```bash
   python manage.py test blogs.tests.CommentTests -v 2
   ```
2. Break something on purpose. In `blogs/views.py`, inside `can_delete_comment`,
   change `or user_has_role(user, Role.ADMIN, Role.EDITOR)` to
   `or False`, rerun `python manage.py test blogs.tests.CommentTests` and watch
   `test_delete_rules_owner_moderator_stranger` fail. Revert the change.
3. Write your first test. Add this to `blogs/tests.py` and run it:
   ```python
   class AboutPageTests(TestCase):
       def test_about_page_loads(self):
           response = self.client.get(reverse("about"))
           self.assertEqual(response.status_code, 200)
   ```

## Common mistakes

| Symptom | Cause | Fix |
|---------|-------|-----|
| `Ran 0 tests` | file not named `test*.py`, or a `tests/` folder without `__init__.py` | rename the file or add `__init__.py` |
| A test passes alone but fails in the suite (or reverse) | shared state (module-level cache, `cloudinary.config`, data created at import time) | reset state in `setUp`; run with `--reverse` to find it |
| Emails expected after `save()` but `mail.outbox` is empty | the send happens in `transaction.on_commit` | wrap in `with self.captureOnCommitCallbacks(execute=True):` |
| Object still has old values after the view changed it | Python variable is stale | call `obj.refresh_from_db()` |
| POST returns 403 about CSRF | you used `Client(enforce_csrf_checks=True)` | remove it; the default test client skips CSRF |
| `ValueError: Missing staticfiles manifest entry` | manifest storage and no `collectstatic` (only outside `manage.py test`, which uses plain static storage) | run `collectstatic`, or check you are running via `manage.py test` |
| API test gets 401 although you called `force_login` | the API is JWT-only; sessions do not authenticate it | send `HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(user).access_token}"` or use `APIClient.force_authenticate` |
| Mock is never called / real network is hit | patched the wrong name | patch where the code looks it up (`payments.mpesa.requests`) |
| `permission denied to create database` | tests are running against a hosted database (not through `manage.py test`, which forces in-memory SQLite) | run tests with `python manage.py test`, or point your runner at a local database |
| `AssertionError: 302 != 200` | the view redirected (often to login) | `force_login`, or use `follow=True` |
| `assertContains` fails on text with `<` or `'` | the template escaped it (`&lt;`, `&#x27;`) | assert on the escaped form |

## Exercises

1. **Easy.** Write a test that an anonymous visitor can open `home`, `about`
   and `contact` (loop over the names with `subTest`).
2. **Easy.** Add an assertion to `test_like_toggles_and_counts` that the third
   POST adds the like back (count returns to 1).
3. **Medium.** Write a test that a user whose role is `viewer` gets a 403 from
   `add_blog` and that no `Article` is created.
4. **Medium.** In `payments`, write a test using `mock.patch` where Safaricom
   answers with a non-zero `ResponseCode`; assert the payment ends `failed`.
   (Read `payments/mpesa.py` first to see what it raises.)
5. **Harder.** `PasswordResetTests` now reads `settings.SITE_URL`. Pin it
   instead with `@override_settings(SITE_URL="https://example.test")` and check
   that the emailed link changes with it. That proves the link is built from the
   setting and not from the request.
6. **Harder.** Write a test for the Reset button of the calorie counter that
   posts `{'action': 'reset'}` and also checks that entries from *yesterday*
   (create a `Food` with `consumed_on` set to yesterday) are not deleted. Compare
   with `CalorieCounterTests` in `blogs/test_email_maps.py`.
7. **Harder.** Add a test for `TRUST_X_FORWARDED_FOR`: with `@override_settings(TRUST_X_FORWARDED_FOR=False)` and a `RequestFactory` request carrying `HTTP_X_FORWARDED_FOR="1.2.3.4"`, `_client_ip` must return `REMOTE_ADDR`; flip the setting and it must return `1.2.3.4`.

## Recap

- Tests run on a throwaway database inside a rolled-back transaction per test.
- `self.client` plus `reverse()` plus `force_login()` is the core of nearly
  every view test.
- Test the unhappy path (anonymous, wrong role, bad input, wrong method,
  missing object) as carefully as the happy path.
- `mail.outbox`, `override_settings` and `captureOnCommitCallbacks` make
  email, configuration and signals testable.
- Mock only at the boundary with the outside world, and patch the name where it
  is used.
- Run subsets while developing (`manage.py test app.module.Class.method`), the
  full suite before you commit.
- Make the suite independent of the environment: `settings.py` forces in-memory SQLite and plain static storage during `manage.py test`, and assertions read `settings.SITE_URL` instead of assuming a default.
- A JWT-only API needs a Bearer token in tests (`RefreshToken.for_user(user).access_token`), not `force_login`.

## Next

Continue with [10-engagement-comments-and-uploads.md](10-engagement-comments-and-uploads.md),
the features most of these tests were written for. Back to the docs index:
[README.md](../README.md).
