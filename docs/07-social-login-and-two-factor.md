# 07 - Social Login (Google OAuth2) and Two-Factor Authentication (TOTP)

Lessons 14 and 15. Passwords alone are weak: people reuse them and phishing steals them.
This guide adds two modern layers on top of the login system from
[06 - Authentication](06-authentication.md):

1. **"Continue with Google"** so people can sign in without a password at all.
2. **Two-factor authentication (2FA)** so a stolen password is not enough.

## What you will learn

- What OAuth2 is and how the **authorization-code flow** works, step by step.
- How `django-allauth` implements it, and every setting the project uses (`SITE_ID`, `SOCIALACCOUNT_PROVIDERS`, the allauth URLs).
- How to create Google credentials in the Google Cloud console and what the **redirect URI** must be.
- Why the sites framework matters and what migration `0008_set_site_domain.py` does.
- How TOTP (the 6-digit codes in authenticator apps) works: shared secret, 30-second windows, HMAC.
- How the project generates secrets (`pyotp`), draws QR codes (`qrcode`), and verifies codes (`accounts/twofactor.py`).
- How the setup, verify and disable views work and how login is **gated** by 2FA using the session.
- Security notes: brute force limits, storing secrets, backup codes, and what social login does *not* protect.

## Prerequisites

- [06 - Authentication](06-authentication.md) (sessions, `authenticate`, `login`, backends).
- [01 - Project setup and settings](01-project-setup-and-settings.md) (`.env`, `python-decouple`).
- A Google account (for Part A) and an authenticator app on your phone such as Google Authenticator, Authy, 1Password or Microsoft Authenticator (for Part B).

---

# Part A - "Continue with Google" with django-allauth

## A1. What is OAuth2?

OAuth2 lets a user prove their identity to **your app** using an account they already have at a
**provider** (Google), without ever giving your app their Google password.

Cast of characters:

| Role | In this project |
|------|-----------------|
| Resource owner | the person signing in |
| Client | your Django site (identified by a **client id** and **client secret**) |
| Authorization server | Google (`accounts.google.com`) |
| Resource server | Google's API (we ask only for `profile` and `email`) |

### The authorization-code flow

```
 Browser (user)               Django app                       Google
 --------------               ----------                       ------
 1. click "Continue with Google"
      GET /accounts/google/login/ ---------->
                               2. build URL with client_id, scope,
                                  redirect_uri, random `state`
      <---- 302 to https://accounts.google.com/o/oauth2/... ------
 3. browser follows redirect ---------------------------------------->
                                                       4. user logs in at Google
                                                          and clicks "Allow"
      <------------- 302 to  /accounts/google/login/callback/?code=XYZ&state=... ----
 5. GET /accounts/google/login/callback/?code=XYZ ---->
                               6. server-to-server: POST code + client_secret --->
                                                       <--- access token ---------
                               7. call Google userinfo with the token --->
                                                       <--- email, name, id ------
                               8. find/create local User, link a SocialAccount,
                                  call login() -> session cookie
      <---- 302 to LOGIN_REDIRECT_URL (home), Set-Cookie: sessionid=... ----
```

Why a two-step "code then token" exchange? The `code` travels through the browser (visible, short-lived,
useless alone). The `client_secret` is only ever sent **server to server** in step 6, so it never reaches the browser.
The random `state` value stops forged callbacks (CSRF); allauth generates and checks it for you.

At the end Django logs the person in exactly like a password login: a session is created.
Everything after step 8 in this app (roles, profile, audit log) is identical.

## A2. How the project is wired

### Installed apps and middleware (`config/settings.py`)

```python
INSTALLED_APPS = [
    ...
    'django.contrib.sites',
    'allauth',
    'allauth.account',
    'allauth.socialaccount',
    'allauth.socialaccount.providers.google',
    ...
]
```

and in `MIDDLEWARE`, after the messages middleware:

```python
    'allauth.account.middleware.AccountMiddleware',
```

allauth's `AccountMiddleware` is mandatory in recent versions. Both `django.contrib.sites` and `allauth.account` are required even though we only use the social part.

### Backends and settings

