# 08 - Middleware and Signals

Lesson 17 (with the middleware part of lesson 16). Two Django features let you run code
"around" your views without editing every view:

- **Middleware** wraps every request and response.
- **Signals** react to events (a model was saved, a user logged in).

Both are powerful, both are *implicit* (the code runs without anyone calling it), and both
can surprise you. This guide teaches how they work and how this project uses them.

## What you will learn

- The request/response "onion" and how `MIDDLEWARE` order matters.
- How to write middleware: `__init__(get_response)` and `__call__(request)`.
- The project's `RoleAccessMiddleware` (URL-prefix role rules from `ROLE_PROTECTED_PATHS`) and `LastSeenMiddleware` (throttled "last seen" stamp).
- What signals are, how `@receiver` works, and why `apps.py` imports the signals module in `ready()`.
- The project's signals: automatic `Profile` creation, role to group sync, the login/logout/failed-login audit log, and subscriber emails when an article is published (with `transaction.on_commit`).
- The `pre_save` "remember the previous state" pattern.
- Gotchas: fixtures and `raw=True`, duplicate rows, heavy work in signals, testing.
- When to use a decorator, middleware, a signal or a template filter.

## Prerequisites

- [03 - URLs, views and templates](03-urls-views-and-templates.md) (request/response cycle).
- [06 - Authentication](06-authentication.md) (`request.user`, login signals mentioned there).
- Basic Python: classes, `__call__`, decorators.

---

## 1. Middleware: the onion

Middleware is a chain of classes that each get a chance to act **before** the view
(on the way in) and **after** it (on the way out).

```
        request                                              response
           |                                                     ^
           v                                                     |
 +--------------------- SecurityMiddleware ---------------------+
 |  +------------------ WhiteNoise ---------------------------+ |
 |  |  +--------------- SessionMiddleware -----------------+  | |
 |  |  |  +------------ AuthenticationMiddleware --------+ |  | |
 |  |  |  |   +-------- RoleAccessMiddleware ---------+  | |  | |
 |  |  |  |   |   +---- LastSeenMiddleware ---------+ |  | |  | |
 |  |  |  |   |   |                                 | |  | |  | |
 |  |  |  |   |   |            VIEW                 | |  | |  | |
 |  |  |  |   |   +---------------------------------+ |  | |  | |
 |  |  |  |   +---------------------------------------+  | |  | |
 |  |  |  +----------------------------------------------+ |  | |
 |  |  +---------------------------------------------------+  | |
 |  +---------------------------------------------------------+ |
 +--------------------------------------------------------------+
```

A middleware can:

1. Modify the `request` and pass it inward (`return self.get_response(request)`).
2. **Short-circuit**: return a response itself (a redirect, a 403) and the view never runs.
3. Modify the `response` on the way out.

### Order matters

From `config/settings.py`:

```python
MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    "whitenoise.middleware.WhiteNoiseMiddleware",
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'allauth.account.middleware.AccountMiddleware',
    'accounts.middleware.RoleAccessMiddleware',
    'accounts.middleware.LastSeenMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]
```

Requests travel **top to bottom**, responses **bottom to top**. Our two middleware sit *after*
`AuthenticationMiddleware` on purpose: they read `request.user`, which only exists once
`SessionMiddleware` and `AuthenticationMiddleware` have run. Put them above and you get
`AttributeError: 'WSGIRequest' object has no attribute 'user'`.

### The shape of a middleware class

```python
class SimpleTimerMiddleware:            # illustrative, not in the repo
    def __init__(self, get_response):   # called once, at server start
        self.get_response = get_response

    def __call__(self, request):        # called for every request
        # ... code before the view ...
        response = self.get_response(request)
        # ... code after the view ...
        return response
```

- `__init__` receives the *next* layer (`get_response`) and runs once.
- `__call__` runs per request and is where the logic lives.
- Remember to **return** a response.

Register it by adding its dotted path to `MIDDLEWARE`.

