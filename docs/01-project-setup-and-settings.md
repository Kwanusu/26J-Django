# Guide 01 - Project Setup and Settings

Every Django project starts the same way: an isolated Python environment, a project skeleton, and a settings file that tells Django what your site is made of. This guide walks you from an empty folder to a configured project, and then reads this repository's `config/settings.py` section by section.

## What you will learn

- Why we use a virtual environment and a `requirements.txt`
- The difference between a Django **project** and a Django **app**
- What `startproject`, `startapp` and `manage.py` do
- What every important section of `settings.py` means (`INSTALLED_APPS`, `MIDDLEWARE`, `TEMPLATES`, `DATABASES`, static files, auth, email, `SITE_*`)
- How `python-decouple` and a `.env` file keep secrets out of Git
- How the database setting picks between a hosted Postgres (`DATABASE_URL`) and a local Postgres (`DB_*`)
- How the root `config/urls.py` hands requests to each app
- How a **context processor** makes values available in every template

## Prerequisites

- Python 3.12+ installed (`python --version`)
- Basic Python: functions, imports, dictionaries, `if/else`
- A terminal and a code editor

Next guide: [02 - Models, Migrations and the Admin](02-models-migrations-and-admin.md).

---

## 1. Virtual environments and requirements

**Idea.** Different projects need different package versions. A *virtual environment* (venv) is a private folder of packages for one project, so installing Django 6 here does not break another project that needs Django 4.

**This project** lists its packages in `requirements.txt` (exact pins so everyone gets the same versions):

```text
cloudinary==1.48.0
cryptography==51.0.1
dj-database-url==3.1.2
django-allauth==65.23.1
Django==6.1.3
djangorestframework-simplejwt==5.5.1
djangorestframework==3.18.3
drf-spectacular==0.30.0
drf-yasg==1.21.18
psycopg2-binary==2.9.13
PyJWT==2.15.1
pyotp==2.12.5
python-decouple==3.8
qrcode==8.2
requests==2.34.2
whitenoise==6.12.0
```

| Package | Why we need it |
|---------|----------------|
| `Django` | The framework itself |
| `python-decouple` | Reads settings from `.env` |
| `psycopg2-binary` | Lets Django talk to PostgreSQL |
| `dj-database-url` | Turns a `DATABASE_URL` string into a Django `DATABASES` dict |
| `whitenoise` | Serves static files (CSS/JS) in production |
| `djangorestframework`, `drf-spectacular`, `drf-yasg` | REST API; Swagger UI (spectacular) and ReDoc (yasg) docs (see [05](05-rest-api.md)) |
| `django-allauth`, `pyotp`, `qrcode` | Google login and two-factor auth (see [07](07-social-login-and-two-factor.md)) |
| `cloudinary` | Image uploads (see [10](10-engagement-comments-and-uploads.md)) |
| `requests` | Calls the M-Pesa API (see [integrations](integrations.md)) |

### Try it yourself: create the environment

Windows (PowerShell):

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

macOS / Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

When the venv is active your prompt shows `(.venv)`. Use `pip freeze > requirements.txt` after installing a new package to record it.

> `.venv/` and `.env` are listed in `.gitignore`, so neither is committed.

---

## 2. Project vs app

**Idea.** A Django *project* is the whole website: its settings, root URLs and deployment entry points. An *app* is one self-contained feature (blog, accounts, payments) that could in principle be reused in another project.

```text
26J-Django/                <- repository root
|-- manage.py              <- command-line entry point
|-- config/                <- the PROJECT package (settings, root urls, wsgi/asgi)
|   |-- settings.py
|   |-- urls.py
|   |-- wsgi.py / asgi.py
|-- blogs/                 <- app: articles, comments, likes, ratings, contact
|-- accounts/              <- app: profiles, roles, login, 2FA
|-- console/               <- app: custom admin dashboard (/manage/)
|-- payments/              <- app: M-Pesa STK Push
|-- docs/                  <- these guides
```

How they were created (illustrative - the repo already contains them):

```bash
django-admin startproject config .     # project package named "config", in the current folder
python manage.py startapp blogs        # a new app folder
```

The trailing `.` in `startproject config .` stops Django creating an extra nested folder. Naming the project package `config` (instead of the project name) is a common convention that makes it obvious where settings live.