```python
AUTHENTICATION_BACKENDS = [
    'accounts.backends.EmailOrUsernameBackend',
    'allauth.account.auth_backends.AuthenticationBackend',
]

SITE_ID = 1
ACCOUNT_EMAIL_VERIFICATION = 'none'
ACCOUNT_ADAPTER = 'accounts.adapters.AccountAdapter'   # pauses Google logins for the 2FA code
ACCOUNT_DEFAULT_HTTP_PROTOCOL = 'https' if SITE_USES_HTTPS else 'http'
SOCIALACCOUNT_LOGIN_ON_GET = True   # skip the intermediate confirmation page
SOCIALACCOUNT_PROVIDERS = {
    'google': {
        'APP': {
            'client_id': config('GOOGLE_CLIENT_ID', default=''),
            'secret': config('GOOGLE_CLIENT_SECRET', default=''),
            'key': '',
        },
        'SCOPE': ['profile', 'email'],
        'AUTH_PARAMS': {'access_type': 'online'},
    },
}
```

| Setting | Meaning |
|---------|---------|
| `SITE_ID = 1` | which row of the `django_site` table is "this site" (sites framework) |
| `ACCOUNT_EMAIL_VERIFICATION = 'none'` | do not send allauth's own confirmation email (Google already verified the email) |
| `ACCOUNT_ADAPTER` | dotted path of our `AccountAdapter` subclass; allauth calls its `login()` instead of Django's, which is how Google logins get the 2FA check (section B7a) |
| `ACCOUNT_DEFAULT_HTTP_PROTOCOL` | `http` locally, `https` in production; used when allauth builds absolute URLs, which must match the redirect URI registered with Google |
| `SOCIALACCOUNT_LOGIN_ON_GET = True` | clicking the link goes straight to Google (a GET). Without it, allauth shows an extra "Continue?" page that POSTs |
| `SCOPE` | what we ask Google for: basic profile and email |
| `access_type: online` | we only need to sign the user in once; no refresh token for offline API access |
| `APP` | credentials come from **environment variables** `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` |

The credentials are read from `.env` via `python-decouple`. Never commit real values; the
`.env` file is git-ignored. Defining `APP` in settings (rather than as a "Social application" row in the admin)
keeps secrets out of the database and makes the setup reproducible.

### URL wiring (`config/urls.py`)

```python
    path('accounts/', include('accounts.urls')),
    ...
    # Google (and other provider) OAuth endpoints live under /accounts/ so the
    # callback is /accounts/google/login/callback/ (the URI registered with Google).
    path('accounts/', include(build_provider_urlpatterns())),
    path('accounts/', include('allauth.socialaccount.urls')),
    # allauth's own account pages, only needed so its internal URL names resolve.
    path('social/', include('allauth.account.urls')),
```

- `build_provider_urlpatterns()` creates `/accounts/google/login/` and `/accounts/google/login/callback/` for every enabled provider.
- The same `accounts/` prefix is reused three times; Django tries each `include` in order and picks the first match. The project's own `login/`, `profile/` ... come first so they win.
- `allauth.account.urls` is mounted under `social/` only so allauth can reverse its internal URL names; the project's own `/accounts/login/` remains the page users see.

### The button

`accounts/templates/registration/login.html`:

```html
<a href="{% url 'google_login' %}{% if next %}?next={{ next|urlencode }}{% endif %}"
   class="block w-full rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-center text-sm font-semibold text-slate-700 shadow-sm hover:bg-slate-50">
    Continue with Google
</a>
```

`google_login` is the URL name allauth provides. `?next=` is forwarded so "log in then continue to the page I wanted" still works.

## A3. The sites framework and migration 0008

allauth (and Django's password-reset email) builds absolute links from the **current Site**:
a row in the `django_site` table with a `domain` and `name`. The default row is `example.com`.
If you leave it, emailed links and OAuth callbacks are built for the wrong host.

`accounts/migrations/0008_set_site_domain.py` fixes it when you run `migrate`:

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


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0007_profile_last_seen"),
        ("sites", "0002_alter_domain_unique"),
    ]
