# 11 - The Django Admin and the Custom `/manage/` Dashboard (Lesson 21)

Every site needs a back office: somewhere to review new users, publish or
remove articles, delete spam comments and check who logged in. Django gives you
one for free (the **admin**). This project also builds its own (the **console**
at `/manage/`). This guide explains both, why we use two, how access is locked
down, and how to build searchable, paginated list pages yourself.

## What you will learn

- What the built-in Django admin is and what it is good (and bad) at.
- Why `is_staff` alone must not decide who enters the admin, and how
  `SuperuserAdminSite` and `SuperuserAdminConfig` restrict it to superusers.
- How the custom `console` app is organised: URLs, views, templates.
- How access is gated twice: URL-prefix middleware (`ROLE_PROTECTED_PATHS`) and
  a decorator on each view.
- The recipe for a list page with search, filters and pagination
  (`_paginate`, `_pagination.html`).
- How POST-only action views, safe redirects and the audit log fit together.

## Prerequisites

- [02-models-migrations-and-admin.md](02-models-migrations-and-admin.md)
  (registering models in the admin).
- [rbac.md](rbac.md) (roles and decorators) and
  [08-middleware-and-signals.md](08-middleware-and-signals.md) (role middleware,
  audit signals).
- [03-urls-views-and-templates.md](03-urls-views-and-templates.md).

---

## 1. Two back offices, two jobs

| | Django admin (`/admin/`) | Custom console (`/manage/`) |
|---|--------------------------|-----------------------------|
| Built by | Django, automatically from your models | us, by hand (`console/` app) |
| Audience | developers, **superusers** | people with the project's `admin` **role** |
| Strength | full CRUD on every table in minutes | friendly, focused screens with our business rules |
| Weakness | exposes raw tables; one wrong click can break data | only does what we coded |
| Who gets in | `is_superuser` and active | `Profile.role == "admin"` (or superuser) |

Think of `/admin/` as the **engine room** and `/manage/` as the **front desk**.
Day-to-day staff should never need the engine room.

## 2. The Django admin in 60 seconds

Registering a model gives you list, search, add, edit and delete screens.
From `blogs/admin.py`:

```python
admin.site.register(Article)
admin.site.register(Author)
admin.site.register(Subscriber)
```

You can customise a model's screens with a `ModelAdmin`. From
`accounts/admin.py` (the audit log is shown read-only):

```python
@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "event", "username", "ip_address", "detail")
    list_filter = ("event",)
    search_fields = ("username", "ip_address")
    readonly_fields = [f.name for f in AuditLog._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
```

Same file: the user screen gets the `Profile` embedded as an inline, and the
TOTP secret is excluded so even a superuser cannot read other people's
two-factor secrets on screen:

```python
class ProfileInline(admin.StackedInline):
    model = Profile
    can_delete = False
    exclude = ("totp_secret",)   # never display the secret
    readonly_fields = ("last_seen",)
```

Create the first superuser (the only kind that can enter our admin):

```bash
python manage.py createsuperuser
```

## 3. Why `is_staff` is not enough

Django's default rule for the admin is: *active and `is_staff`*. That is a
problem for this project. Think about what `is_staff` means: "may log into the
admin site". A staff user who has been given model permissions can edit
**any** table: users, roles, payments. But in this project the `admin` **role**
(see [rbac.md](rbac.md)) is meant for people who manage content and users
through the safe dashboard. If someone with that role also has `is_staff` ticked
(for example, left over from an earlier lesson), they would silently gain the
engine room too.

So the rule is changed: **only superusers enter `/admin/`.** Two small classes
do it.

`accounts/admin_site.py`:

```python
from django.contrib.admin import AdminSite


class SuperuserAdminSite(AdminSite):
    """The Django admin is reserved for superusers.

    Day-to-day management (users, roles, articles, subscribers) happens in the
    custom dashboard at /manage/ for the `admin` role; staff status alone no
    longer grants access to /admin/.
    """

    def has_permission(self, request):
        return bool(request.user.is_active and request.user.is_superuser)
```

`has_permission` is the single method every admin page asks: "may this request
use the admin?". We override it to check `is_superuser`.

`accounts/admin_config.py` tells Django to use that site class instead of the
default:

```python
from django.contrib.admin.apps import AdminConfig


class SuperuserAdminConfig(AdminConfig):
    """django.contrib.admin with SuperuserAdminSite as the default site.

    Kept out of accounts/apps.py: Django allows only one AppConfig per module.
    """

    default_site = 'accounts.admin_site.SuperuserAdminSite'
```