## 2. `RoleAccessMiddleware`: protect URL prefixes with one line of config

Problem: you want everything under `/manage/` to be admin-only. Decorating each view works but
a forgotten decorator is a security hole. A middleware rule protects a whole section at once.

`accounts/middleware.py`:

```python
class RoleAccessMiddleware:
    """Enforce role rules by URL prefix, before the view runs.

    Configure in settings.py::

        ROLE_PROTECTED_PATHS = {"/accounts/users/": ("admin",)}

    This is a safety net on top of the per-view decorators: protecting a whole
    section needs one line of config instead of a decorator on every view.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        allowed = self._roles_for(request.path_info)
        if allowed is not None:
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            if not user_has_role(request.user, *allowed):
                return render(request, "403.html", status=403)
        return self.get_response(request)

    @staticmethod
    def _roles_for(path):
        """Roles for the longest configured prefix matching `path`, else None."""
        rules = getattr(settings, "ROLE_PROTECTED_PATHS", {})
        matches = [prefix for prefix in rules if path.startswith(prefix)]
        return rules[max(matches, key=len)] if matches else None
```

And the configuration in `config/settings.py`:

```python
ROLE_PROTECTED_PATHS = {
    '/accounts/users/': ('admin',),
    '/manage/': ('admin',),
    '/blogs/add/': ('admin', 'editor', 'author'),
    '/dashboard/': ('admin', 'editor', 'author', 'viewer'),
}
```

How a request is decided:

| Request path | Matching prefix | Anonymous | Viewer | Admin |
|--------------|-----------------|-----------|--------|-------|
| `/` | none | passes through | passes | passes |
| `/blogs/add/` | `/blogs/add/` | redirect to login with `?next=` | 403 page | passes |
| `/manage/users/` | `/manage/` | redirect to login | 403 page | passes |

Details worth noticing:

- **Longest prefix wins** (`max(matches, key=len)`), so you can protect `/manage/` for admins and later carve out a more specific path.
- Anonymous users get `redirect_to_login(request.get_full_path())`: the same `?next=` behaviour as `@login_required` ([guide 06](06-authentication.md)).
- A logged-in user without the role gets a rendered `403.html` with status 403 (not a redirect).
- `user_has_role` (in `accounts/permissions.py`) caches the role on the user object (`_role_cache`) so the database is hit once per request even when a view or template also checks.
- Superusers pass every check.

It is a **safety net**, not a replacement for per-view checks: URL prefixes can be bypassed by a refactor that moves a view to a new URL. Defence in depth (middleware + decorators + template filter + DRF permissions) is described in [rbac.md](rbac.md); this guide does not repeat it.

## 3. `LastSeenMiddleware`: a cheap "last active" timestamp

```python
class LastSeenMiddleware:
    """Stamp Profile.last_seen for logged-in users, at most once per interval.

    The throttle keeps this to roughly one extra UPDATE per user every
    LAST_SEEN_INTERVAL seconds instead of one per request.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            interval = getattr(settings, "LAST_SEEN_INTERVAL", 300)
            cutoff = timezone.now() - timedelta(seconds=interval)
            Profile.objects.filter(user=user).filter(
                Q(last_seen__isnull=True) | Q(last_seen__lt=cutoff)
            ).update(last_seen=timezone.now())
        return self.get_response(request)
```

Lessons from this small class:

- **Throttling.** Writing to the database on *every* request (including each image or API call) would be wasteful. The filter only matches rows whose `last_seen` is empty or older than `LAST_SEEN_INTERVAL` (300 seconds, set in `settings.py`), so the `UPDATE` affects zero rows most of the time.
- **`.filter(...).update(...)`** is a single SQL statement and does **not** call `save()`, so it does not trigger `pre_save` / `post_save` signals. That is intentional: without it, every page view would fire the role-sync signal from section 6.
- `getattr(request, "user", None)` is defensive in case the middleware is ever misordered.
- It runs the update *before* the view. If you only wanted to record successful responses you would do the work after `self.get_response(request)` instead.