```

`SITE_DOMAIN` is derived in `settings.py` from the `SITE_URL` environment variable:

```python
SITE_URL = config('SITE_URL', default='http://localhost:8000').rstrip('/')
SITE_DOMAIN = urlparse(SITE_URL).netloc
SITE_USES_HTTPS = SITE_URL.startswith('https://')
```

The dependency on `sites.0002` guarantees the `Site` table (and its default row) exists first.
Remember: the migration runs once. If you change `SITE_URL` later (say, moving to production),
update the row in the admin or via the shell:

```python
from django.contrib.sites.models import Site
Site.objects.filter(pk=1).update(domain="blog.example.com", name="Sauti")
```

## A4. Google Cloud console steps

You need credentials once per environment (local, production).

1. Go to the Google Cloud console and create or select a **project**.
2. **APIs & Services -> OAuth consent screen**: choose *External*, fill in the app name and your support email. While in "Testing" mode add your own Google account under **Test users**, or Google will block the login.
3. **APIs & Services -> Credentials -> Create credentials -> OAuth client ID**, type **Web application**.
4. Under **Authorized redirect URIs** add exactly:
   - `http://127.0.0.1:8000/accounts/google/login/callback/` for local development
   - `https://<your-production-domain>/accounts/google/login/callback/` for production
5. Copy the **Client ID** and **Client secret** into your `.env` under these variable **names**:

```
GOOGLE_CLIENT_ID=<paste the id from the console>
GOOGLE_CLIENT_SECRET=<paste the secret from the console>
```

6. Restart the dev server (environment is read at startup).

> The redirect URI must match **character for character**: scheme, host, port, path and the trailing slash.
> `localhost` and `127.0.0.1` are different hosts to Google. Open the site the same way you registered it.

## A5. What happens to the user record?

On first Google sign-in allauth creates a Django `User` (username derived from the name/email)
and a `SocialAccount` row linking `provider='google'` to the Google user id. The `post_save`
signal from lesson 12 then creates the user's `Profile` (default role `viewer`), exactly like registration.
On later sign-ins allauth looks up the `SocialAccount` and logs that user in. If a local account already
has the same verified email, allauth's defaults decide whether to connect them; check the allauth
docs on `SOCIALACCOUNT_EMAIL_AUTHENTICATION` before relying on this in production, because linking accounts
by email is only safe when the provider verifies emails (Google does).

Login also fires `user_logged_in`, so the audit log records Google logins too ([guide 08](08-middleware-and-signals.md)).

## A6. Try it yourself (Google)

1. Complete section A4 and set the two variables in `.env`.
2. Run the migrations so the site domain is correct. Windows PowerShell and macOS/Linux use the same command once the virtualenv is active:

```bash
python manage.py migrate
python manage.py runserver 127.0.0.1:8000
```

3. Open `http://127.0.0.1:8000/accounts/login/` and click **Continue with Google**.
4. Approve the consent screen. You return to the home page, logged in.
5. Check the database:

```bash
python manage.py shell
```

```python
from allauth.socialaccount.models import SocialAccount
SocialAccount.objects.values("provider", "user__username", "user__email")
```

6. Open `/admin/` (superuser only in this project) -> *Social accounts* to see the link row.

## A7. Google sign-in for a separate front end (the API)

Everything above is the **redirect flow**: the browser leaves your site, signs in at
Google and returns to `/accounts/google/login/callback/`. A React or mobile front end
usually signs in with Google's own button and receives an **ID token** instead. For
that, the project has `POST /api/auth/google/` (`accounts/api.py`), documented in
Swagger UI and ReDoc under the **Auth** tag:

```
front end ──(Google button)──▶ Google ──▶ ID token ──▶ POST /api/auth/google/ ──▶ our JWT pair
```

The view validates the token with Google, checks it was issued for *our*
`GOOGLE_CLIENT_ID` (never accept a valid token minted for another app), requires a
verified email, finds or creates the user, and refuses accounts with 2FA enabled
(`403`). Full walk-through with curl and status codes: [integrations.md](integrations.md),
section 4.

---

# Part B - Two-factor authentication with TOTP

## B1. Authentication factors

| Factor | Example |
|--------|---------|
| Something you **know** | password |
| Something you **have** | phone with an authenticator app |
| Something you **are** | fingerprint |

2FA = two *different* factors. Even if an attacker learns the password, they still need your phone.

## B2. How TOTP works

