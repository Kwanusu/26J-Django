# 06 - Authentication: Users, Sessions, Login, Profiles and Password Reset

Lessons 11, 12 and 13 of the course. By the end of this guide you will understand
what happens between "the user types a password" and "Django knows who they are
on every later request", and you will have read every line of the project's
authentication code.

## What you will learn

- What `django.contrib.auth` gives you for free: the `User` model, password hashing, sessions, permissions.
- How a login actually works: `authenticate()`, `login()`, the session cookie, and `request.user`.
- How to use Django's built-in auth views (`LoginView`, `LogoutView`, password change and reset) by wiring them in `accounts/urls.py`.
- How the password-reset flow works (token, `uidb64`, expiry) and how to brand its emails.
- How to extend the user with a one-to-one `Profile` model and create it automatically with a signal.
- How to write a custom authentication backend so users can log in with a username **or** an email.
- How to build custom forms on top of `UserCreationForm` and `AuthenticationForm`.
- How shared auth templates (`auth_base.html` and a reusable form partial) remove duplication.
- How `@login_required`, `LOGIN_URL` and the `?next=` redirect work, and why the redirect target must be validated.
- How the project records an audit trail of logins and how the profile page and avatar upload work.

## Prerequisites

- Guide [01 - Project setup and settings](01-project-setup-and-settings.md): `settings.py`, `.env`, apps.
- Guide [02 - Models, migrations and the admin](02-models-migrations-and-admin.md): models, `OneToOneField`, data migrations.
- Guide [03 - URLs, views and templates](03-urls-views-and-templates.md) and [04 - Forms](04-forms.md).

Follow-ups: [07 - Social login and two-factor](07-social-login-and-two-factor.md) and
[08 - Middleware and signals](08-middleware-and-signals.md) build directly on this guide.

---

## 1. The big picture

Authentication answers **"who are you?"** (Authorization, covered in [rbac.md](rbac.md), answers
"what are you allowed to do?"). HTTP is stateless: every request arrives with no memory of the last one.
Django solves this with a **session**:

```
 Browser                                   Django
 -------                                   ------
 POST /accounts/login/  username+password ---->  authenticate()  -> finds a User, checks hash
                                                 login()         -> stores user id in the session
 <---- Set-Cookie: sessionid=abc123   ----------  (session row saved in the django_session table)

 GET /profile/   Cookie: sessionid=abc123 ---->  SessionMiddleware loads the session
                                                 AuthenticationMiddleware reads the user id
                                                 request.user = <User amina>
 <---- 200 "Signed in as amina"
```

Three pieces cooperate:

| Piece | Where it lives | Job |
|-------|----------------|-----|
| `SessionMiddleware` | `MIDDLEWARE` in `config/settings.py` | Reads the `sessionid` cookie and loads session data into `request.session`. |
| `AuthenticationMiddleware` | `MIDDLEWARE` | Turns the user id inside the session into `request.user` (lazily). |
| Authentication backends | `AUTHENTICATION_BACKENDS` | Decide whether a username/password pair is valid. |

The cookie contains only a random session key. The user id lives **server-side** in the
database, so the browser cannot tamper with who it is.

## 2. The built-in `User` model and password hashing

`django.contrib.auth` ships `User` with `username`, `password`, `email`, `first_name`,
`last_name`, `is_active`, `is_staff`, `is_superuser`, `groups` and `user_permissions`.

Passwords are **never stored in plain text**. Django stores a string like:

```
pbkdf2_sha256$1000000$salt$hash...
  algorithm   iterations salt  result
```

You never build that yourself. Use the helpers:

```python
user = User.objects.create_user("amina", "amina@example.com", "S3cure-pass-phrase!")  # hashes it
user.check_password("S3cure-pass-phrase!")   # True
user.set_password("new one")                 # hashes it (call user.save() afterwards)
```

(illustrative; not a file in the repo, but the tests in `accounts/tests/test_auth.py` use `create_user` the same way.)