and `config/settings.py` swaps it into `INSTALLED_APPS` in place of the plain
`django.contrib.admin`:

```python
INSTALLED_APPS = [
    'accounts.admin_config.SuperuserAdminConfig',   # django.contrib.admin, superusers only
    'django.contrib.auth',
    ...
```

Everything else is unchanged: `admin.site.register(...)` and `@admin.register`
now attach to our `SuperuserAdminSite` automatically, and `config/urls.py` keeps
`path('admin/', admin.site.urls)`.

```
request /admin/...
      |
      v
SuperuserAdminSite.has_permission(request)
      |-- active superuser? -- yes --> admin pages
      '-- no ----------------------> redirect to the admin login
```

The test that proves it (`console/tests.py`):

```python
    def test_staff_admin_role_and_regular_users_cannot_use_django_admin(self):
        staff_admin = make_user("staffer", Role.ADMIN, is_staff=True)
        for user in (staff_admin, make_user("plain")):
            self.client.force_login(user)
            response = self.client.get("/admin/", follow=True)
            self.assertNotContains(response, "Site administration")
            self.assertEqual(self.client.get("/admin/auth/user/").status_code, 302)
```

Note the user in this test has **both** the `admin` role and `is_staff=True`
and still cannot get in.

---

## 4. The `console` app

A Django app is just a folder. This one has no models of its own; it only
presents other apps' data.

```
console/
  apps.py
  urls.py                       12 routes
  views.py                      one function per page or action
  tests.py
  templates/console/
      base.html                 sidebar layout shared by all pages
      home.html                 overview cards
      users.html articles.html comments.html subscribers.html activity.html
      _pagination.html          reusable "Page 2 of 5 / Previous / Next"
```

It is mounted in `config/urls.py` with `path('manage/', include('console.urls'))`
and listed in `INSTALLED_APPS`.

### 4.1 URLs (`console/urls.py`)

```python
urlpatterns = [
    path('', views.home, name='console_home'),
    path('users/', views.users, name='console_users'),
    path('users/<int:pk>/active/', views.user_toggle_active, name='console_user_toggle_active'),
    path('articles/', views.articles, name='console_articles'),
    path('articles/<int:pk>/publish/', views.article_toggle_publish, name='console_article_toggle_publish'),
    path('articles/<int:pk>/delete/', views.article_delete, name='console_article_delete'),
    path('comments/', views.comments, name='console_comments'),
    path('comments/<int:pk>/delete/', views.comment_delete, name='console_comment_delete'),
    path('subscribers/', views.subscribers, name='console_subscribers'),
    path('subscribers/export/', views.subscribers_export, name='console_subscribers_export'),
    path('subscribers/<int:pk>/delete/', views.subscriber_delete, name='console_subscriber_delete'),
    path('activity/', views.activity, name='console_activity'),
]
```

A useful convention: **list pages are GET, actions are POST** and get their own
URL (`.../delete/`, `.../publish/`). Names are prefixed `console_` so they never
collide with other apps.

### 4.2 Two layers of access control

Access to this section is protected twice, deliberately:

**Layer 1: URL prefix in the middleware.** `config/settings.py`:

```python
ROLE_PROTECTED_PATHS = {
    '/accounts/users/': ('admin',),
    '/manage/': ('admin',),
    '/blogs/add/': ('admin', 'editor', 'author'),
    '/dashboard/': ('admin', 'editor', 'author', 'viewer'),
}
```

`accounts.middleware.RoleAccessMiddleware` checks the path **before any view
runs**: anonymous goes to login, wrong role gets a `403` page. The longest
matching prefix wins. One line protects every present and future page under
`/manage/`.

**Layer 2: a decorator on every view.** `console/views.py`:

```python
from accounts.decorators import role_required
...
admin_only = role_required(Role.ADMIN)
```

```python
@admin_only
def users(request):
```

`role_required` redirects anonymous users to login and raises `PermissionDenied`
(403) for the wrong role. Superusers pass any role check (`user_has_role`
returns `True` for them).

**Why both?** Defence in depth. Someone adds a page and forgets the decorator;
the middleware still protects it. Someone edits the settings dict wrongly; the
decorators still protect each view. The test `AccessTests` visits every console
URL as anonymous, as each other role, and as admin to prove all three outcomes
(302, 403, 200).

### 4.3 The overview page

`home` shows numbers (users, drafts, likes, ...), role percentages, recent
activity and the top articles. It uses `aggregate` and grouped `annotate`
queries. One example, counting users per role in one query:

```python
    role_rows = {r["role"]: r["n"] for r in Profile.objects.values("role").annotate(n=Count("id"))}
```

and the average rating:

```python
    rating_stats = Rating.objects.aggregate(n=Count("id"), avg=Avg("stars"))
```

`values("role").annotate(n=Count("id"))` is "GROUP BY role". It returns a
few small dictionaries rather than every profile.

---

## 5. Recipe: a list page with search, filter and pagination

Almost every admin screen is the same recipe. Read the users page
(`console/views.py`) as the template:

```python
@admin_only
def users(request):
    queryset = User.objects.select_related("profile").order_by("username")
    q = request.GET.get("q", "").strip()
    role = request.GET.get("role", "")
    status = request.GET.get("status", "")
    if q:
        queryset = queryset.filter(
            Q(username__icontains=q) | Q(email__icontains=q)
            | Q(first_name__icontains=q) | Q(last_name__icontains=q)
        )
    if role in Role.values:
        queryset = queryset.filter(profile__role=role)
    if status == "active":
        queryset = queryset.filter(is_active=True)
    elif status == "inactive":
        queryset = queryset.filter(is_active=False)
    page, qs = _paginate(request, queryset)
    return render(request, "console/users.html", {
        "page": page, "qs": qs, "q": q, "role": role, "status": status, "roles": Role.choices,
    })
```

The recipe, step by step:

1. **Start with a base queryset** and set the order. Pagination without a stable
   `order_by` can show the same row on two pages. Add `select_related` for
   foreign keys you will display (one JOIN, not one query per row).
2. **Read filters from `request.GET`** (they live in the URL, so a filtered view
   is bookmarkable and shareable).
3. **Apply each filter only if it was given.** Querysets are lazy: nothing hits
   the database until the end, so chaining `.filter()` is free.
4. **Validate choice filters** (`if role in Role.values`) so a garbage
   `?role=hacker` is ignored instead of causing an error.
5. **Search several columns** with `Q` objects joined by `|` (OR).
   `icontains` is a case-insensitive "contains".
6. **Paginate.**
7. **Pass the filter values back to the template** so the form keeps what the
   user typed.

### 5.1 Pagination helper

```python
def _paginate(request, queryset, per_page=20):
    page = Paginator(queryset, per_page).get_page(request.GET.get("page"))
    params = request.GET.copy()
    params.pop("page", None)
    return page, params.urlencode()
```

- `Paginator(...).get_page(n)` is forgiving: a missing, non-numeric or too-large
  page number returns a valid page instead of an error.
- The second return value, `qs`, is the current filters **without** `page`,
  already URL-encoded (`q=ali&role=author`). The pagination links add
  `&page=2` to it so that moving to page 2 keeps your search.

The partial template `console/_pagination.html`, included by every list page:

```html
{% if page.paginator.num_pages > 1 %}
<div class="mt-4 flex items-center justify-between text-sm text-slate-600">
    <span>Page {{ page.number }} of {{ page.paginator.num_pages }} &middot; {{ page.paginator.count }} total</span>
    <div class="flex gap-2">
        {% if page.has_previous %}<a href="?{% if qs %}{{ qs }}&amp;{% endif %}page={{ page.previous_page_number }}" ...>Previous</a>{% endif %}
        {% if page.has_next %}<a href="?{% if qs %}{{ qs }}&amp;{% endif %}page={{ page.next_page_number }}" ...>Next</a>{% endif %}
    </div>
</div>
{% endif %}
```

(Classes shortened here with `...`.) This is a *partial*: write it once, reuse it
in five pages.

### 5.2 The filter form is plain HTML

`users.html` uses a `method="get"` form, so submitting just reloads the page
with `?q=...&role=...`:

```html
<form method="get" class="mb-4 flex flex-wrap gap-2">
    <input type="search" name="q" value="{{ q }}" placeholder="Search name, username or email" ...>
    <select name="role" ...>
        <option value="">All roles</option>
        {% for value, label in roles %}<option value="{{ value }}" {% if value == role %}selected{% endif %}>{{ label }}</option>{% endfor %}
    </select>
```

No JavaScript and no Django `Form` class needed for read-only filtering.

### 5.3 The pages at a glance