**TOTP** = Time-based One-Time Password (RFC 6238). It needs no network at login time.

```
        SETUP (once)                                 EVERY LOGIN
  server makes random secret  --- QR code --->  phone stores the secret
  server stores the secret                      
                                                phone:  code = HMAC(secret, floor(time / 30))  -> 6 digits
                                                server: computes the same thing -> compares
```

- **Shared secret**: a random base32 string (e.g. `JBSWY3DPEHPK3PXP`). Both sides keep it. Treat it like a password.
- **Time step**: Unix time divided by 30 seconds. Both sides agree on the step number because both clocks are roughly right.
- **Code**: HMAC-SHA1 of the step number keyed by the secret, truncated to 6 digits.
- A new code every 30 seconds; an old one stops working.

The secret is handed to the phone by scanning a QR code that encodes an `otpauth://` URI:

```
otpauth://totp/Sauti:amina?secret=JBSWY3DPEHPK3PXP&issuer=Sauti
```

(illustrative; your site name and secret differ)

## B3. The helper module `accounts/twofactor.py`

```python
"""Helpers for time-based one-time passwords (TOTP, RFC 6238).

Works with any authenticator app (Google Authenticator, Authy, 1Password...).
"""
import io

import pyotp
from django.conf import settings
import qrcode
import qrcode.image.svg


def new_secret():
    return pyotp.random_base32()


def provisioning_uri(secret, username):
    return pyotp.TOTP(secret).provisioning_uri(name=username, issuer_name=settings.SITE_NAME)


def qr_svg(uri):
    """Return the otpauth URI as an inline SVG QR code (no Pillow needed)."""
    image = qrcode.make(uri, image_factory=qrcode.image.svg.SvgPathImage, box_size=8)
    buffer = io.BytesIO()
    image.save(buffer)
    return buffer.getvalue().decode()


def verify_code(secret, code):
    """Accept the current code plus/minus one 30s step to tolerate clock drift."""
    code = (code or "").strip().replace(" ", "")
    return bool(secret) and code.isdigit() and pyotp.TOTP(secret).verify(code, valid_window=1)
```

| Function | What it does |
|----------|--------------|
| `new_secret()` | cryptographically random base32 secret (`pyotp`) |
| `provisioning_uri()` | the `otpauth://` URI; `issuer_name` is the site name shown in the app |
| `qr_svg()` | renders the URI as an inline **SVG** string, so no image file and no Pillow dependency |
| `verify_code()` | cleans user input, requires digits, and accepts the current step **plus or minus one** (`valid_window=1`) to forgive clocks that are up to ~30s off |

Keeping this logic in a small, framework-free module makes it easy to unit-test and reuse.

## B4. The database fields

On `Profile` (`accounts/models.py`):

```python
    two_factor_enabled = models.BooleanField(default=False)
    totp_secret = models.CharField(max_length=64, blank=True)
```

Added by migration `0003_profile_totp_secret_profile_two_factor_enabled.py`.

## B5. The form

```python
class OTPForm(forms.Form):
    """Six-digit code from the authenticator app."""

    code = forms.CharField(
        label="Authentication code",
        max_length=8,
        widget=forms.TextInput(attrs={
            "autofocus": True,
            "autocomplete": "one-time-code",
            "inputmode": "numeric",
            "placeholder": "123456",
        }),
    )
```

`autocomplete="one-time-code"` and `inputmode="numeric"` give mobile users a numeric keypad and
auto-fill suggestions. It is a plain `forms.Form` because nothing is saved directly.

## B6. Enabling 2FA: the setup view

`accounts/views.py`:

```python
SESSION_SETUP_SECRET = '2fa_setup_secret'

@login_required
def two_factor_setup(request):
    """Show a QR code, then enable 2FA once the user proves their app works."""
    profile_obj, _ = Profile.objects.get_or_create(user=request.user)
    if profile_obj.two_factor_enabled:
        return render(request, 'accounts/two_factor_setup.html', {'enabled': True})

    secret = request.session.get(SESSION_SETUP_SECRET)
    if not secret:
        secret = request.session[SESSION_SETUP_SECRET] = twofactor.new_secret()

    form = OTPForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        if twofactor.verify_code(secret, form.cleaned_data['code']):
            profile_obj.totp_secret = secret
            profile_obj.two_factor_enabled = True
            profile_obj.save(update_fields=['totp_secret', 'two_factor_enabled'])
            request.session.pop(SESSION_SETUP_SECRET, None)
            messages.success(request, 'Two-factor authentication is now enabled.')
            return redirect('profile')
        form.add_error('code', 'That code is not valid. Try again.')

    uri = twofactor.provisioning_uri(secret, request.user.get_username())
    return render(request, 'accounts/two_factor_setup.html', {
        'enabled': False,
        'form': form,
        'secret': secret,
        'qr_svg': twofactor.qr_svg(uri),
    })
```

Key design decisions:

1. **The secret is held in the session first**, not the database. If the user abandons setup, nothing is saved and 2FA is not half-enabled.
2. **Prove it works before turning it on.** The user must enter a valid code from their app. This prevents lock-out from a mis-scanned QR code.
3. The same secret is reused if the page is reloaded (it is read back from the session), so a QR code already scanned stays valid.
4. `save(update_fields=[...])` writes only those two columns.

The template `accounts/templates/accounts/two_factor_setup.html` shows the QR code and a manual-entry key:

```html
<div class="mx-auto mb-3 w-48">{{ qr_svg|safe }}</div>
<p class="mb-5 text-center text-xs text-slate-500">Can't scan? Enter this key manually:<br><code class="font-mono text-slate-800">{{ secret }}</code></p>
{% include 'accounts/includes/form.html' with submit_label='Enable 2FA' %}
```

`|safe` is acceptable here because the SVG is produced by our own code from a string we generated; never use it with user-supplied content.

## B7. Gating the login: the two-step flow

The core idea: after the password is correct, **do not call `login()` yet**. Park the user id in the
session, ask for the code, and only then log in.

```
 POST /accounts/login/  (password OK, 2FA enabled)
   |  session['2fa_user_id'] = user.pk       <- "half logged in"; request.user is still anonymous
   v
 302 /accounts/2fa/verify/
   |  POST code
   |  valid?  ---- no ----> error, count the try (max 5), then wipe pending state -> /accounts/login/
   v yes
 login(request, user, backend=...)   -> real session, audit log "login" event
 302 next_url
```

The project's `LoginView` subclass (`accounts/views.py`):

```python
SESSION_PENDING_USER = '2fa_user_id'
SESSION_PENDING_BACKEND = '2fa_backend'
SESSION_PENDING_NEXT = '2fa_next'
SESSION_PENDING_TRIES = '2fa_tries'
SESSION_SETUP_SECRET = '2fa_setup_secret'
MAX_OTP_TRIES = 5


class LoginView(auth_views.LoginView):
    """Password login that pauses for a TOTP code when 2FA is switched on."""

    authentication_form = LoginForm

    def form_valid(self, form):
        user = form.get_user()
        profile_obj = Profile.objects.filter(user=user).first()
        if profile_obj and profile_obj.two_factor_enabled:
            # Do not log in yet: remember who passed the password step.
            self.request.session[SESSION_PENDING_USER] = user.pk
            self.request.session[SESSION_PENDING_BACKEND] = user.backend
            self.request.session[SESSION_PENDING_NEXT] = self.get_success_url()
            self.request.session[SESSION_PENDING_TRIES] = 0
            return redirect('two_factor_verify')
        return super().form_valid(form)
```

`form_valid` is only reached when the password was right. The parent's `form_valid` is what calls
`login()`; by returning a redirect instead, we skip it. `get_success_url()` is evaluated now so the
(already validated) `next` target survives the detour. `user.backend` is the dotted path set by
`authenticate()`; `login()` needs it later.

The verify view:

```python
def two_factor_verify(request):
    """Second login step: check the authenticator code, then log in."""
    user_id = request.session.get(SESSION_PENDING_USER)
    user = User.objects.filter(pk=user_id).first() if user_id else None
    if user is None:
        return redirect('login')

    form = OTPForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        tries = request.session.get(SESSION_PENDING_TRIES, 0) + 1
        request.session[SESSION_PENDING_TRIES] = tries
        if tries > MAX_OTP_TRIES:
            _clear_pending(request)
            messages.error(request, 'Too many incorrect codes. Please log in again.')
            return redirect('login')
        if twofactor.verify_code(user.profile.totp_secret, form.cleaned_data['code']):
            backend = request.session[SESSION_PENDING_BACKEND]
            next_url = request.session.get(SESSION_PENDING_NEXT) or settings.LOGIN_REDIRECT_URL
            _clear_pending(request)
            login(request, user, backend=backend)
            return redirect(next_url)
        form.add_error('code', 'That code is not valid. Try again.')
    return render(request, 'accounts/two_factor_verify.html', {'form': form})
```

- Visiting `/accounts/2fa/verify/` directly (no pending user) redirects to login. The test `test_verify_without_password_step_redirects_to_login` checks this.
- A try counter in the session limits guessing to 5 codes per password step (`MAX_OTP_TRIES`). A 6-digit code has a million possibilities, so unlimited guessing would be dangerous.
- Pending keys are removed with `_clear_pending` on success and on lock-out.

### Disabling 2FA

```python
@login_required
def two_factor_disable(request):
    """Turn 2FA off; requires a current code so a stolen session cannot do it."""
    profile_obj = request.user.profile
    if not profile_obj.two_factor_enabled:
        return redirect('two_factor_setup')

    form = OTPForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        if twofactor.verify_code(profile_obj.totp_secret, form.cleaned_data['code']):
            profile_obj.totp_secret = ''
            profile_obj.two_factor_enabled = False
            profile_obj.save(update_fields=['totp_secret', 'two_factor_enabled'])
            messages.success(request, 'Two-factor authentication has been disabled.')
            return redirect('profile')
        form.add_error('code', 'That code is not valid. Try again.')
    return render(request, 'accounts/two_factor_disable.html', {'form': form})
```

It demands a fresh code so someone who walks up to an unlocked laptop cannot just switch protection off.
The three URLs (from `accounts/urls.py`): `2fa/verify/`, `2fa/setup/`, `2fa/disable/`.

## B7a. Google login and 2FA: the adapter hook

*What was wrong.* The gate above lives in `LoginView.form_valid`. But "Continue with Google" never touches `LoginView`: allauth finishes the OAuth round trip and calls `login()` by itself. So a user who had switched on 2FA could skip the code simply by clicking the Google button. *How it is fixed.* allauth lets you customise its behaviour through an **adapter**, a class whose methods allauth calls at key moments. The project subclasses the default one in `accounts/adapters.py` and registers it with `ACCOUNT_ADAPTER` in settings:

```python
class AccountAdapter(DefaultAccountAdapter):
    def login(self, request, user):
        profile = Profile.objects.filter(user=user).first()
        if profile and profile.two_factor_enabled:
            backend = getattr(user, 'backend', None) or 'allauth.account.auth_backends.AuthenticationBackend'
            request.session[SESSION_PENDING_USER] = user.pk
            request.session[SESSION_PENDING_BACKEND] = backend
            request.session[SESSION_PENDING_NEXT] = get_next_redirect_url(request) or resolve_url(settings.LOGIN_REDIRECT_URL)
            request.session[SESSION_PENDING_TRIES] = 0
            raise ImmediateHttpResponse(redirect('two_factor_verify'))
        super().login(request, user)
```

*Why it works.* `login(request, user)` is the one method allauth calls right before it logs anyone in, so it is the right choke point. For a user with 2FA the adapter does exactly what `LoginView` does: it parks the user in the same four session keys and does **not** call `super().login()`. To stop allauth from carrying on with its own flow, it raises `ImmediateHttpResponse`, an allauth exception that means "stop here and send this response to the browser". The response is a redirect to the same `two_factor_verify` page, whose view then calls the real Django `login()` once the code is right. Users without 2FA fall through to `super().login()` and sign in as before.

Two details worth noticing. The adapter imports the session key names from `accounts/views.py`, so both entry points share one set of constants. And the `backend` falls back to allauth's backend path because `two_factor_verify` later needs a backend string for `login(request, user, backend=...)`.