## 4. Signals: events you can listen to

A **signal** is Django's publish/subscribe system. Some code calls `signal.send(...)`;
any number of **receivers** registered for that signal run. The sender does not know who listens.

Built-in signals you will use most:

| Signal | Fires | Used here |
|--------|-------|-----------|
| `pre_save` / `post_save` | before / after `Model.save()` | Profile creation, role sync, publish emails |
| `pre_delete` / `post_delete` | around deletion | not used |
| `user_logged_in`, `user_logged_out`, `user_login_failed` | auth events | audit log |
| `m2m_changed` | many-to-many edits | not used |

Anatomy of a receiver:

```python
from django.db.models.signals import post_save
from django.dispatch import receiver

@receiver(post_save, sender=SomeModel)
def my_handler(sender, instance, created, **kwargs):   # illustrative
    if created:
        ...
```

- `sender` restricts the receiver to one model.
- `instance` is the object that was saved; `created` is `True` for an INSERT, `False` for an UPDATE.
- Always accept `**kwargs`: Django may add arguments (like `raw`, `using`, `update_fields`).

### Registering receivers: `apps.py`

Decorating a function only registers it **when the module is imported**. Nothing imports `signals.py`
automatically, so each app's `AppConfig.ready()` does it. `accounts/apps.py`:

```python
class AccountsConfig(AppConfig):
    name = 'accounts'

    def ready(self):
        from . import signals  # noqa: F401  (registers the receivers)
```

`blogs/apps.py` is identical for `blogs.signals`. The import is inside `ready()` to avoid
touching models before the app registry is loaded. If you forget this, the signals silently never fire.

## 5. Signal 1 - create a `Profile` for every user

```python
@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def create_profile(sender, instance, created, raw=False, **kwargs):
    """Every new user gets a Profile automatically (not while loading fixtures: they carry their own)."""
    if created and not raw:
        Profile.objects.get_or_create(user=instance)
```

Explained in [guide 06](06-authentication.md). Note it uses `get_or_create` so a race or a second call is harmless, and that it returns early when `raw=True` (section 9.1).
`sender=settings.AUTH_USER_MODEL` is a string; `@receiver` accepts it, which keeps the code valid if the user model is ever swapped.

## 6. Signals 2 and 3 - role to group sync, and "remember the previous state"

Roles live in `Profile.role`, but the REST API's permission class checks Django **groups**.
So every time a profile is saved, groups are brought in line ([rbac.md](rbac.md) explains the roles).

```python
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
```

### The `pre_save` "remember the previous state" pattern

Inside `post_save` the old value is gone: the row already has the new one. If you need to know *what changed*,
read the old value in `pre_save`, stash it on the instance, and use it in `post_save`:

```
 profile.role = "editor"; profile.save()
        |
        v
 pre_save   -> query DB: old role is "viewer"   -> instance._previous_role = "viewer"
        |
   (INSERT/UPDATE happens)
        |
        v
 post_save  -> previous = "viewer", now = "editor"  -> write AuditLog "viewer -> editor"
```

The same pattern appears in `blogs/signals.py` for "was this article already published?" (section 8).
The cost is one extra `SELECT` per save; for rarely-saved models this is fine.

Notes on `sync_role_groups`:

- It computes `wanted` and `current` as sets, then only removes and adds the difference (idempotent: running it twice changes nothing).
- Only groups in `MANAGED_GROUPS` are touched, so manually-assigned unrelated groups are left alone.
- The audit row is written only for an *update where the role actually changed* (`not created and previous and previous != instance.role`).

## 7. Signals 4-6 - the audit trail

Django's auth system sends its own signals. `accounts/signals.py` records them:

```python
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
```

Why signals are perfect here: logins happen in many places (password form, 2FA verify step,
`register`, Google login, the test client). You hook the *event* once instead of editing each path.

Points to teach:

- `request` can be `None` (for example, when `login` is invoked programmatically), hence the guard in `_client_ip`.
- `credentials` in `user_login_failed` holds what was submitted; passwords are **scrubbed** by Django before the signal. We store only the first 150 characters of the username.
- `X-Forwarded-For` is just a header, so any client can forge it. *What was wrong:* `_client_ip` used to believe it unconditionally, so a visitor could write any IP they liked into the audit log. *How it is fixed:* the header is only read when `settings.TRUST_X_FORWARDED_FOR` is `True` (default `False`, from `.env`); otherwise the address of the real connection, `REMOTE_ADDR`, is used. *Why a setting?* Behind a load balancer `REMOTE_ADDR` is the balancer's address, so there you do want the header, but only because your own proxy overwrites it. Even then, treat the IP as informational ([12 - Deployment and security](12-deployment-and-security.md)).
- Two-factor logins are logged only when the second step succeeds, because `login()` is only called then ([guide 07](07-social-login-and-two-factor.md)).
- The admin dashboard (lesson 21, [11 - Admin dashboard](11-admin-dashboard.md)) shows this log. The `account_status` event is written directly by `console/views.py`, not by a signal.

## 8. Signal 7 - email subscribers when an article is published

`blogs/signals.py` in full:

```python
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
```

Decision table:

| Before save | After save | Email sent? |
|-------------|------------|-------------|
| new article, `is_published=True` | published | yes |
| new article, draft | draft | no |
| existing draft | published | **yes** (first time published) |
| existing published | still published (edited) | no (`_was_published` is True) |

### Why `transaction.on_commit`?

If the signal sent mail immediately and the surrounding transaction later rolled back, subscribers
would receive an email about an article that does not exist. `transaction.on_commit(callback)` defers the callback until the
transaction has really committed (and runs immediately when no transaction is active).

```
 BEGIN
   INSERT article ...
   post_save fires  -> on_commit(send)  (queued, not sent)
 COMMIT   --------------> now send emails
 (or ROLLBACK --------> queued callback is discarded)
```

In tests, `TestCase` wraps each test in a transaction that is rolled back, so `on_commit` callbacks do not
run unless you use `self.captureOnCommitCallbacks(execute=True)`. Look at how `blogs/tests.py` handles this
if you extend these tests; see [09 - Testing](09-testing.md).

Other design points: `lambda: _send_notifications(instance)` runs later, so it re-queries subscribers at send time;
`send_mass_mail` opens one SMTP connection for all messages; `fail_silently=True` makes a mail outage not break saving
an article (but also hides errors). How mail backends and SMTP settings work is in [integrations.md](integrations.md).

## 9. Gotchas

### 9.1 Signals and fixtures (`loaddata`, `raw=True`)

When Django loads a fixture, it saves each object with `raw=True` and **still fires `post_save`**.
A handler that ignores `raw` therefore misbehaves while loading data. Three things used to go wrong here:

1. `create_profile` ran for the `User` from the fixture and created an empty Profile. Then the fixture's own `Profile` row for the same user collided with it (`IntegrityError: UNIQUE constraint failed`) or overwrote it.
2. `sync_role_groups` ran for each loaded `Profile` and reshuffled group memberships, although the fixture already contains them (and the related rows may not even be loaded yet).
3. `notify_subscribers` ran for each loaded published `Article` and emailed every subscriber, a very nasty surprise when restoring a backup or copying data to a new database.

*How it is fixed.* The standard defence is to skip the handler for raw saves, and all three receivers now do:

```python
def create_profile(sender, instance, created, raw=False, **kwargs):
    if created and not raw:
        Profile.objects.get_or_create(user=instance)

def sync_role_groups(sender, instance, created, raw=False, **kwargs):
    if raw:      # loaddata supplies the group memberships itself
        return
    ...

def notify_subscribers(sender, instance, raw=False, **kwargs):
    if raw:      # loading fixtures/dumps must never email anyone
        return
    ...
```

*Why.* With `raw=True` the data is already complete and is the source of truth, so a handler should not add, change or announce anything. The related rule: with `raw=True` never touch other tables in the handler, because related fixture rows may not be loaded yet.