> Never do `User.objects.create(username=..., password="plain")` - the password would be stored unhashed and login would never work.

`AUTH_PASSWORD_VALIDATORS` in `config/settings.py` (length, common passwords, all-numeric,
similarity to username) is applied automatically by `UserCreationForm`, the password change
form and the reset-confirm form.

## 3. `authenticate()`, `login()` and `logout()`

```python
from django.contrib.auth import authenticate, login, logout

user = authenticate(request, username="amina", password="secret")   # returns a User or None
if user is not None:
    login(request, user)      # writes the user id into the session, rotates the session key
logout(request)               # flushes the session
```

(illustrative)

- `authenticate()` loops over `AUTHENTICATION_BACKENDS`, asking each one in turn. The first backend that returns a `User` wins, and the user object gets a `.backend` attribute naming it.
- `login()` needs to know which backend authenticated the user, because the session stores it. If you call `login()` with a user you built yourself (not from `authenticate()`), you must pass `backend=` explicitly. The project does exactly that on registration (section 8).
- `login()` fires the `user_logged_in` signal, which the audit log listens to (section 13 and [guide 08](08-middleware-and-signals.md)).

You rarely call these by hand for password login: `LoginView` does it for you.

## 4. `AUTHENTICATION_BACKENDS`

From `config/settings.py`:

```python
AUTHENTICATION_BACKENDS = [
    'accounts.backends.EmailOrUsernameBackend',
    'allauth.account.auth_backends.AuthenticationBackend',
]
```

- The first is the project's own backend (section 7).
- The second belongs to django-allauth and is needed for "Continue with Google" ([guide 07](07-social-login-and-two-factor.md)).
- Django tries them **in order**. The default (`django.contrib.auth.backends.ModelBackend`) is replaced here because our backend *subclasses* it and does everything it does, plus email lookup.

## 5. Built-in auth views and the URL wiring

Django provides class-based views for the entire auth UI. You only supply URLs and (optionally)
templates. From `accounts/urls.py`:

```python
urlpatterns = [
    path('login/', views.LoginView.as_view(), name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('profile/', views.profile, name='profile'),
    ...
    path('register/', views.register, name='register'),
```

`config/urls.py` mounts these under a prefix: `path('accounts/', include('accounts.urls'))`.
So the real URLs are `/accounts/login/`, `/accounts/logout/`, `/accounts/register/`, and so on.