*Limitation.* The saved `next` comes from allauth's `get_next_redirect_url(request)`, which for a social login is often empty because the `?next=` value travelled through Google and the OAuth state, not this request. So after a social 2FA login the user usually lands on `LOGIN_REDIRECT_URL` rather than on a deep link they originally wanted. That is a convenience gap, not a security one.

## B8. Tests as documentation

`accounts/tests/test_auth.py` has a `TwoFactorTests` class. The test helper generates a secret and a *real* valid code with `pyotp`:

```python
    def test_login_requires_code_when_enabled(self):
        secret = self.enable_2fa()
        response = self.client.post(reverse("login"), {"username": "amina", "password": PASSWORD})
        self.assertRedirects(response, reverse("two_factor_verify"))
        self.assertNotIn("_auth_user_id", self.client.session)
        ...
        ok = self.client.post(reverse("two_factor_verify"), {"code": pyotp.TOTP(secret).now()})
        self.assertRedirects(ok, reverse("home"))
```

`assertNotIn("_auth_user_id", session)` is how you prove "not logged in yet". Run them:

```bash
python manage.py test accounts.tests.test_auth.TwoFactorTests
```

The Google path has its own tests (`GoogleLoginTwoFactorTests`). They do not run a real OAuth flow; they call the adapter directly with a `RequestFactory` request and a fresh session:

```python
    def test_user_with_2fa_is_sent_to_the_code_page_not_logged_in(self):
        ...
        request = self._request()
        with self.assertRaises(ImmediateHttpResponse) as caught:
            AccountAdapter().login(request, user)
        self.assertEqual(caught.exception.response.url, reverse("two_factor_verify"))
        self.assertEqual(request.session["2fa_user_id"], user.pk)
        self.assertNotIn("_auth_user_id", request.session)
```

`assertRaises(...) as caught` hands you the exception so you can inspect the redirect it carries. A second test proves a user *without* 2FA is logged in normally (`_auth_user_id` appears in the session). Testing a hook in isolation like this is often simpler and faster than driving the whole flow through the browser machinery.

More on testing in [09 - Testing](09-testing.md).

## B9. Security notes and known limits

| Topic | Current behavior | Recommendation |
|-------|------------------|----------------|
| Secret storage | `totp_secret` is stored as plain text in the database | A database leak exposes second factors. Consider encrypting the field (for example with a key from the environment). |
| Backup / recovery | There are **no backup codes**. Losing the phone means a locked account | Generate ~10 one-time recovery codes at setup, store only their hashes, and show them once. Until then an admin must clear `two_factor_enabled` and `totp_secret` in the Django admin shell. |
| Brute force | 5 tries per password step | Also rate-limit by IP/account; failed OTP attempts are not written to `AuditLog` |
| Replay | A code can be reused within its ~30-90 s window | Remember the last accepted step and reject repeats |
| Clock drift | `valid_window=1` tolerates about 30 s | Keep servers on NTP |
| Social login | Google sign-in does not go through `LoginView`, but `AccountAdapter.login` (section B7a) pauses it for the same code page. After a social 2FA login the user lands on `LOGIN_REDIRECT_URL`, not on a deep `next` link | Keep `ACCOUNT_ADAPTER` set; optionally carry `next` through the OAuth state |
| Disable | Requires a valid code | Good; keep it |
| Transport | Codes and sessions are only safe over HTTPS | See [12 - Deployment and security](12-deployment-and-security.md) |

## B10. Try it yourself (2FA)

1. Log in as any user and open `http://127.0.0.1:8000/accounts/2fa/setup/` (also linked from the profile page footer).
2. Scan the QR code with your authenticator app. Confirm the issuer shows your `SITE_NAME`.
3. Enter the 6-digit code and press **Enable 2FA**. The profile footer now says "Two-factor authentication (on)".
4. Log out and log in again: after the password you are sent to `/accounts/2fa/verify/`.
5. Enter a wrong code six times: you are thrown back to the login page.
6. Generate codes in a shell to see the mechanics:

```bash
python manage.py shell
```

```python
import pyotp
secret = pyotp.random_base32()
totp = pyotp.TOTP(secret)
code = totp.now()
print(code, totp.verify(code))
from accounts import twofactor
print(twofactor.provisioning_uri(secret, "student1"))
```

7. Locked out during practice? Reset your own flags (macOS/Linux and Windows are identical here):