While we are in `sync_role_groups`, a second bug was fixed: it used `Group.objects.get(name=name)` to find groups to remove, which raises `DoesNotExist` if someone deleted that group. It now uses `Group.objects.filter(name__in=...)` and removes whatever it finds, so a missing group is simply nothing to remove. Rule of thumb: `get()` when absence is an error, `filter()` when absence is fine.

The project proves the fix with a test, `LoadDataSignalTests` in `accounts/tests/test_rbac.py`. It dumps a user, profile and article with `serializers.serialize`, deletes them, reloads them with `serializers.deserialize(...)` and `obj.save()` (the same path as `manage.py loaddata`, so `raw=True`), then asserts the role survived, there is exactly one article, and `mail.outbox` is empty. See [guide 09](09-testing.md).

Moving data between databases (for example SQLite to PostgreSQL with `dumpdata` / `loaddata`)
is when this matters most. The signal traps are fixed in code, but other loaddata advice still applies (primary-key collisions and sequence resets are covered in [guide 12](12-deployment-and-security.md)). As belt and braces you can still exclude auto-created tables with
`dumpdata --exclude auth.permission --exclude contenttypes`.
See [01](01-project-setup-and-settings.md) and [12](12-deployment-and-security.md) for database notes.

### 9.2 Duplicate Profile creation

`Profile.objects.create(user=...)` after the signal has already created one raises `IntegrityError`.
That is why the project uses `get_or_create` in the signal, in the `profile` view, and in the data migration pattern. Prefer `get_or_create` whenever "it may already exist".

### 9.3 `update()`, `bulk_create()` and raw SQL skip signals

`QuerySet.update()` (used by `LastSeenMiddleware`), `bulk_create`, `bulk_update` and `delete()` on querysets do not call `save()`, so `pre_save`/`post_save` do not fire (querysets `delete()` does fire `delete` signals). If role changes are ever made with `Profile.objects.filter(...).update(role=...)`,
groups will **not** be synced and no audit row is written. Change roles with `profile.save()`.

### 9.4 Signals are implicit: document them

Nothing at the call site says `user.save()` creates a profile and `profile.save()` edits groups and writes a log.
A new developer can lose an afternoon. Keep each app's receivers together in one `signals.py`, give them
docstrings (as here), mention them in `rbac.md`/guides, and test them.

### 9.5 Keep signal handlers light

Signal handlers run **synchronously inside the request**. `sync_role_groups` does a handful of small queries; that's fine.
Sending thousands of emails, calling slow third-party APIs, or generating images inside a handler delays the response
and can fail the save. The publish-notification handler is already borderline: `send_mass_mail` runs in the request after commit.
For big lists move it to a background worker (Celery, Django-Q, or a management command run by cron).

### 9.6 Avoid infinite loops

If a `post_save` receiver saves the same model again, it triggers itself. Use `update_fields`, `update()`, or a guard flag. Our receivers write to *different* models (`AuditLog`, groups) so they do not loop.

### 9.7 Other tips

- Receivers must be importable: a typo in `signals.py` crashes startup (good: you notice).
- `dispatch_uid="unique-string"` in `@receiver(...)` prevents double registration if a module is imported under two paths.
- When two receivers listen to the same event their order is registration order; do not depend on it.

## 10. Decorator vs middleware vs signal vs template filter

| Tool | Runs | Scope | Good for | Where in this project |
|------|------|-------|----------|-----------------------|
| **View decorator** (`@role_required`, `@login_required`) | when that view is called | one view | explicit per-view rules, clear in the code you read | `accounts/decorators.py` |
| **Mixin** (`RoleRequiredMixin`) | class-based views' `dispatch` | one CBV | same as decorator for CBVs | `accounts/decorators.py` |
| **Middleware** | every request, before/after views | whole site or URL prefix | cross-cutting rules (security, headers, sessions, timing, path-based access) | `accounts/middleware.py` |
| **Signal** | when something happens (save, login) | any code path that raises the event | side effects that must happen however the event was triggered | `accounts/signals.py`, `blogs/signals.py` |
| **Template filter** | during rendering | one template expression | showing/hiding UI (never a security control by itself) | `accounts/templatetags/role_tags.py` (`has_role`) |