A new app does nothing until you add it to `INSTALLED_APPS` (section 4).

A typical app contains:

| File | Purpose |
|------|---------|
| `models.py` | Database tables as Python classes ([guide 02](02-models-migrations-and-admin.md)) |
| `views.py` | Functions that receive a request and return a response ([guide 03](03-urls-views-and-templates.md)) |
| `urls.py` | URL patterns for the app (you create it yourself) |
| `admin.py` | Registers models in the Django admin |
| `apps.py` | App configuration |
| `migrations/` | Generated database history |
| `templates/` | HTML for this app |
| `tests.py` | Automated tests ([guide 09](09-testing.md)) |

---

## 3. `manage.py` and the commands you will use daily

`manage.py` sets `DJANGO_SETTINGS_MODULE` and forwards your command to Django. This is the real file:

```python
def main():
    """Run administrative tasks."""
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "Couldn't import Django. Are you sure it's installed and "
            "available on your PYTHONPATH environment variable? Did you "
            "forget to activate a virtual environment?"
        ) from exc
    execute_from_command_line(sys.argv)
```

That error message is the answer to the most common beginner problem: forgetting to activate the venv.

| Command | What it does |
|---------|--------------|
| `python manage.py runserver` | Starts the dev server at http://127.0.0.1:8000/ with auto-reload |
| `python manage.py makemigrations` | Writes migration files from your model changes |
| `python manage.py migrate` | Applies migrations to the database |
| `python manage.py createsuperuser` | Creates an admin login |
| `python manage.py shell` | Python prompt with Django loaded |
| `python manage.py check` | Looks for configuration mistakes |
| `python manage.py test` | Runs tests |
| `python manage.py collectstatic` | Copies all static files to `STATIC_ROOT` (production) |
| `python manage.py seed_blogs` | This project's own command ([guide 02](02-models-migrations-and-admin.md)) |
| `python manage.py startapp <name>` | Creates a new app |

---

## 4. `settings.py`, section by section

`config/settings.py` is ordinary Python that Django imports at startup. Every setting is an UPPERCASE module-level variable. Open the file next to this guide.

### 4.1 Paths and the secret key

```python
BASE_DIR = Path(__file__).resolve().parent.parent
SECRET_KEY = config('SECRET_KEY')
DEBUG = config('DEBUG', default=False, cast=bool)
```

- `BASE_DIR` is the repository root. Build other paths from it: `BASE_DIR / "staticfiles"`.
- `SECRET_KEY` signs cookies, sessions and password-reset links. If it leaks, attackers can forge them. It is read from `.env` with no default, so the app **refuses to start** if you forget it.
- `DEBUG=True` shows detailed error pages and serves some conveniences. **Never** run `DEBUG=True` in production. Notice the safe default is `False`.

### 4.2 Site identity (`SITE_*`)

```python
SITE_NAME = config('SITE_NAME', default='Sauti')
SITE_URL = config('SITE_URL', default='http://localhost:8000').rstrip('/')
SITE_DOMAIN = urlparse(SITE_URL).netloc
SITE_USES_HTTPS = SITE_URL.startswith('https://')
```

These four values describe *who the site is*: brand name, public base URL, the host part, and whether it uses HTTPS. Emails need absolute links (`https://yoursite.com/...`) because an email has no "current page"; `SITE_URL` provides them. `SITE_NAME` shows up in page titles, the navbar and email subjects.

### 4.3 `INSTALLED_APPS`

```python
INSTALLED_APPS = [
    'accounts.admin_config.SuperuserAdminConfig',   # django.contrib.admin, superusers only
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.sites',
    'allauth',
    'allauth.account',
    'allauth.socialaccount',
    'allauth.socialaccount.providers.google',
    'rest_framework',
    'rest_framework_simplejwt',
    'rest_framework_simplejwt.token_blacklist',   # makes RefreshToken.blacklist() (API logout) work
    'drf_spectacular',
    'drf_yasg',            # ReDoc page (see blogs/urls.py)
    'blogs',
    'accounts',
    'console',
    'payments',
]
```

**Idea.** Django only knows about code listed here. It finds each app's models, templates (`APP_DIRS`), migrations, management commands and admin classes through this list.