| URL | View | Search | Filters | Actions (POST) |
|-----|------|--------|---------|----------------|
| `/manage/` | `home` | - | - | - |
| `/manage/users/` | `users` | name, username, email | role, active/inactive | change role, activate or deactivate |
| `/manage/articles/` | `articles` | title, author | published/draft | publish toggle, delete |
| `/manage/comments/` | `comments` | text, username, article title | - | delete |
| `/manage/subscribers/` | `subscribers` | email | - | delete, CSV export |
| `/manage/activity/` | `activity` | username, IP | event type | - (30 per page) |

The articles page reuses the engagement annotations from
[10-engagement-comments-and-uploads.md](10-engagement-comments-and-uploads.md):
`with_engagement(Article.objects.select_related("author"))`.

---

## 6. Action views: small, POST-only, safe

```python
@admin_only
@require_POST
def user_toggle_active(request, pk):
    target = get_object_or_404(User, pk=pk)
    if target == request.user:
        messages.error(request, "You can't deactivate your own account.")
    elif target.is_superuser:
        messages.error(request, "Superuser accounts can only be changed in the Django admin.")
    else:
        target.is_active = not target.is_active
        target.save(update_fields=["is_active"])
        verb = "activated" if target.is_active else "deactivated"
        AuditLog.objects.create(
            event=AuditLog.Event.ACCOUNT_STATUS, user=target, username=target.username,
            detail=f"{verb} by {request.user.username}",
        )
        messages.success(request, f"{target.username} was {verb}.")
    return _back(request, "console_users")
```

Things to copy into your own admin pages:

- **`@require_POST`** so a destructive action can never be triggered by a link,
  a crawler or an image tag (all of which only make GET requests), and CSRF
  protection applies.
- **Guard rails**: you cannot deactivate yourself (no lock-out) or a superuser
  (they are managed in the Django admin). The role page has the matching rule:
  you cannot change your own role.
- **Soft off-switch, not delete**: deactivating keeps the history; a deactivated
  user simply cannot log in (tested in `test_deactivated_user_cannot_log_in`).
- **`messages`** give the admin feedback; `base.html` displays them.
- **Audit trail**: every status change writes an `AuditLog` row saying who did
  what.

### 6.1 Safe "go back where you came from"

```python
def _back(request, fallback):
    """Redirect target after an action: the page the form came from, if it is ours."""
    target = request.POST.get("next", "")
    if not url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}):
        target = reverse(fallback)
    return redirect(target)
```

The form in each row includes `<input type="hidden" name="next" value="{{ request.get_full_path }}">`,
so after you toggle a user on page 3 filtered by "author" you land on page 3,
filtered, again. The host check prevents an **open redirect**, where an attacker
makes your site bounce a victim to `https://evil.example/` (tested in
`test_open_redirect_is_ignored`).

### 6.2 Publishing goes through the model

```python
    article.is_published = not article.is_published
    article.save()   # goes through the model so the publish-notification signal fires
```

Using `article.save()` rather than a bulk `.update(...)` matters: `.update()` skips
signals, so subscribers would never be emailed. See
[08-middleware-and-signals.md](08-middleware-and-signals.md).

### 6.3 CSV export

```python
@admin_only
def subscribers_export(request):
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="subscribers.csv"'
    writer = csv.writer(response)
    writer.writerow(["email", "subscribed_at"])
    for email, created in Subscriber.objects.order_by("created_at").values_list("email", "created_at"):
        writer.writerow([email, created.isoformat()])
    return response
```

An `HttpResponse` is a file-like object, so `csv.writer` can write straight into
it. `Content-Disposition: attachment` makes the browser download it.
`values_list` fetches only two columns. The export is protected exactly like
any other console page.

---

## 7. The audit log

An **audit log** is a permanent record of security-relevant events: who logged
in, who failed to, who changed whose role. It answers "what happened?" after an
incident. The model is `AuditLog` in `accounts/models.py` (event, user,
username, IP, detail, timestamp, newest first), and rows are written by signal
receivers in `accounts/signals.py`, for instance:

```python
@receiver(user_login_failed)
def log_failed_login(sender, credentials, request=None, **kwargs):
    AuditLog.objects.create(
        event=AuditLog.Event.LOGIN_FAILED,
        username=str(credentials.get("username", ""))[:150],
        ip_address=_client_ip(request),
    )
```

Notice that `username` is stored as plain text, truncated to the column size.
That keeps the log meaningful even after a user is deleted
(`user` is `on_delete=SET_NULL`) and when the failed name does not match any
account.

The activity page filters by event type and searches username or IP:

```python
@admin_only
def activity(request):
    queryset = AuditLog.objects.select_related("user")
    event = request.GET.get("event", "")
    q = request.GET.get("q", "").strip()
    if event in AuditLog.Event.values:
        queryset = queryset.filter(event=event)
    if q:
        queryset = queryset.filter(Q(username__icontains=q) | Q(ip_address__icontains=q))
    page, qs = _paginate(request, queryset, per_page=30)
```

The overview also shows "failed logins in the last 24 hours", a basic
brute-force alarm. In the Django admin, `AuditLogAdmin` makes the log read-only
so that nobody can rewrite history.

> **Caution about IP addresses.** `_client_ip` only reads the `X-Forwarded-For`
> header when `settings.TRUST_X_FORWARDED_FOR` is `True` (default `False`);
> otherwise it records the connection's own address. A client can forge that
> header unless your proxy overwrites it, so even then treat IPs in the log as
> hints, not proof. See
> [12-deployment-and-security.md](12-deployment-and-security.md).

---

## Try it yourself

1. **Create the two kinds of admin.**
   ```bash
   python manage.py createsuperuser          # can use /admin/ and /manage/
   python manage.py runserver
   ```
   Register a normal user in the browser at `/accounts/register/`. In
   `/admin/` (as superuser) open that user, set the profile role to `admin`.
   Log in as that user: `/manage/` works, `/admin/` does not.
2. **Prove `is_staff` is not enough.** In `/admin/` tick "Staff status" for that
   same user. Reload `/admin/`: still refused.
3. **Filter and paginate.** Seed data (`python manage.py seed_blogs`), then open
   `/manage/articles/?status=draft&q=a` and watch the URL change as you use the
   form. Add `?page=2` by hand.
4. **Read the audit trail.** Log out, try a wrong password, log in correctly,
   change another user's role, then open `/manage/activity/`.
5. **Run the console tests.**
   ```bash
   python manage.py test console
   ```
   (If an admin-page test fails with "Missing staticfiles manifest entry", see
   the static files note in [09-testing.md](09-testing.md).)

## Common mistakes

| Symptom | Cause | Fix |
|---------|-------|-----|
| Staff user can open `/admin/` | `django.contrib.admin` still in `INSTALLED_APPS` instead of `SuperuserAdminConfig` | use `'accounts.admin_config.SuperuserAdminConfig'` |
| `ImproperlyConfigured` / admin app listed twice | both the plain admin and the custom config in `INSTALLED_APPS` | keep only the custom config |
| Pagination "Next" loses the search | links built as `?page=2` only | append `qs` (filters without `page`) |
| Same row on pages 1 and 2 | no `order_by` | always order before paginating |
| One query per table row (slow page) | follows a foreign key in the template without `select_related` | add `select_related("profile")` etc. |
| Delete link works from the address bar | action view accepts GET | add `@require_POST` and use a form |
| Admin locks themselves out | allowed changing own role or deactivating self | guard `target == request.user` |
| Subscribers not emailed after publishing from the console | used `queryset.update(is_published=True)` | call `save()` so signals fire |
| 403 for an admin on `/manage/` | their `Profile.role` is not `admin` | change the role (as superuser in `/admin/`) |

## Exercises

1. **Easy.** Add a "Joined" column to the users table using
   `{{ u.date_joined|date:"M j, Y" }}`.
2. **Easy.** Change the users page size to 10 and confirm the pagination
   partial appears when you have more than 10 users.
3. **Medium.** Add a "Published on" filter to the articles page (e.g.
   `?since=2026-01-01`). Validate the date and ignore bad input.
4. **Medium.** Make the comments page filterable by article id and keep the
   filter across pagination. Add a test in `console/tests.py`.
5. **Harder.** Add `ArticleAdmin` in `blogs/admin.py` with `list_display`,
   `list_filter = ("is_published",)`, `search_fields`, and an admin *action*
   "Publish selected". Use a loop with `article.save()` (not `.update`) and
   explain why.

## Recap

- The Django admin is a powerful engine room; keep it for superusers by
  overriding `AdminSite.has_permission` and swapping the `AdminConfig`.
- `is_staff` means "may log in to the admin", which is not the same as "is an
  administrator of this site".
- The console is an ordinary Django app: URLs, function views, templates.
- Lock sections twice: URL-prefix middleware plus a decorator on each view.
- List pages follow one recipe: base queryset, optional filters, `Q` search,
  `Paginator`, pass filter values back to the template.
- Actions are POST-only, guarded against self-harm, redirect safely, and leave
  an audit trail.

## Next

Continue with [12-deployment-and-security.md](12-deployment-and-security.md) to
take the whole project from your laptop to production. Docs index:
[README.md](../README.md).