```python
from accounts.models import Profile
Profile.objects.filter(user__username="student1").update(two_factor_enabled=False, totp_secret="")
```

## Common mistakes

| Symptom | Cause | Fix |
|---------|-------|-----|
| Google error `redirect_uri_mismatch` | URI in the console differs from the one Django sends (host, port, `http` vs `https`, trailing slash) | Register `http://127.0.0.1:8000/accounts/google/login/callback/` exactly and browse via `127.0.0.1` |
| Google error `access_denied` / "app not verified" | Consent screen in Testing mode and your account is not a test user | Add yourself under Test users |
| `SocialApp matching query does not exist` | Provider credentials missing | Set `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` and restart the server |
| Callback links point at `example.com` | Site row never updated | `python manage.py migrate` (runs `0008`), or fix the `Site` row |
| `NoReverseMatch: 'google_login'` | allauth URLs not included, or Google provider missing from `INSTALLED_APPS` | Re-check `config/urls.py` and `INSTALLED_APPS` |
| Authenticator code always "not valid" | Phone/server clock off by more than ~30 s, or you typed the previous code | Enable automatic time on the phone; wait for the next code |
| QR scans but app shows a strange label | `SITE_NAME` env var empty/odd | Set `SITE_NAME` in `.env` |
| `/accounts/2fa/verify/` bounces to login | No pending password step in the session (cookies cleared or opened directly) | Log in with the password first |
| Locked out after losing the phone | No backup codes implemented | Clear the fields via shell (step 7 above) and consider the backup-code exercise |
| Asked for the code after Google login but land on the home page, not the page you wanted | The adapter cannot always recover `next` after the OAuth round trip | Expected; it falls back to `LOGIN_REDIRECT_URL` (section B7a) |
| Google login skips the 2FA code | `ACCOUNT_ADAPTER` missing or mistyped in `settings.py`, so allauth uses its default adapter | Set `ACCOUNT_ADAPTER = 'accounts.adapters.AccountAdapter'` and restart |

## Exercises

1. **Read the flow.** Draw (on paper) the sequence of requests and session keys from clicking "Log in" to being logged in, for a user with 2FA on. Mark where `request.user` is still anonymous.
2. **Settings.** Add `'AUTH_PARAMS': {'access_type': 'online', 'prompt': 'select_account'}` and observe what changes at Google's consent screen. Revert if you dislike it.
3. **Test.** Write a test showing `verify_code` accepts the previous 30-second step but rejects one from 5 minutes ago (hint: `pyotp.TOTP(secret).at(time)` and `unittest.mock.patch` on time, or use `at()` with `for_time` in `verify`).
4. **Audit.** Write failed 2FA attempts to `AuditLog` (use `AuditLog.Event.LOGIN_FAILED` with a `detail="2FA code"`). Where is the best place for the call?
5. **Backup codes (challenge).** Add a `BackupCode` model (hashed with `make_password`, one row per code, `used` flag), generate 10 at setup, show them once, and accept them in `two_factor_verify` as an alternative to a TOTP code. Add tests for single use.

## Recap

- OAuth2 authorization code flow: redirect to the provider, user consents, provider redirects back with a one-time `code`, the server exchanges it (with the secret) for tokens, then logs the user in.
- allauth needs `django.contrib.sites`, `SITE_ID`, the provider app, its middleware, URL includes, and credentials from env vars `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET`.
- The redirect URI registered in Google must equal `/accounts/google/login/callback/` on your exact host.
- Migration `0008` aligns the `Site` row with `SITE_URL` so emailed and OAuth links use the real domain.
- TOTP = shared secret + 30-second time step + HMAC; `pyotp` does the math, `qrcode` draws the QR.
- The 2FA gate works by *not calling `login()`* until a second proof is given, keeping the pending user in the session with a try counter.
- allauth bypasses `LoginView`, so the project hooks `AccountAdapter.login` (via `ACCOUNT_ADAPTER`) and raises `ImmediateHttpResponse` to send Google users to the same 2FA code page.
- Secrets in plain text, no backup codes and failed codes not written to the audit log are the known gaps to improve.

## Next

Continue with [08 - Middleware and signals](08-middleware-and-signals.md).