Three groups:

1. **Django's built-ins** (`auth`, `sessions`, `messages`, `staticfiles`, `sites`).
2. **Third-party apps** (`allauth`, `rest_framework`, ...).
3. **Our apps** (`blogs`, `accounts`, `console`, `payments`).

`rest_framework_simplejwt.token_blacklist` is an app that ships *with* SimpleJWT and owns two tables (outstanding and blacklisted tokens). Without it, `RefreshToken.blacklist()` has nowhere to record anything, so API logout cannot revoke a token. Because it brings migrations, adding it means running `python manage.py migrate` ([guide 05](05-rest-api.md) shows why this matters).

Note the first line: instead of `'django.contrib.admin'` the project uses a custom config class that restricts the Django admin to superusers ([guide 11](11-admin-dashboard.md)).

### 4.4 `MIDDLEWARE`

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

**Idea.** Middleware are layers wrapped around every request, like an onion. A request passes down the list; the response passes back up.

```text
 request  -->  Security -> WhiteNoise -> Session -> ... -> RoleAccess -> view
 response <--  Security <- WhiteNoise <- Session <- ... <- RoleAccess <- view
```

**Order matters.** `AuthenticationMiddleware` needs sessions, so `SessionMiddleware` comes first. Our `RoleAccessMiddleware` needs `request.user`, so it sits after authentication. `WhiteNoiseMiddleware` goes right after `SecurityMiddleware` so static files are answered before heavier layers run. Writing your own middleware is covered in [guide 08](08-middleware-and-signals.md).

### 4.5 `ROOT_URLCONF` and `TEMPLATES`

```python
ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'blogs.context_processors.site',
            ],
        },
    },
]
```

- `ROOT_URLCONF` is the first URL file Django consults (section 7).
- `DIRS` is empty, so there is no project-level `templates/` folder. `APP_DIRS: True` tells Django to look in each installed app's `templates/` folder. That is why `blogs/templates/base.html` is found as simply `'base.html'`.
- `context_processors` are functions that add variables to **every** template (section 6). The first three are Django's: `request` (the request object), `auth` (`user`, `perms`) and `messages`. The last one is ours.

### 4.6 `DATABASES`: hosted vs local Postgres

The file keeps two commented-out blocks (SQLite and plain Postgres) from earlier lessons, then the live logic:

```python
# DATABASE_URL (e.g. a hosted Postgres such as Supabase) wins when set in .env;
# otherwise fall back to the local Postgres described by the DB_* variables.
if config("DATABASE_URL", default=""):
    DATABASES = {
        "default": dj_database_url.config(
            default=config("DATABASE_URL"),
            conn_max_age=600,
            conn_health_checks=True,
            ssl_require=not DEBUG,
        )
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": config("DB_NAME"),
            "USER": config("DB_USER"),
            "PASSWORD": config("DB_PASSWORD"),
            "HOST": config("DB_HOST", default="localhost"),
            "PORT": config("DB_PORT", default="5432"),
        }
    }
```

Decision flow:

```text
.env has DATABASE_URL?
   |-- yes --> parse the URL (user, password, host, port, db name) -> hosted Postgres
   |            conn_max_age=600        reuse connections for 10 minutes
   |            conn_health_checks=True drop dead connections before using them
   |            ssl_require=not DEBUG   force SSL unless developing
   '-- no  --> build the dict from DB_NAME / DB_USER / DB_PASSWORD / DB_HOST / DB_PORT -> local Postgres
```

A `DATABASE_URL` looks like this (illustrative format, not a real value):

```text
postgresql://USER:PASSWORD@HOST:5432/DBNAME
```

Why this design? One codebase, two environments. On your laptop you use a local database; on a server you paste one connection string. The same trick explains the "I switched databases and my blogs vanished" experience: **each database is a separate set of tables and rows.** Pointing the app at a new database shows that database's data, so you must run `migrate` on it and copy or re-seed the data. See [guide 02](02-models-migrations-and-admin.md) and [guide 12](12-deployment-and-security.md).

The first commented block shows SQLite, Django's zero-setup default. It is fine for learning but this project targets PostgreSQL.

**The test-run override.** At the very bottom of `settings.py` there is one more block that replaces `DATABASES` in a special case:

```python
# `manage.py test` must never touch a real database. Django would try to create a
# test_<name> database on whatever DATABASE_URL points at (e.g. Supabase), so tests
# run on in-memory SQLite, and static files skip the WhiteNoise manifest (which
# needs `collectstatic` first).
if 'test' in sys.argv[1:2]:
    DATABASES = {'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': ':memory:'}}
    STORAGES['staticfiles'] = {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'}
```

`sys.argv` is the list of words typed on the command line, so for `python manage.py test` it is `['manage.py', 'test']` and `sys.argv[1:2]` is `['test']`. When Django runs tests it builds a *separate* `test_<name>` database next to your real one. On a hosted server that means creating databases you may not be allowed to create, and slowly. An in-memory SQLite database costs nothing and vanishes afterwards. The same block swaps the static files storage for the plain one, because the WhiteNoise manifest storage refuses to render `{% static %}` until `collectstatic` has produced its manifest. This is a reusable pattern: *make the test run independent of the environment*. [Guide 09](09-testing.md) explains the consequences.

### 4.7 Password validators

`AUTH_PASSWORD_VALIDATORS` lists four built-in checks (not too similar to the username, minimum length, not a common password, not all digits). They run when users register or change passwords.

### 4.8 Authentication settings

```python
AUTHENTICATION_BACKENDS = [
    'accounts.backends.EmailOrUsernameBackend',
    'allauth.account.auth_backends.AuthenticationBackend',
]

SITE_ID = 1
ACCOUNT_EMAIL_VERIFICATION = 'none'
ACCOUNT_DEFAULT_HTTP_PROTOCOL = 'https' if SITE_USES_HTTPS else 'http'
SOCIALACCOUNT_LOGIN_ON_GET = True   # skip the intermediate confirmation page

PASSWORD_RESET_TIMEOUT = 60 * 60 * 24   # reset links expire after 24 hours

LOGIN_URL = 'login'
LOGIN_REDIRECT_URL = 'home'
LOGOUT_REDIRECT_URL = 'home'
```

- `AUTHENTICATION_BACKENDS`: Django tries each backend in order when someone logs in. The first lets users sign in with email *or* username.
- `LOGIN_URL`: where `@login_required` sends anonymous visitors. The values are **URL names**, not paths.
- `LOGIN_REDIRECT_URL` / `LOGOUT_REDIRECT_URL`: where to go after logging in/out.
- `SITE_ID = 1` belongs to `django.contrib.sites`; allauth uses the Site row to build absolute links. The data migration `accounts/migrations/0008_set_site_domain.py` copies `SITE_DOMAIN` into that row (see [guide 02](02-models-migrations-and-admin.md)).
- Details of login, roles and Google are in [06](06-authentication.md), [07](07-social-login-and-two-factor.md) and [rbac](rbac.md).

You will also find project-specific settings (`ROLE_PROTECTED_PATHS`, `LAST_SEEN_INTERVAL`), plus `REST_FRAMEWORK`, `SIMPLE_JWT` and `SPECTACULAR_SETTINGS`. Django ignores unknown names, so apps are free to define their own settings and read them via `django.conf.settings`.

### 4.9 Internationalisation

```python
LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'Africa/Nairobi'
USE_I18N = True
USE_TZ = True
```

`USE_TZ = True` means datetimes are stored in UTC and converted to `TIME_ZONE` for display. That is why the views use `timezone.now()` and `timezone.localdate()` instead of `datetime.now()`.

### 4.10 Static files and WhiteNoise

```python
STATIC_URL = "static/"

STATIC_ROOT = BASE_DIR / "staticfiles"

STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
}
```

**Idea.** *Static files* are CSS, JavaScript and images that ship with your code. In development `runserver` serves them. In production a different server runs your code, so you gather them into one folder with `collectstatic` (`STATIC_ROOT`) and let **WhiteNoise** (the middleware from 4.4) serve that folder directly from Django.

`CompressedManifestStaticFilesStorage` also gzip-compresses them and adds a content hash to filenames (`app.abc123.css`) so browsers cache aggressively but refresh when content changes.

Note: this app loads its CSS framework from a CDN (see [guide 03](03-urls-views-and-templates.md)), so there are few static files of its own, but the admin and DRF pages need them.