| URL | Name | View | Who |
|-----|------|------|-----|
| `/accounts/login/` | `login` | project `LoginView` (subclass of Django's) | anyone |
| `/accounts/logout/` | `logout` | Django `LogoutView` | POST only |
| `/accounts/register/` | `register` | project function view | anonymous |
| `/accounts/profile/` | `profile` | project function view | logged in |
| `/accounts/password-change/` and `/done/` | `password_change`, `password_change_done` | Django views | logged in |
| `/accounts/password-reset/` ... `/reset/done/` | `password_reset`, `password_reset_done`, `password_reset_confirm`, `password_reset_complete` | Django views | anyone |

Important details:

1. **Logout is POST-only** (Django 5+). A plain link `<a href="/accounts/logout/">` returns **405**. The navbar uses a small form with a CSRF token. The test `test_logout_requires_post` asserts this.
2. The name `logout` belongs to this view alone. The REST API's logout route in `blogs/urls.py` is deliberately named `api_logout`: when both carried the name `logout`, the navbar's `{% url 'logout' %}` resolved to `/api/logout/` and the *Log out* button answered 400. URL names must be unique (see [guide 03](03-urls-views-and-templates.md), section 2.4).
3. The login template is found at `registration/login.html` because that is the default name `LoginView` looks for. The project keeps it in `accounts/templates/registration/` next to `register.html` and `auth_base.html`.
4. The password views are given **explicit** `template_name` values. The comment in the code explains why:

```python
    # Password reset (forgotten password, via emailed link).
    # Template names are explicit because django.contrib.admin ships templates
    # with the same registration/password_* names and would otherwise win.
```

   Template lookup checks apps in `INSTALLED_APPS` order, and the admin is first. Unless you name your templates explicitly, you might see the admin's styling instead of yours.

## 6. Settings that control redirects

From `config/settings.py`:

```python
LOGIN_URL = 'login'
LOGIN_REDIRECT_URL = 'home'
LOGOUT_REDIRECT_URL = 'home'
```

- `LOGIN_URL`: where `@login_required` sends anonymous users. A URL *name* works.
- `LOGIN_REDIRECT_URL`: where to go after login if there is no `?next=`.
- `LOGOUT_REDIRECT_URL`: where to go after logout.

### The `next` redirect (and why it must be checked)

```
Anonymous user opens   /blogs/add/
        |  @login_required / RoleAccessMiddleware
        v
302 -> /accounts/login/?next=/blogs/add/
        |  user logs in
        v
302 -> /blogs/add/            (taken from ?next=)
```

`LoginView.get_success_url()` reads `next` and verifies it with `url_has_allowed_host_and_scheme`,
so an attacker cannot craft `/accounts/login/?next=https://evil.example/` and bounce a freshly
logged-in user to a phishing site (an **open redirect**). The shared form partial carries `next`
along as a hidden input:

```html
{% if next %}<input type="hidden" name="next" value="{{ next }}">{% endif %}
```

(`accounts/templates/accounts/includes/form.html`)

Whenever **you** accept a redirect target from user input, you must do the same check. The
project does so in `user_role_update` in `accounts/views.py`:

```python
    next_url = request.POST.get('next', '')
    if not url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        next_url = reverse('console_users')
```

`allowed_hosts={request.get_host()}` means "same site only". Anything else falls back to a safe default.

The test `test_login_required_redirects_with_next` confirms the whole round trip:

```python
    def test_login_required_redirects_with_next(self):
        response = self.client.get(reverse("add_blog"))
        self.assertRedirects(response, f"{reverse('login')}?next={reverse('add_blog')}")
```

### Protecting views

```python
from django.contrib.auth.decorators import login_required

@login_required
def profile(request):
    ...
```

Here `profile` in `accounts/views.py` is decorated exactly like that. For role-based rules see
[rbac.md](rbac.md); for protecting whole URL prefixes see [guide 08](08-middleware-and-signals.md).

## 7. A custom backend: log in with username OR email

Out of the box, `ModelBackend` only matches `username`. Lesson 12 adds email login by writing
a backend. A backend is any class with `authenticate(self, request, **credentials)` and
`get_user(user_id)`. Subclassing `ModelBackend` gives us `get_user`, permission checks and
`user_can_authenticate` (rejects inactive users) for free.

`accounts/backends.py`:

```python
class EmailOrUsernameBackend(ModelBackend):
    """Authenticate with either the username or the email address."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        if username is None:
            username = kwargs.get(User.USERNAME_FIELD)
        if username is None or password is None:
            return None

        candidates = User.objects.filter(
            Q(username__iexact=username) | Q(email__iexact=username)
        )
        for user in candidates:
            if user.check_password(password) and self.user_can_authenticate(user):
                return user
        # Run the hasher once so timing does not reveal whether the account exists.
        if not candidates:
            User().set_password(password)
        return None
```

Read it line by line:

1. The login form always submits the field named `username`, even if the person typed an email.
2. `Q(...) | Q(...)` with `iexact` matches either column, case-insensitively.
3. It loops over *candidates* (not `.get()`) because two users could in theory share an email; it returns the first whose password matches.
4. `return None` means "not me, try the next backend" (allauth's).
5. The timing trick: hashing is deliberately slow. If we returned instantly for unknown users, an attacker could measure response time to learn which usernames exist. Hashing a dummy password makes both paths take similar time.

Test that proves it:

```python
    def test_login_with_username_and_with_email(self):
        for identifier in ("amina", "AMINA@example.com"):
```

> Email login is only safe if emails are unique. `RegisterForm` enforces that (next section), but `createsuperuser` does not; keep it in mind.

## 8. Custom forms: `LoginForm`, `RegisterForm`

`accounts/forms.py` builds on Django's ready-made forms instead of starting from scratch.

### LoginForm

```python
class LoginForm(AuthenticationForm):
    """Login form that accepts a username or an email address."""

    username = forms.CharField(
        label="Username or email",
        widget=forms.TextInput(attrs={"autofocus": True}),
    )
```

`AuthenticationForm` already calls `authenticate()` inside `clean()`. We only relabel the field.
`EmailField` would reject usernames, so it stays a `CharField`.

### RegisterForm

```python
class RegisterForm(UserCreationForm):
    """Built-in UserCreationForm plus a required, unique email address."""

    email = forms.EmailField(required=True)

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "email")

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data["email"]
        if commit:
            user.save()
        return user
```

- `UserCreationForm` adds `password1` / `password2`, runs the password validators and hashes the password.
- `clean_<field>()` is the per-field validation hook ([guide 04](04-forms.md)). It lowercases the email and rejects duplicates.
- Overriding `save(commit=False)` is the standard "build the object, tweak it, then save" pattern.

### The register view

`accounts/views.py`:

```python
def register(request):
    """Create an account and log the new user straight in."""
    if request.user.is_authenticated:
        return redirect('home')

    if request.method == 'POST':
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user, backend='accounts.backends.EmailOrUsernameBackend')
            messages.success(request, f'Welcome, {user.username}! Your account has been created.')
            return redirect('home')
    else:
        form = RegisterForm()
    return render(request, 'registration/register.html', {'form': form})
```

Note `backend=...`: we have two backends configured, and `login()` cannot guess which one applies
to a user we did not get from `authenticate()`. Omitting it raises
`ValueError: You have multiple authentication backends configured...`.

The pattern is the classic **POST -> validate -> redirect** (Post/Redirect/Get), so refreshing the page does not re-submit.

## 9. Shared auth templates (lesson 13)

Every auth page has the same card layout, so it lives in one place.

`accounts/templates/registration/auth_base.html` extends the site `base.html` and defines blocks
(`auth_icon`, `auth_heading`, `auth_content`, `auth_footer`):

```html
{% extends 'base.html' %}

{# Shared card layout for every authentication page. #}
{% block content %}
...
        <h1 class="mb-6 text-2xl font-bold text-slate-900 {% block auth_heading_class %}{% endblock %}">{% block auth_heading %}{% endblock %}</h1>
        {% block auth_content %}{% endblock %}
...
{% endblock %}
```

A concrete page is then tiny. `accounts/templates/registration/register.html`:

```html
{% extends 'registration/auth_base.html' %}

{% block title %}Create an account{% endblock %}
{% block auth_heading %}Create an account{% endblock %}

{% block auth_content %}
{% include 'accounts/includes/form.html' with submit_label='Register' %}
{% endblock %}

{% block auth_footer %}Already registered? <a href="{% url 'login' %}" class="text-indigo-600">Log in</a>{% endblock %}
```

The second reuse mechanism is the **form partial** `accounts/templates/accounts/includes/form.html`.
Included with `{% include ... with submit_label='Register' %}`, it renders any Django form: CSRF token,
non-field errors, each field with its label, help text and inline errors, plus the submit button.
Because it uses `form.is_multipart` it also adds `enctype="multipart/form-data"` automatically, which the profile form needs for the avatar.

```
base.html                      (site layout, navbar)
   ^ extends
auth_base.html                 (centered card)
   ^ extends
login.html / register.html / profile.html / two_factor_*.html / password/*.html
        |
        +-- {% include 'accounts/includes/form.html' %}   (one form renderer for all)
```

Template inheritance is explained in [guide 03](03-urls-views-and-templates.md).

## 10. Changing and resetting passwords

### Password change (user is logged in and knows the old password)

Just two built-in views with custom templates: `PasswordChangeView` and `PasswordChangeDoneView`
(`password_change`, `password_change_done`). Django automatically keeps the user logged in after the change (it refreshes the session hash).

### Password reset (user forgot the password)

```
 1. /accounts/password-reset/            user enters email         (PasswordResetView)
 2.   Django emails a link, always shows the same "check your inbox" page
        /accounts/password-reset/done/   (PasswordResetDoneView)   <- never reveals whether the email exists
 3. User clicks   /accounts/reset/<uidb64>/<token>/                 (PasswordResetConfirmView)
 4.   valid token -> shows "new password" form; token invalid/expired -> explains and links back
 5.   After submit -> /accounts/reset/done/                         (PasswordResetCompleteView)
```

The link has two parts:

- `uidb64`: the user's primary key, base64-encoded. It says *which* user.
- `token`: a signed hash made from the user's id, password hash, `last_login` and a timestamp. It says *the request is genuine and fresh*.

Consequences you get for free:

- **Single use.** Once the password changes, the password hash changes, so the token no longer matches.
- **Expiry.** The token embeds a timestamp and is rejected after `PASSWORD_RESET_TIMEOUT` seconds:

```python
PASSWORD_RESET_TIMEOUT = 60 * 60 * 24   # reset links expire after 24 hours
```

- Nothing is stored in the database; the token is recomputed and compared.

### Custom email templates

`accounts/urls.py` configures the reset view:

```python
RESET_HOURS = settings.PASSWORD_RESET_TIMEOUT // 3600
RESET_EMAIL_CONTEXT = {
    'site_name': settings.SITE_NAME,
    'protocol': 'https' if settings.SITE_USES_HTTPS else 'http',
    'reset_hours': RESET_HOURS,
}
...
    path('password-reset/', auth_views.PasswordResetView.as_view(
        template_name='accounts/password/reset_form.html',
        email_template_name='accounts/password/reset_email.html',
        html_email_template_name='accounts/password/reset_email_html.html',
        subject_template_name='accounts/password/reset_subject.txt',
        from_email=settings.DEFAULT_FROM_EMAIL,
        extra_email_context=RESET_EMAIL_CONTEXT,
    ), name='password_reset'),
```

| Argument | Template (in `accounts/templates/accounts/password/`) | Purpose |
|----------|--------------------------------------------------------|---------|
| `template_name` | `reset_form.html` | the "enter your email" page |
| `email_template_name` | `reset_email.html` | plain-text email body |
| `html_email_template_name` | `reset_email_html.html` | HTML version with a button (email becomes multipart) |
| `subject_template_name` | `reset_subject.txt` | the subject line |
| `extra_email_context` | (dict) | extra variables available inside the email templates |

The plain-text body, `reset_email.html`:

```
{% autoescape off %}Hello {{ user.get_username }},

We received a request to reset the password for your {{ site_name }} account.

Choose a new password here:
{{ protocol }}://{{ domain }}{% url 'password_reset_confirm' uidb64=uid token=token %}

This link works once and expires in {{ reset_hours }} hours. If you didn't ask for it, you can safely ignore this email; your password won't change.

The {{ site_name }} team
{% endautoescape %}
```

`domain`, `uid`, `token` and `user` are supplied by Django. `domain` comes from the **sites framework**
(`django.contrib.sites`, `SITE_ID = 1`). Out of the box that row says `example.com`, which would put
`example.com` in every emailed link. Migration `0008_set_site_domain.py` fixes it:

```python
def set_site(apps, schema_editor):
    """Point the sites framework at SITE_URL/SITE_NAME so emailed links are correct.

    Without this, password-reset emails would link to the default example.com.
    """
    Site = apps.get_model("sites", "Site")
    Site.objects.update_or_create(
        pk=settings.SITE_ID,
        defaults={"domain": settings.SITE_DOMAIN, "name": settings.SITE_NAME},
    )
```

`SITE_DOMAIN` is derived from the `SITE_URL` env var in `settings.py` (`urlparse(SITE_URL).netloc`).
How the email actually leaves the server (console backend in development, SMTP in production) is covered in [integrations.md](integrations.md).

The test `test_reset_email_sent_and_password_changed` and `test_email_is_multipart_with_html_button_and_subject`
in `accounts/tests/test_auth.py` exercise the full flow using Django's in-memory `mail.outbox`.

## 11. Extending the user: a one-to-one `Profile`

`AUTH_USER_MODEL` cannot be swapped safely once migrations exist, so the project follows the
other recommended approach: keep Django's `User` and hang extra data off it. From `accounts/models.py`:

```python
class Profile(models.Model):
    """Extra data attached to the built-in User (one-to-one).

    Swapping AUTH_USER_MODEL after the first migration is not supported by
    Django, so the project extends the existing user with a profile instead.
    """

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
    )
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.VIEWER)
    avatar = CloudinaryField("avatar", folder="blogs/avatars", null=True, blank=True)
    bio = models.TextField(blank=True)
    phone = models.CharField(max_length=20, blank=True)
    two_factor_enabled = models.BooleanField(default=False)
    totp_secret = models.CharField(max_length=64, blank=True)
    last_seen = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
```

- `OneToOneField` = a `ForeignKey` with `unique=True`; each user has at most one profile.
- `related_name="profile"` gives the reverse accessor: `user.profile.bio`, usable in templates as `{{ user.profile.get_role_display }}`.
- `settings.AUTH_USER_MODEL` (a string) instead of importing `User` avoids circular imports and keeps the model reusable.
- The profile grew lesson by lesson (roles in 16, avatar in 20, TOTP in 15, last seen in 17). Each addition is a migration: `0003` (2FA fields), `0004` (role), `0007` (last_seen), `0009` (avatar).

### Creating the profile automatically

A user must never exist without a profile, otherwise `user.profile` raises `RelatedObjectDoesNotExist`.
A **signal** listens for new users (`accounts/signals.py`):

```python
@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def create_profile(sender, instance, created, **kwargs):
    """Every new user gets a Profile automatically."""
    if created:
        Profile.objects.get_or_create(user=instance)
```

It runs for **every** way of creating a user: the register form, `createsuperuser`, the admin, and Google sign-in.
`apps.py` imports the signals module so the receiver is registered (`ready()`; see [guide 08](08-middleware-and-signals.md)).

### Back-filling existing users: a data migration

Users created *before* the signal existed have no profile. Migration `0002_backfill_profiles.py` repairs that:

```python
def create_missing_profiles(apps, schema_editor):
    User = apps.get_model(*settings.AUTH_USER_MODEL.split("."))
    Profile = apps.get_model("accounts", "Profile")
    for user in User.objects.filter(profile__isnull=True):
        Profile.objects.create(user=user)
...
        migrations.RunPython(create_missing_profiles, migrations.RunPython.noop),
```

Two lessons here: use `apps.get_model()` (the historical model), never an import, and give `RunPython` a reverse (`noop`) so the migration can be rolled back. Likewise `0005_assign_initial_roles.py` derives a starting role for existing users.

## 12. The profile page and avatar

`accounts/views.py`:

```python
@login_required
def profile(request):
    """View and edit the logged-in user's profile."""
    profile_obj, _ = Profile.objects.get_or_create(user=request.user)
    if request.method == 'POST':
        form = ProfileForm(request.POST, request.FILES, instance=profile_obj)
        if form.is_valid():
            form.save()
            messages.success(request, 'Profile updated.')
            return redirect('profile')
    else:
        form = ProfileForm(instance=profile_obj)
    return render(request, 'accounts/profile.html', {'form': form})
```

- `get_or_create` is a belt-and-braces guard for users who somehow lack a profile.
- `request.FILES` is required for uploads; the form partial adds `enctype="multipart/form-data"`.

`ProfileForm` is a `ModelForm` on `Profile` that **also edits fields of the related `User`**
(first name, last name, email). It declares those as plain form fields, pre-fills them from
`self.instance.user` in `__init__`, validates email uniqueness while excluding the current user
(`.exclude(pk=self.instance.user_id)`), and in `save()` copies them onto the user:

```python
    def save(self, commit=True):
        profile = super().save(commit=commit)
        user = profile.user
        user.first_name = self.cleaned_data["first_name"]
        user.last_name = self.cleaned_data["last_name"]
        user.email = self.cleaned_data["email"]
        if commit:
            user.save()
        return profile
```

The avatar is a `CloudinaryField` and the form uses helpers in `config/images.py`
(`ImageUploadFormMixin`, `image_form_field`) that add validation and a "remove photo" checkbox.
The upload mechanics are the subject of [guide 10](10-engagement-comments-and-uploads.md). The model builds a thumbnail URL with
`avatar.build_url(width=size, height=size, crop="fill", gravity="face", ...)`, and the template falls back to the first letter of the username when there is no photo:

```html
{% if user.profile.avatar_large_url %}
<img src="{{ user.profile.avatar_large_url }}" alt="Your profile photo" ...>
{% else %}
<span ...>{{ user.username|slice:":1" }}</span>
{% endif %}
```

## 13. Audit log of logins

Security-relevant events are written to an `AuditLog` table (`accounts/models.py`), with events
`login`, `logout`, `login_failed`, `role_changed` and `account_status`, plus username, IP address and a detail string.

Django emits signals at the key moments: `user_logged_in`, `user_logged_out`, `user_login_failed`.
`accounts/signals.py` listens:

```python
@receiver(user_logged_in)
def log_login(sender, request, user, **kwargs):
    AuditLog.objects.create(
        event=AuditLog.Event.LOGIN, user=user, username=user.get_username(),
        ip_address=_client_ip(request),
    )
```

`_client_ip(request)` deserves a note. Behind a proxy the visitor's address arrives in the `X-Forwarded-For` header, but any client can send that header with a made-up value, which would let an attacker write a false IP into your audit log (or dodge an IP-based block like the one in exercise 5). So the function only reads the header when `settings.TRUST_X_FORWARDED_FOR` is `True` (default `False`, set from `.env`); otherwise it uses `REMOTE_ADDR`, the address of the actual connection. Turn it on only when a proxy you control sets the header ([guide 12](12-deployment-and-security.md)).

Why store `username` separately from the `user` foreign key? The FK is `on_delete=SET_NULL`: if a
user is deleted the log row stays, and the copied username still tells you who it was.
The event with `account_status` is written from `console/views.py` when an admin activates/deactivates an account.
Walk-through of the signals themselves is in [guide 08](08-middleware-and-signals.md).

## 14. Try it yourself

You need the project set up as in guide 01 (virtualenv active, `.env` present, database migrated).

**Windows (PowerShell):**

```powershell
.venv\Scripts\activate
python manage.py migrate
python manage.py runserver
```

**macOS / Linux:**

```bash
source .venv/bin/activate
python manage.py migrate
python manage.py runserver
```

1. Open `http://127.0.0.1:8000/accounts/register/`, create `student1` with an email. You are logged in immediately.
2. Open `/accounts/profile/` and change your bio. Confirm the green "Profile updated." message.
3. Log out (navbar button), then log in at `/accounts/login/` using your **email** instead of the username.
4. Visit `/accounts/login/?next=/accounts/profile/` and log in: you land on the profile page. Now try `?next=https://example.com/`: you land on `home` instead.
5. Click "Forgot your password?". In development emails print to the terminal running `runserver` (the console email backend, see [integrations.md](integrations.md)). Copy the link from there and set a new password.
6. Inspect your data in a shell:

```bash
python manage.py shell
```

```python
from django.contrib.auth import get_user_model
u = get_user_model().objects.get(username="student1")
u.profile            # <Profile: Profile of student1>
u.password[:20]      # pbkdf2_sha256$...   (hashed!)
from accounts.models import AuditLog
AuditLog.objects.values_list("event", "username")[:5]
```

7. Run the authentication tests:

```bash
python manage.py test accounts.tests.test_auth
```

## 15. Common mistakes

| Symptom | Cause | Fix |
|---------|-------|-----|
| `ValueError: You have multiple authentication backends configured` | Calling `login(request, user)` with a user not returned by `authenticate()` | Pass `backend='accounts.backends.EmailOrUsernameBackend'` |
| Logout link gives **405 Method Not Allowed** | `LogoutView` accepts only POST since Django 5 | Use a `<form method="post">` with `{% csrf_token %}` |
| `RelatedObjectDoesNotExist: User has no profile` | User created while the signal was not registered (or before it existed) | Check `AccountsConfig.ready()` imports signals; run migration `0002`; use `get_or_create` |
| Password reset email links to `example.com` | Sites framework row not updated | Run migrations (`0008`) and set `SITE_URL` in `.env` |
| Reset page looks like the Django admin | Template name not set explicitly; admin's `registration/password_*` won out | Pass `template_name=` as in `accounts/urls.py` |
| "Reset link is invalid" right after using it | Tokens are single-use; the password hash changed | Request a new reset email |
| Can log in with username but not email | Backend not listed in `AUTHENTICATION_BACKENDS`, or two accounts share the email | Check `settings.py`; keep emails unique |
| Password saved but login always fails | Created with `User.objects.create(password="x")` (unhashed) | Use `create_user()` / `set_password()` |
| Form posts but file never uploads | Missing `enctype="multipart/form-data"` or `request.FILES` | Use the form partial and pass `request.FILES` |
| After login you land on `home`, not the page you wanted | `next` not carried in the form | Keep the hidden `next` input (the partial does) |
| Open redirect via `?next=` | Redirecting to unvalidated input | Validate with `url_has_allowed_host_and_scheme` |

## 16. Exercises

1. **Warm-up.** Add a "Last login" line to `accounts/templates/accounts/profile.html` using `{{ user.last_login }}`. Why is it empty for a user who has never logged in via a password form?
2. **Template.** Edit `accounts/templates/accounts/password/reset_email.html` (and the HTML twin) so the greeting also mentions the number of hours the link is valid in bold. Run `python manage.py test accounts.tests.test_auth.PasswordResetTemplateTests` to see what still passes.
3. **Form.** Add a `phone` validation to `ProfileForm` (digits, spaces, `+` only) with `clean_phone`. Write a test in `accounts/tests/test_auth.py` posting an invalid phone and asserting it is rejected.
4. **Backend.** Extend `EmailOrUsernameBackend` to also accept the profile `phone` number as an identifier. Think about uniqueness: what must you change on the model first?
5. **Design.** Using the `login_failed` rows in `AuditLog`, block a login attempt when the same IP has 10 failures in the last 15 minutes. Decide whether this belongs in the backend, a middleware, or a signal, and justify your choice (read [guide 08](08-middleware-and-signals.md) first). Which IP will you count, and why must it not come from an untrusted `X-Forwarded-For`?

## 17. Recap

- Login = `authenticate()` (backends check credentials) + `login()` (user id into the session) + a session cookie; `request.user` is rebuilt on each request by middleware.
- Passwords are hashed. Always use `create_user`, `set_password`, `check_password`.
- `AUTHENTICATION_BACKENDS` is an ordered list; the project's `EmailOrUsernameBackend` adds email login and defends against timing attacks.
- Built-in auth views plus explicit templates give login, logout (POST), password change and reset with almost no code.
- Reset links use `uidb64` + a one-time, expiring token (`PASSWORD_RESET_TIMEOUT`); the sites framework supplies the domain.
- Extend `User` with a `OneToOneField` profile, create it with a `post_save` signal, and back-fill old rows with a data migration.
- Shared `auth_base.html` and a form partial keep every auth page consistent.
- `@login_required` + `LOGIN_URL` + `?next=` give "come back after login", and every redirect target taken from user input must pass `url_has_allowed_host_and_scheme`.
- Signals feed an `AuditLog` of logins, logouts and failures.

## Next

Continue with [07 - Social login and two-factor authentication](07-social-login-and-two-factor.md).