The decorator from `accounts/decorators.py`:

```python
def role_required(*roles):
    """Function-view decorator: anonymous -> login page, wrong role -> 403."""

    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            if not user_has_role(request.user, *roles):
                raise PermissionDenied
            return view(request, *args, **kwargs)

        return wrapper

    return decorator
```

Rules of thumb:

1. Need to **block or redirect** a request? Decorator (one view) or middleware (many URLs).
2. Need to **do something extra after an event**, regardless of which view caused it? Signal.
3. Need to **alter what the page shows**? Template filter or tag, but also enforce on the server.
4. If a reader of the view cannot see the behaviour, prefer the explicit tool (decorator) over the implicit one (middleware/signal) unless the cross-cutting benefit is real.

Full RBAC design (roles, matrix, filter usage) lives in [rbac.md](rbac.md).

## 11. Try it yourself

Activate the virtualenv first (`.venv\Scripts\activate` on Windows, `source .venv/bin/activate` on macOS/Linux).

1. **See middleware in action.** Start the server (`python manage.py runserver`), log out, and open `http://127.0.0.1:8000/manage/`. You are redirected to `/accounts/login/?next=/manage/`. Log in as a viewer: you get the 403 page. Log in as an admin: you get the dashboard.
2. **Print the order.** In a shell:

```bash
python manage.py shell -c "from django.conf import settings; print('\n'.join(settings.MIDDLEWARE))"
```

3. **Watch `last_seen`.** After logging in and browsing, run:

```python
from accounts.models import Profile
Profile.objects.values_list("user__username", "last_seen")
```

   Refresh pages for a minute: the value does not change (throttle). Set `LAST_SEEN_INTERVAL = 5` temporarily and watch it move.
4. **Trigger the signals.** In the shell:

```python
from django.contrib.auth import get_user_model
from accounts.models import AuditLog
U = get_user_model()
u = U.objects.create_user("sigtest", "sig@example.com", "S3cure-pass-phrase!")
print(u.profile, list(u.groups.values_list("name", flat=True)))   # profile exists; group "Viewer"
u.profile.role = "editor"; u.profile.save()
print(list(u.groups.values_list("name", flat=True)))               # now "Editor"
print(AuditLog.objects.filter(user=u).values_list("event", "detail"))  # role_changed: viewer -> editor
u.delete()
```

5. **Publish email.** With the default console email backend in development, create a draft article and a `Subscriber` in the admin, tick "published" and save: the email text prints in the server console. Save again: nothing is sent.
6. **Run the tests:**

```bash
python manage.py test accounts.tests.test_rbac blogs
```

## 12. Common mistakes