### 4.11 Email

```python
EMAIL_BACKEND = config(
    'EMAIL_BACKEND',
    default='django.core.mail.backends.console.EmailBackend' if DEBUG
    else 'django.core.mail.backends.smtp.EmailBackend',
)
EMAIL_HOST = config('EMAIL_HOST', default='localhost')
EMAIL_PORT = config('EMAIL_PORT', default=587, cast=int)
EMAIL_USE_TLS = config('EMAIL_USE_TLS', default=True, cast=bool)
EMAIL_USE_SSL = config('EMAIL_USE_SSL', default=False, cast=bool)
EMAIL_HOST_USER = config('EMAIL_HOST_USER', default='')
EMAIL_HOST_PASSWORD = config('EMAIL_HOST_PASSWORD', default='')
DEFAULT_FROM_EMAIL = config('DEFAULT_FROM_EMAIL', default=f'{SITE_NAME} <no-reply@localhost>')
SERVER_EMAIL = config('SERVER_EMAIL', default=DEFAULT_FROM_EMAIL)
```

The key idea is the **backend**: in development (`DEBUG=True`) emails are *printed in the terminal* instead of sent, so you never email real people by accident. With `DEBUG=False`, the SMTP backend sends through the host in `EMAIL_HOST`. Full details: [integrations](integrations.md).

### 4.12 Integration settings (Maps and M-Pesa)

The bottom of `settings.py` reads values for Google Maps (`GOOGLE_MAPS_API_KEY`, `OFFICE_*`) and M-Pesa (`MPESA_*`). They all follow the same decouple pattern and are explained in [integrations](integrations.md). Finally:

```python
ALLOWED_HOSTS += ['localhost', '127.0.0.1'] + [
    host for host in (urlparse(SITE_URL).hostname, urlparse(MPESA_CALLBACK_URL).hostname) if host
]
```

`ALLOWED_HOSTS` is a security list of hostnames Django will answer. It starts as `[]` earlier in the file and grows here with localhost, the site's own host and the public callback host. Because `SITE_URL` and the callback URL often share a host (or the host is already listed), the next line removes duplicates while keeping the order:

```python
ALLOWED_HOSTS = list(dict.fromkeys(ALLOWED_HOSTS))   # drop duplicates, keep order
```

(`dict.fromkeys` keeps the first occurrence of each key and dicts remember insertion order, a handy Python idiom for de-duplicating a list.)

One more setting lives here, a security switch:

```python
# Believe the X-Forwarded-For header (audit-log IPs) only when a trusted proxy sets it.
TRUST_X_FORWARDED_FOR = config('TRUST_X_FORWARDED_FOR', default=False, cast=bool)
```

Behind a load balancer the real visitor address arrives in the `X-Forwarded-For` header. But that header is just text, and any client can send a fake one. So it is only believed when you set `TRUST_X_FORWARDED_FOR=True`, which you do only when a proxy you control overwrites it ([guide 08](08-middleware-and-signals.md) and [guide 12](12-deployment-and-security.md)).

---

## 5. python-decouple and the `.env` file

**Idea.** Settings that differ between machines (database password, API keys) or that are secret must **not** be hard-coded and committed. Put them in a `.env` file that Git ignores, and read them with `python-decouple`:

```python
from decouple import config

SECRET_KEY = config('SECRET_KEY')                                  # required: no default
DEBUG = config('DEBUG', default=False, cast=bool)                  # optional, converted to bool
EMAIL_PORT = config('EMAIL_PORT', default=587, cast=int)           # optional, converted to int
```

- No `default` -> the variable is **required**; a missing one raises `UndefinedValueError` at startup.
- Everything in `.env` is text. `cast=bool` turns `True`/`False` into real booleans, `cast=int` into integers. Forgetting `cast` is a classic bug: the string `"False"` is truthy!
- Real environment variables override `.env`, which is how production servers supply settings.

A `.env` file is `NAME=value`, one per line, no quotes needed, `#` for comments. **Never commit it, never paste real values into chat, issues or documentation.**

### Variable reference

(Placeholders only. Create your own values.)

| Variable | Required? | What it does |
|----------|-----------|--------------|
| `SECRET_KEY` | yes | Cryptographic signing key. Use a long random string |
| `DEBUG` | no (False) | `True` for development only |
| `DATABASE_URL` | no | Hosted Postgres connection string; if set it wins over `DB_*` |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD` | yes if no `DATABASE_URL` | Local Postgres credentials |
| `DB_HOST`, `DB_PORT` | no | Default `localhost` and `5432` |
| `CLOUDINARY_URL` | no | `cloudinary://<key>:<secret>@<cloud>`; empty disables image uploads |
| `SITE_NAME` | no | Brand name in titles, navbar and emails |
| `SITE_URL` | no | Public base URL used in emailed links |
| `EMAIL_BACKEND` | no | Override the backend chosen from `DEBUG` |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USE_TLS`, `EMAIL_USE_SSL` | no | SMTP connection |
| `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` | no | SMTP login |
| `DEFAULT_FROM_EMAIL`, `SERVER_EMAIL` | no | Sender addresses |
| `TRUST_X_FORWARDED_FOR` | no (False) | `True` only behind a proxy you control; lets the audit log read the visitor IP from `X-Forwarded-For` |
| `CONTACT_RECIPIENT` | no | Who receives contact-form messages |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | no | "Continue with Google" |
| `GOOGLE_MAPS_API_KEY`, `OFFICE_NAME`, `OFFICE_ADDRESS`, `OFFICE_LAT`, `OFFICE_LNG` | no | Contact-page map |
| `MPESA_ENVIRONMENT`, `MPESA_CONSUMER_KEY`, `MPESA_CONSUMER_SECRET`, `MPESA_SHORTCODE`, `MPESA_PASSKEY`, `MPESA_CALLBACK_URL`, `MPESA_CALLBACK_SECRET` | no | M-Pesa STK Push |

A minimal development `.env` (illustrative placeholders):

```text
SECRET_KEY=replace-with-a-long-random-string
DEBUG=True
DB_NAME=blog_db
DB_USER=postgres
DB_PASSWORD=your-local-password
```

Generate a good key with:

```bash
python -c "from django.core.management.utils import get_random_secret_key as k; print(k())"
```

---

## 6. Context processors

**Idea.** Normally a view passes variables to a template via the `context` dictionary. A *context processor* is a function that returns a dictionary that is merged into the context of **every** template rendered with a request. Use it for things every page needs (site name, current user, flash messages).

This project's processor (`blogs/context_processors.py`):

```python
from django.conf import settings


def site(request):
    """Expose the .env-configured site identity to every template."""
    return {"site_name": settings.SITE_NAME, "site_url": settings.SITE_URL, "debug": settings.DEBUG}