| Symptom | Cause | Fix |
|---------|-------|-----|
| `'WSGIRequest' object has no attribute 'user'` | Middleware listed above `AuthenticationMiddleware` | Move it below the auth middleware |
| Middleware never runs / "Module not found" at startup | Wrong dotted path in `MIDDLEWARE` | Use `app.module.ClassName` |
| Page loads blank / returns `None` error "didn't return an HttpResponse" | `__call__` forgot `return self.get_response(request)` | Always return a response |
| Signal never fires | `signals.py` not imported in `ready()`, or the app is not in `INSTALLED_APPS` as its config | Add the import in `AppConfig.ready()` |
| Signal fires twice | Module imported under two names, or receiver registered twice | Use `dispatch_uid` |
| `RecursionError` in a `post_save` handler | Handler saves the same model | Use `update()`/`update_fields` or a guard |
| `IntegrityError` creating a Profile | Signal already created it | Use `get_or_create` |
| `loaddata` fails on unique Profile, or emails subscribers | A receiver ignores `raw=True` (fixed here in `create_profile`, `sync_role_groups`, `notify_subscribers`) | Take `raw=False` in the receiver and return early when it is `True` |
| `Group.DoesNotExist` when a role changes | Handler used `Group.objects.get(...)` for a group that was deleted | Use `filter()` (as `sync_role_groups` now does) |
| Audit log shows a made-up IP | Header `X-Forwarded-For` forged by the client | Leave `TRUST_X_FORWARDED_FOR=False` unless a proxy you control sets it |
| Role changed in code, groups unchanged | Used `QuerySet.update()` which skips signals | Call `profile.save()` |
| Emails not sent in a test | `on_commit` callbacks do not run in `TestCase` transactions | `with self.captureOnCommitCallbacks(execute=True):` |
| Everyone gets 403 on a path | Prefix in `ROLE_PROTECTED_PATHS` is broader than intended (longest prefix wins) | Check prefixes and trailing slashes |
| A role rule works in the browser but not for the API | Middleware matches URL prefixes only; DRF has its own permission classes | Add the DRF permission ([05 - REST API](05-rest-api.md)) |

## 13. Exercises

1. **Read.** Without running anything, predict which `AuditLog` rows are created when a viewer logs in with a wrong password, then the right one, then logs out. Verify in the shell.
2. **Config.** Add `'/payments/': ('admin', 'editor', 'author', 'viewer')` to `ROLE_PROTECTED_PATHS` only if the app has private payment pages; otherwise add a rule for `/api/private/` and confirm the longest-prefix behaviour with a test.
3. **Middleware.** Write a `RequestTimingMiddleware` that measures time around `self.get_response(request)` and adds an `X-Response-Time-ms` header. Register it first in the list, and then last; does the measured time differ? Why?
4. **Signal.** Add a `post_save` receiver on `Comment` (see [10 - Engagement, comments and uploads](10-engagement-comments-and-uploads.md)) that prints a log line. Then convert it to `transaction.on_commit`. Add a test using `captureOnCommitCallbacks`.
5. **Prove the hardening.** The three receivers now return early on `raw=True`. Without looking at `LoadDataSignalTests`, write your own test that dumps a user with a profile (`serializers.serialize("json", ...)`), deletes them, loads the JSON back with `serializers.deserialize` and checks there is exactly one Profile. Then temporarily remove the `not raw` guard from `create_profile` and watch the test fail. As an extension, write a test for `TRUST_X_FORWARDED_FOR` using `override_settings` and `RequestFactory` that checks `_client_ip` ignores a forged header by default.

## 14. Recap

- Middleware wraps every request in an onion; order in `MIDDLEWARE` matters; a class needs `__init__(get_response)` and `__call__(request)`.
- `RoleAccessMiddleware` enforces role rules by URL prefix from `ROLE_PROTECTED_PATHS` (longest prefix wins, anonymous goes to login, wrong role gets 403). `LastSeenMiddleware` throttles a cheap `UPDATE`.
- Signals decouple "something happened" from "what to do about it". Register them via `@receiver` and import the module in `AppConfig.ready()`.
- The project uses signals for profile creation, role-group sync, the login/logout/failed-login audit log and subscriber emails.
- `pre_save` + `post_save` together let you detect *changes* (previous role, previous publish state).
- Use `transaction.on_commit` for side effects that must only happen if the data was really saved.
- Receivers must honour `raw=True` (fixtures): `create_profile`, `sync_role_groups` and `notify_subscribers` return early, so loading data never duplicates profiles, reshuffles groups or sends email. Likewise `_client_ip` only trusts `X-Forwarded-For` when `TRUST_X_FORWARDED_FOR` is on.
- Watch for duplicate creation, queryset `update()` skipping signals, slow handlers, and the hidden nature of signals.
- Choose the tool by purpose: decorator for one view, middleware for many URLs, signal for side effects, template filter for display only.

## Next

Continue with [09 - Testing](09-testing.md).