```

It is registered in `TEMPLATES` as `'blogs.context_processors.site'`. That is why `base.html` can write `{{ site_name }}` without any view passing it:

```django
<title>{% block title %}{{ site_name }}{% endblock %}</title>
```

Rules for writing one: it takes only `request`, returns a `dict`, and must be fast (it runs on every render).

---

## 7. The root URLconf (`config/urls.py`)

`ROOT_URLCONF` points here. Each `path()` either handles a URL itself or delegates to an app with `include()`:

```python
urlpatterns = [
    path('admin/', admin.site.urls),
    path('manage/', include('console.urls')),
    path('accounts/', include('accounts.urls')),
    path('api/token/', TokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('api/token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    path('api/token/verify/', TokenVerifyView.as_view(), name='token_verify'),
    # Google (and other provider) OAuth endpoints live under /accounts/ so the
    # callback is /accounts/google/login/callback/ (the URI registered with Google).
    path('accounts/', include(build_provider_urlpatterns())),
    path('accounts/', include('allauth.socialaccount.urls')),
    # allauth's own account pages, only needed so its internal URL names resolve.
    path('social/', include('allauth.account.urls')),
    path('', include('payments.urls')),
    path('', include('blogs.urls')),
]
```

Django tries patterns **top to bottom** and uses the first match. `include('blogs.urls')` with prefix `''` means the blog app owns `/`, `/about/`, `/contact/`, and so on. When an app is included under a prefix like `manage/`, the app's own patterns are *appended* to that prefix. The full routing story is in [guide 03](03-urls-views-and-templates.md).

At the bottom, a DEBUG-only route previews the custom 404 page:

```python
if settings.DEBUG:
    # With DEBUG on Django shows its technical 404; this route previews the real page.
    urlpatterns += [
        path('__404__/', lambda request: page_not_found(request, Exception('preview'))),
    ]
```

---

## Try it yourself: first run

1. Clone and enter the repo, create and activate the venv, `pip install -r requirements.txt` (section 1).
2. Create `.env` with at least `SECRET_KEY`, `DEBUG=True` and your local Postgres `DB_*` values (section 5).
3. Create the database (PostgreSQL must be running): see the PostgreSQL section of [guide 02](02-models-migrations-and-admin.md).
4. Check the configuration:
   ```bash
   python manage.py check
   ```
5. Build the tables and start the server:
   ```bash
   python manage.py migrate
   python manage.py createsuperuser
   python manage.py runserver
   ```
6. Open http://127.0.0.1:8000/ and http://127.0.0.1:8000/admin/.
7. Prove the context processor works: change `SITE_NAME` in `.env`, restart the server and watch the navbar brand change.

## Common mistakes

| Symptom | Cause | Fix |
|---------|-------|-----|
| `Couldn't import Django...` | venv not active | Activate it: `.venv\Scripts\Activate.ps1` (Windows) / `source .venv/bin/activate` |
| `decouple.UndefinedValueError: SECRET_KEY not found` | No `.env` file or variable missing | Create `.env` in the folder that contains `manage.py` |
| Changing `.env` has no effect | Server still running with old settings | Stop and restart `runserver` |
| `DEBUG=False` still behaves as debug | Forgot `cast=bool`; `"False"` string is truthy | Use `config('DEBUG', default=False, cast=bool)` |
| `password authentication failed` / `database does not exist` | Wrong `DB_*` values or database not created | Check credentials, create the database |
| Site loads but data is gone after switching `DATABASE_URL` | Different database = different data | `migrate` the new one, then re-seed or copy data |
| `TemplateDoesNotExist: base.html` | App missing from `INSTALLED_APPS` or file in wrong folder | Add the app; keep templates in `<app>/templates/` |
| `DisallowedHost` | Hostname not in `ALLOWED_HOSTS` | Add it (here: derive from `SITE_URL`) |
| `python manage.py test` tries to create a database on the hosted server | Test run used `DATABASE_URL` | Already handled: the `'test' in sys.argv[1:2]` block forces in-memory SQLite |
| `{{ site_name }}` renders empty | Context processor not registered, or template rendered without `request` | Check `TEMPLATES`, use `render(request, ...)` |
| Static files 404 in production | `collectstatic` not run | Run it; WhiteNoise serves `STATIC_ROOT` |

## Exercises

1. **Easy.** Run `python manage.py check` and `python manage.py showmigrations`. What does each tell you?
2. **Easy.** Set `SITE_NAME=MyBlog` in `.env`, restart, and find three places on the site where it appears.
3. **Medium.** Write a new context processor `year` that returns `{"current_year": ...}`, register it in `TEMPLATES`, and use it in the footer instead of `{% now "Y" %}`.
4. **Medium.** Add a new setting `ARTICLES_PER_PAGE = config('ARTICLES_PER_PAGE', default=10, cast=int)`. Read it in a view with `settings.ARTICLES_PER_PAGE`.
5. **Hard.** Create a brand-new app `polls` with `startapp`, register it, add a view that returns `HttpResponse("polls works")`, give it a `urls.py`, and include it in `config/urls.py` under `polls/`.

## Recap

- A venv + `requirements.txt` makes the environment reproducible.
- Project = settings and wiring (`config/`); app = a feature (`blogs/`). Apps must be in `INSTALLED_APPS`.
- `manage.py` is your control panel: `runserver`, `makemigrations`, `migrate`, `check`, `test`.
- `settings.py` is plain Python; secrets come from `.env` through `python-decouple`, with `default=` and `cast=` as needed.
- `DATABASE_URL` wins when present, otherwise `DB_*` configures a local Postgres.
- Middleware order matters; WhiteNoise serves static files in production.
- A context processor adds variables to every template.
- `ROOT_URLCONF` is the entry to routing; apps plug in with `include()`.

Next: [02 - Models, Migrations and the Admin](02-models-migrations-and-admin.md).
