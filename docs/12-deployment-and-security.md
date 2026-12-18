# 12 - From Laptop to Production: Deployment and Security

Everything so far ran on your computer with `DEBUG=True`. Production is a very
different place: strangers can reach it, data is real, and mistakes cost money
and trust. This guide walks through the changes you must make, using this
project's real `config/settings.py`, and finishes with a security recap and a
pre-launch checklist.

## What you will learn

- What changes between development and production, and why.
- The settings that matter most: `DEBUG`, `SECRET_KEY`, `ALLOWED_HOSTS`,
  `DATABASE_URL`, static files, HTTPS, email, logging.
- How to move data from one database to another safely (and the traps in this
  project's signals).
- How to run `python manage.py check --deploy` and read its output.
- How to handle secrets, leaks and backups.
- A short recap of Django's built-in security features and where this project
  uses them.

## Prerequisites

- [01-project-setup-and-settings.md](01-project-setup-and-settings.md)
  (`.env`, `python-decouple`).
- [02-models-migrations-and-admin.md](02-models-migrations-and-admin.md)
  (migrations).
- [08-middleware-and-signals.md](08-middleware-and-signals.md) (signals matter
  in the data-migration section).
- Helpful: [09-testing.md](09-testing.md) and
  [integrations.md](integrations.md).

A line marked **Recommendation** is advice for you to add; it is **not** in
`config/settings.py` today.

---

## 1. Development vs production

| Concern | Development | Production |
|---------|-------------|------------|
| `DEBUG` | `True` (detailed error pages) | **`False`** (generic error pages) |
| Web server | `runserver` (single, not hardened) | a WSGI server such as gunicorn behind HTTPS |
| Database | local Postgres | managed/hosted Postgres with backups |
| Static files | served by `runserver` | collected once and served by WhiteNoise/CDN |
| Email | printed to the console | real SMTP or an email API |
| Secrets | `.env` on your laptop | environment variables set on the host |
| Traffic | you | the whole internet, including bots |

```
Browser --HTTPS--> [ reverse proxy / platform router ] --HTTP--> [ gunicorn ]
                                                                       |
                                                              Django (config.wsgi)
                                                              /        |         \
                                                       Postgres   Cloudinary   SMTP / M-Pesa
```

## 2. Configuration lives in the environment

The project follows the **twelve-factor** idea: code is the same everywhere,
configuration differs and is read from environment variables.
`python-decouple`'s `config()` reads a real environment variable first, then
your `.env` file, then the default.

```python
SECRET_KEY = config('SECRET_KEY')
DEBUG = config('DEBUG', default=False, cast=bool)
```

Two good design choices are already here:

- `SECRET_KEY` has **no default**. If it is missing, Django refuses to start,
  which is better than silently using a guessable key.
- `DEBUG` defaults to **`False`**. Forgetting to set it gives you the safe mode,
  not the dangerous one.

On a hosting platform you set these in its dashboard ("Environment variables")
instead of uploading a `.env`. Your `.env` is **never committed** (it is in
`.gitignore`) and never uploaded.

### 2.1 `DEBUG`

`DEBUG=True` shows tracebacks, settings and SQL to anyone who triggers an
error. It also keeps every SQL query in memory (a leak on a busy site). In
production it must be `False`. Side effects of `False` that you must prepare
for: static files are no longer served by `runserver` magic (section 6), the
custom `404.html` is used, and `ALLOWED_HOSTS` is enforced.

### 2.2 `SECRET_KEY`

Django uses it to sign sessions, password-reset links, CSRF tokens and cookies.
Here it also signs the JWTs: `"SIGNING_KEY": SECRET_KEY` in `SIMPLE_JWT`.
Anyone who knows it can forge those. So:

- Generate a long random one for production, different from development:
  ```bash
  python -c "from django.core.management.utils import get_random_secret_key as g; print(g())"
  ```
- Store it only in the environment.
- **Rotating it logs everyone out and invalidates reset links and JWTs.** That is
  the correct response to a leak (section 11).

### 2.3 `ALLOWED_HOSTS`

Django rejects requests whose `Host` header is not on this list (defence against
host-header attacks, such as poisoned password-reset links). This project does
not hard-code a domain; it derives the list from the URLs you already configure.
From `config/settings.py`:

```python
SITE_URL = config('SITE_URL', default='http://localhost:8000').rstrip('/')
SITE_DOMAIN = urlparse(SITE_URL).netloc
SITE_USES_HTTPS = SITE_URL.startswith('https://')
```

```python
# Accept requests addressed to the site's own host and to the public callback host
# (the ngrok address Safaricom posts to), plus localhost for development.
ALLOWED_HOSTS += ['localhost', '127.0.0.1'] + [
    host for host in (urlparse(SITE_URL).hostname, urlparse(MPESA_CALLBACK_URL).hostname) if host
]
```

(`ALLOWED_HOSTS = []` is defined earlier in the file and extended here.)
A following line, `ALLOWED_HOSTS = list(dict.fromkeys(ALLOWED_HOSTS))`, removes
duplicates (for example when `SITE_URL` and `MPESA_CALLBACK_URL` share a host)
while keeping the order.
Result: in production set

```
SITE_URL=https://blog.example.com
MPESA_CALLBACK_URL=https://blog.example.com/api/payments/callback/
```

and `blog.example.com` is allowed automatically. If you see
`DisallowedHost: Invalid HTTP_HOST header`, your `SITE_URL` does not match the
domain in the browser. (`localhost` and `127.0.0.1` stay allowed too, which is
harmless but could be removed in a hardened build.) `SITE_URL` also feeds email
links and the allauth protocol, so getting it right matters beyond hosts.

### 2.4 `.env` for production (shape only)

```
SECRET_KEY=<long random string>
DEBUG=False
SITE_URL=https://blog.example.com
SITE_NAME=Sauti
DATABASE_URL=postgresql://...        # from your database provider
CLOUDINARY_URL=cloudinary://...
EMAIL_HOST=...  EMAIL_HOST_USER=...  EMAIL_HOST_PASSWORD=...  DEFAULT_FROM_EMAIL=...
MPESA_ENVIRONMENT=production  MPESA_...   # see integrations.md
GOOGLE_MAPS_API_KEY=...
TRUST_X_FORWARDED_FOR=True           # ONLY if a proxy you control sets X-Forwarded-For
```

`TRUST_X_FORWARDED_FOR` (default `False`) decides whether the audit log believes
the `X-Forwarded-For` header for the visitor's IP. Behind a load balancer the
socket address is the balancer's, so you want the header; but a header is text
any client can forge, so it is only trusted when you turn this on, and you turn
it on only when your proxy overwrites the header. Leave it off when the app is
reachable directly.

Never paste real values into documentation, chat or screenshots.

---

## 3. The database: `DATABASE_URL` or local `DB_*`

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
            ...
```

What each piece does:

| Piece | Meaning |
|-------|---------|
| `DATABASE_URL` | one string: `postgresql://user:password@host:port/dbname`. Hosted providers (Supabase, Neon, Railway, Render) give you exactly this |
| `dj_database_url.config(...)` | turns that string into Django's `DATABASES` dict |
| `conn_max_age=600` | keep a connection open for 10 minutes instead of reconnecting per request (reconnecting to a remote DB is slow) |
| `conn_health_checks=True` | test a reused connection before using it, avoiding errors after the server dropped it |
| `ssl_require=not DEBUG` | demand encrypted connections whenever `DEBUG` is off |
| `DB_*` fallback | the old local setup, when `DATABASE_URL` is empty |

Switching databases is therefore **one line in `.env`**; no code changes.

Tips for hosted Postgres (Supabase and similar):

- Passwords with special characters (`@`, `#`, `/`) must be percent-encoded in the
  URL.
- Providers often offer a *direct* connection and a *pooled* one (e.g. a
  transaction pooler on another port). Run `migrate` against the direct
  connection; check your provider's notes before using a pooler with Django.
- Use a **local** database for the test suite; see the note in
  [09-testing.md](09-testing.md). Tests create and drop a `test_...` database,
  which you do not want on production.
- Do not leave the database open to the whole internet if the provider lets you
  restrict IPs.

---

## 4. Moving data from one database to another

Scenario (this actually happened in this course): the blogs live in a local
Postgres, you switch `.env` to a hosted Postgres with `DATABASE_URL`, run
`migrate`, and the site is empty. Migrations create **tables**, not **rows**.
You must copy the rows.

Django's built-in tool is `dumpdata` (database to JSON) and `loaddata`
(JSON to database). It is database-agnostic, so it also works between SQLite
and Postgres.

### 4.1 The recipe

**Step 1: dump from the OLD database** (make sure `.env` still points at it):

```bash
python manage.py dumpdata --natural-foreign --natural-primary \
    --exclude contenttypes --exclude auth.permission --exclude sessions \
    --exclude admin.logentry --indent 2 -o data.json
```

On Windows PowerShell write it on one line, or use a backtick `` ` `` at the end
of each line instead of `\`.

| Flag | Why |
|------|-----|
| `--natural-foreign --natural-primary` | refer to related rows by natural keys (e.g. a permission by name) instead of numeric ids that differ between databases |
| `--exclude contenttypes` and `auth.permission` | these are auto-created by `migrate` in the new database; their ids differ and loading old ones causes clashes |
| `--exclude sessions` | stale logins; users simply log in again |
| `--exclude admin.logentry` | admin history references content types |
| `-o data.json` | write to a file (avoid `>` redirection on Windows, which can write a wrong encoding) |

**Step 2: point `.env` at the NEW database** (set `DATABASE_URL`) and create the
tables:

```bash
python manage.py migrate
```

**Step 3: stop the surprises** (read 4.2 first), then load:

```bash
python manage.py loaddata data.json
```

**Step 4: verify** with the console or a shell:

```bash
python manage.py shell -c "from blogs.models import Article; print(Article.objects.count())"
```

To override `.env` for a single session without editing the file (environment
variables win over `.env` in `python-decouple`):

```bash
# macOS / Linux
DATABASE_URL="postgresql://..." python manage.py migrate
```

```powershell
# Windows PowerShell
$env:DATABASE_URL = "postgresql://..."; python manage.py migrate
```

### 4.2 Traps specific to this project

This project's signals run during `loaddata` (Django sets `raw=True` on the
signal). They used to ignore that flag, which produced three traps. The signal
traps are now **fixed in code**: `create_profile`, `sync_role_groups` (both in
`accounts/signals.py`) and `notify_subscribers` (`blogs/signals.py`) return early
when `raw=True` (see [08-middleware-and-signals.md](08-middleware-and-signals.md),
section 9.1, and `LoadDataSignalTests`). Reading them is still instructive:

**Trap 1 (fixed): automatic Profiles collided with the loaded Profiles.**
`create_profile` used to run `post_save` for each loaded `auth.User` and create a
`Profile`. A moment later the fixture's own `accounts.profile` rows arrived with
the **same users**. `Profile.user` is a one-to-one (unique) column, so the load
failed with a unique-violation error. The receiver now skips raw loads, so the
fixture's profiles are the only ones:

```python
@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def create_profile(sender, instance, created, raw=False, **kwargs):
    if created and not raw:
        Profile.objects.get_or_create(user=instance)
```

**Trap 2 (still applies): primary-key collisions with users that already
exist.** If you ran `createsuperuser` in the new database before loading, that
superuser has `pk=1`, and the fixture's user with `pk=1` collides (it overwrites,
or fails on the unique username). Load into a database that has **no users
yet**, and create superusers afterwards. No signal fix can help here, because
the clash is in the data itself.

**Trap 3 (fixed): the publish-notification signal emailed everyone.**
`blogs/signals.py::notify_subscribers` fires when an article is saved with
`is_published=True` and was not published before. During `loaddata` every
article looked "new", so **every subscriber was emailed once per published
article**. The receiver now returns early on `raw=True`, so a load emails nobody.

**Belt and braces.** Because a surprise email to real people is expensive, it is
still sensible to load with the console backend. It no longer changes the
outcome, but it costs nothing and protects you if someone later adds a receiver
that forgets `raw`:

```bash
# macOS / Linux
EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend python manage.py loaddata data.json
```

```powershell
# Windows PowerShell
$env:EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"; python manage.py loaddata data.json
```

Setting the variable in your shell overrides `.env` for that command only.

Also remember: `sync_role_groups` no longer touches groups for raw saves, so group
memberships come from the fixture. Dump `auth.group` (and the users' group
links, which are part of the `auth.user` dump) if you want them restored.

### 4.3 Resetting sequences

Postgres gives new rows ids from a *sequence*. If rows were inserted with
explicit ids and the sequence was not advanced, the next `INSERT` fails with
`duplicate key value violates unique constraint ... (id)=(1) already exists`.
Django's `loaddata` resets the sequences of the models it loaded, but if you
copied data another way (`pg_restore`, `COPY`, a GUI tool) you must do it
yourself:

```bash
python manage.py sqlsequencereset auth accounts blogs payments | python manage.py dbshell
```

`sqlsequencereset` prints the SQL; piping it into `dbshell` runs it (needs the
`psql` client installed). If you do not have `psql`, run
`python manage.py sqlsequencereset blogs`, copy the printed statements and
run them in your provider's SQL editor.

### 4.4 Alternative: native Postgres tools

For identical Postgres-to-Postgres copies, `pg_dump` / `pg_restore` are faster
and avoid every signal trap above, but they copy the schema too and need
matching permissions. Use them when both sides are Postgres and you want an
exact copy; use `dumpdata` when you want a portable, inspectable JSON file.

---

## 5. Applying migrations safely in production

- Run `python manage.py migrate` as a **deploy step**, before or while starting
  the new code, never by hand on a live box without a backup.
- Commit migration files (`blogs/migrations/`), never edit applied ones.
- Take a backup first (section 12). Large table changes can lock the table.

## 6. Static files: `collectstatic` and WhiteNoise

With `DEBUG=False` Django does not serve static files. This project uses
**WhiteNoise**, middleware that lets the Django process serve them efficiently
(adding compression and cache-busting hashes). The relevant settings:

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

and `"whitenoise.middleware.WhiteNoiseMiddleware"` sits right after
`SecurityMiddleware` in `MIDDLEWARE` (the correct position).

Deploy step:

```bash
python manage.py collectstatic --noinput
```

It copies static files from every app (including the Django admin's CSS) into
`STATIC_ROOT` (`staticfiles/`) and writes a **manifest** (`staticfiles.json`)
mapping each file to a hashed name (`base.3f2a9c.css`). Templates using
`{% static %}` look the hashed name up in that manifest. If you forget
`collectstatic`, pages that use `{% static %}` (notably the admin) crash with
`ValueError: Missing staticfiles manifest entry`. Do not commit `staticfiles/`
(it is in `.gitignore`); generate it during deployment. (During
`manage.py test` the settings swap in the plain storage, so tests do not need
this step; see [09-testing.md](09-testing.md).) User uploads do not use this system: they go to
Cloudinary ([10-engagement-comments-and-uploads.md](10-engagement-comments-and-uploads.md)).

(The site's own pages load Tailwind CSS from a CDN script in `base.html`, which
is fine for teaching but is a development convenience: it is large, blocks
rendering and needs a third party at runtime. For production, compile Tailwind
into a CSS file served as a static file.)

## 7. HTTPS and secure cookies

Browsers send login cookies and passwords on every request. Without HTTPS,
anyone on the same network can read them. Production must be HTTPS only, and
Django has settings to enforce it.

**Recommendation:** none of the following is in `config/settings.py` today. Add
them (illustrative; the project already computes `SITE_USES_HTTPS` from
`SITE_URL`):

```python
if not DEBUG and SITE_USES_HTTPS:
    SECURE_SSL_REDIRECT = True                    # http:// -> https://
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")   # only behind a proxy that sets it
    SESSION_COOKIE_SECURE = True                  # session cookie only over HTTPS
    CSRF_COOKIE_SECURE = True                     # CSRF cookie only over HTTPS
    SECURE_HSTS_SECONDS = 3600                    # start small; raise to 31536000 (1 year) when sure
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = False                   # only after reading the HSTS preload rules
    CSRF_TRUSTED_ORIGINS = [SITE_URL]             # needed when TLS ends at a proxy
```

| Setting | What it does |
|---------|--------------|
| `SECURE_SSL_REDIRECT` | sends plain-HTTP requests to HTTPS |
| `SECURE_PROXY_SSL_HEADER` | tells Django the original request was HTTPS when a proxy terminated TLS; without it `SECURE_SSL_REDIRECT` can loop forever. Set it **only** if your proxy overwrites that header |
| `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE` | browsers refuse to send these cookies over plain HTTP |
| `SECURE_HSTS_SECONDS` | tells browsers "only ever use HTTPS for this site" for that many seconds. Start with a small value: a mistake is sticky |
| `CSRF_TRUSTED_ORIGINS` | scheme + host origins allowed to POST; needed behind a TLS-terminating proxy |

Already present: `SecurityMiddleware`, `CsrfViewMiddleware` and
`XFrameOptionsMiddleware` are in `MIDDLEWARE`.

## 8. Running the app: WSGI and gunicorn

`runserver` is for development only. Production uses a WSGI server that talks to
Django through `config/wsgi.py` (`application = get_wsgi_application()`).

`gunicorn` is **not** in `requirements.txt` yet; add it:

```bash
pip install gunicorn
gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers 3
```

(Illustrative; on many platforms this is the command you put in a `Procfile` or
start command.) Gunicorn runs on Linux/macOS. On Windows hosts use `waitress`
(`waitress-serve --port=8000 config.wsgi:application`) or deploy to Linux.
A common rule of thumb for workers is `2 x CPU cores + 1`.

## 9. `check --deploy`

Django can audit your settings for you:

```bash
python manage.py check --deploy
```

Run it with the **production** environment variables (so `DEBUG=False`). It
prints warnings such as:

```
?: (security.W004) You have not set a value for the SECURE_HSTS_SECONDS setting. ...
?: (security.W008) Your SECURE_SSL_REDIRECT setting is not set to True. ...
?: (security.W012) SESSION_COOKIE_SECURE is not set to True. ...
?: (security.W016) You have 'django.middleware.csrf.CsrfViewMiddleware' in your MIDDLEWARE, but you have not set CSRF_COOKIE_SECURE to True. ...
```

(illustrative; exact wording and numbers vary by Django version). Each code
(`W004`, ...) is searchable in the Django docs. With the section 7 settings
applied, the list should be empty or very short. Treat it as a pre-flight
checklist; make it part of your deploy.

## 10. Email in production

```python
EMAIL_BACKEND = config(
    'EMAIL_BACKEND',
    default='django.core.mail.backends.console.EmailBackend' if DEBUG
    else 'django.core.mail.backends.smtp.EmailBackend',
)
```

- `DEBUG=True` prints emails to the terminal (no risk of mailing real people).
- `DEBUG=False` uses SMTP with `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USE_TLS`,
  `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`.
- Gmail SMTP needs an **app password**, not your normal password, and has low
  daily limits. For a real product use a transactional email provider (SMTP or
  API) and set up SPF/DKIM for your domain so mail does not land in spam.
- `DEFAULT_FROM_EMAIL` must be an address your provider allows you to send from.
- `config/emailing.py` logs failures and returns `False` instead of crashing, so
  an SMTP outage cannot break sign-ups. That only helps if you **read the logs**
  (next section).

See [integrations.md](integrations.md) for the full email, M-Pesa and Maps flow.

## 11. Logging and monitoring

`settings.py` has no `LOGGING` block, so Django's defaults apply: with
`DEBUG=False` errors are emailed to `ADMINS` (empty here, so nobody) and
messages from `logger.exception(...)` go to the server's stderr, which most
platforms capture in a log viewer. **Recommendation** (illustrative): log to
the console explicitly so the platform collects it:

```python
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
    "loggers": {"django.request": {"handlers": ["console"], "level": "WARNING", "propagate": False}},
}
```

Consider an error tracker (Sentry or similar) so you hear about exceptions before
users tell you. Never log passwords, tokens, full card or M-Pesa secrets.

## 12. Secrets, leaks and backups

**Never commit `.env`.** It is already in `.gitignore`. Check before every
commit:

```bash
git status
git check-ignore -v .env      # should print the .gitignore rule
```

If a secret reaches git history (even for one minute), assume it is public:

1. **Rotate it at the source first**: regenerate the Cloudinary key, Google
   OAuth secret, M-Pesa consumer secret, Maps key, SMTP password and database
   password; change `SECRET_KEY`.
2. Update the production environment and redeploy.
3. Only then clean git history (`git filter-repo` or BFG); history rewriting
   does not un-leak a secret that was already pushed.
4. Restrict keys: the Maps key by HTTP referrer; database by IP if possible.

**Backups.** Hosted databases usually offer scheduled backups: enable them and
**test a restore** (a backup you have never restored is a hope, not a backup).
A manual copy:

```bash
pg_dump "$DATABASE_URL" -Fc -f backup.dump      # restore with pg_restore
python manage.py dumpdata --natural-foreign --natural-primary \
    --exclude contenttypes --exclude auth.permission --exclude sessions -o backup.json
```

Backups contain personal data: store them encrypted and outside the repo.

---

## 13. Django security recap

Django is secure by default if you do not turn the protections off. Here is what
protects what, and where this project uses it.

| Threat | Django's defence | In this project |
|--------|------------------|-----------------|
| **CSRF** (another site makes your browser POST) | `CsrfViewMiddleware` plus `{% csrf_token %}` | every form has `{% csrf_token %}`; the only `@csrf_exempt` is the M-Pesa callback, protected instead by a secret token compared with `hmac.compare_digest` |
| **XSS** (injected script runs on your page) | templates **auto-escape** `<`, `>`, quotes | comments and article bodies are escaped (tests assert `&lt;`); never use `|safe` on user input |
| **SQL injection** | the ORM sends parameters separately from SQL | all queries use the ORM (`blogs/sql.py` holds SQL study notes only and is never executed). If you ever write raw SQL, always pass values as parameters (`cursor.execute(sql, [value])`), never f-strings |
| **Clickjacking** (your page in a hidden frame) | `XFrameOptionsMiddleware` sends `X-Frame-Options: DENY` | middleware is enabled |
| **Weak passwords / theft** | PBKDF2 hashing with salt, `AUTH_PASSWORD_VALIDATORS` | validators enabled; passwords never stored in plain text; 2FA available ([07-social-login-and-two-factor.md](07-social-login-and-two-factor.md)) |
| **Open redirect** (`?next=https://evil`) | `url_has_allowed_host_and_scheme` | used for `next` in the like/rate, console and role views; tested |
| **Mass assignment** (user sets fields they should not, such as `role` or `user`) | forms and serializers list their fields explicitly | `CommentForm` exposes only `body`; `user` and `article` come from the request/URL |
| **Broken access control** | decorators, middleware, object-level checks | `role_required`, `ROLE_PROTECTED_PATHS`, `can_edit_article`, `can_delete_comment`; unauthorised drafts return 404 |
| **Malicious uploads** | validate type and size, store off-site | `config/images.py`, Cloudinary ([10-engagement-comments-and-uploads.md](10-engagement-comments-and-uploads.md)) |
| **Header injection in email** | Django's mail API rejects newlines in headers | tested in `test_header_injection_is_not_sent` |
| **Session theft** | `HttpOnly` session cookie by default; add `Secure` over HTTPS | see section 7 |

### 13.1 Rate limiting and brute force (ideas, not implemented)

Nothing in this project limits how fast a client may try passwords or hit
endpoints, except the 2FA code limit (`MAX_OTP_TRIES = 5` in
`accounts/views.py`). Ideas, in order of effort:

1. Put a rate limit at the edge (your host, Cloudflare, or Nginx `limit_req`).
2. Add **`django-axes`** to lock out repeated failed logins by user/IP.
3. Add **`django-ratelimit`** decorators to the contact form, subscribe, comment
   and login views.
4. Use DRF **throttling** (`DEFAULT_THROTTLE_CLASSES`, `DEFAULT_THROTTLE_RATES`)
   for the API; note the token endpoints are a common brute-force target.
5. Use the audit log ([11-admin-dashboard.md](11-admin-dashboard.md)) to watch for
   spikes in failed logins.

Remember that IPs taken from `X-Forwarded-For` can be forged unless your proxy
overwrites the header. The audit log therefore ignores that header unless
`TRUST_X_FORWARDED_FOR=True` (section 2.4), and a rate limiter keyed on IP
should follow the same rule.

### 13.2 Other habits

- Keep dependencies updated (`pip list --outdated`) and pin versions in
  `requirements.txt`, as this project does.
- Give each person and service the **least privilege** they need: roles for
  users, a limited database user for the app.
- Do not expose the API docs or the admin on guessable paths if you do not need
  them (consider changing `admin/`).
- Never trust client input, including hidden form fields and headers.

---

## 14. Pre-launch checklist

Copy this into your deploy ticket.

**Settings**
- [ ] `DEBUG=False` in production
- [ ] New long random `SECRET_KEY`, only in the environment
- [ ] `SITE_URL` is the real `https://` domain (drives `ALLOWED_HOSTS`, emails)
- [ ] `TRUST_X_FORWARDED_FOR` is `True` only if your proxy sets that header
- [ ] `ALLOWED_HOSTS` contains only what you expect (print it in a shell)
- [ ] HTTPS settings from section 7 added; HSTS started small
- [ ] `python manage.py check --deploy` is clean

**Data**
- [ ] `DATABASE_URL` set; connection uses SSL
- [ ] `python manage.py migrate` run; no pending migrations
- [ ] Data copied (section 4); emails disabled during `loaddata` as a precaution
- [ ] Sequences OK (create a test row)
- [ ] Automated backups on and a restore tested

**Assets**
- [ ] `python manage.py collectstatic --noinput` in the deploy script
- [ ] `CLOUDINARY_URL` set; test an upload
- [ ] Tailwind compiled for production (optional but recommended)

**Integrations**
- [ ] SMTP/API credentials set; send a real test email; SPF/DKIM done
- [ ] M-Pesa: `MPESA_ENVIRONMENT=production`, real shortcode and passkey,
  HTTPS `MPESA_CALLBACK_URL` on your domain, `MPESA_CALLBACK_SECRET` set
- [ ] Google Maps key restricted by referrer and to the Maps JavaScript API
- [ ] Google OAuth redirect URI updated to the production domain

**Security**
- [ ] `.env` not in git; no secrets in the repo or its history
- [ ] A superuser created with a strong password; 2FA on for admins
- [ ] Rate limiting plan for login, contact and API token endpoints
- [ ] Logging reaches a place you actually look

**Operations**
- [ ] Tests pass: `python manage.py test` (settings force in-memory SQLite, so no hosted database is touched)
- [ ] A rollback plan (previous release + database backup)
- [ ] Custom 404 and 403 pages checked with `DEBUG=False`

## Try it yourself

1. **Run the audit.** In a terminal, with `DEBUG=False`:
   ```bash
   # macOS / Linux
   DEBUG=False python manage.py check --deploy
   ```
   ```powershell
   # Windows PowerShell
   $env:DEBUG = "False"; python manage.py check --deploy; Remove-Item Env:DEBUG
   ```
   Note every warning. Then add the section 7 settings (in a throwaway branch)
   and run it again.
2. **See `ALLOWED_HOSTS` being derived.**
   ```bash
   python manage.py shell -c "from django.conf import settings; print(settings.ALLOWED_HOSTS)"
   ```
   Change `SITE_URL` in `.env` to `https://blog.example.com` and run it again.
3. **Practise a data move on a copy.** Create an empty local Postgres database,
   set `DATABASE_URL` to it, `migrate`, then follow section 4 using a dump from
   your main database. Use the console email backend.
4. **Test the static manifest.** Run `python manage.py collectstatic --noinput`,
   look inside `staticfiles/`, find `staticfiles.json`.
5. **Generate a key** with the one-liner in section 2.2.

## Common mistakes

| Symptom | Cause | Fix |
|---------|-------|-----|
| `DisallowedHost: Invalid HTTP_HOST header` | domain not in `ALLOWED_HOSTS` | set `SITE_URL` to the real domain |
| `ValueError: Missing staticfiles manifest entry` | `collectstatic` not run | run it in the deploy step |
| Site works but has no CSS in the admin | static files not collected / WhiteNoise missing | `collectstatic`; check `MIDDLEWARE` order |
| Redirect loop after `SECURE_SSL_REDIRECT=True` | TLS ends at a proxy and Django does not know | set `SECURE_PROXY_SSL_HEADER` (only if the proxy sets it) |
| `403 CSRF verification failed` on every form after enabling HTTPS | origin mismatch behind a proxy | add `CSRF_TRUSTED_ORIGINS = ["https://your.domain"]` |
| `loaddata` fails: duplicate key on `accounts_profile.user_id` | a receiver ignored `raw=True` (fixed in this project) or users already exist in the target | section 4.2, traps 1 and 2 |
| Subscribers got dozens of emails after a data load | a receiver emailed during the load (fixed here via `raw`) | keep the guard; also load with the console email backend (trap 3) |
| `duplicate key value violates unique constraint ... (id)` on a new row | sequence behind the max id | `sqlsequencereset` (section 4.3) |
| `permission denied to create database` when testing | tests pointed at hosted DB (not the case with `manage.py test`, which forces in-memory SQLite) | run tests through `python manage.py test` |
| Secrets appear in GitHub | `.env` or a key committed | rotate first, clean history second |
| Emails fail silently in production | SMTP error is logged, not raised | read the logs; fix credentials |

## Exercises

1. **Easy.** List every setting in `config/settings.py` that reads from `.env`
   and mark which have no default (so the app will not start without them).
2. **Easy.** Write a one-paragraph explanation, for a teammate, of why
   `ssl_require=not DEBUG` is a good idea.
3. **Medium.** Add the HTTPS block from section 7 to a copy of the settings and
   make `check --deploy` pass with no security warnings. Which warning was the
   hardest to clear and why?
4. **Medium.** `create_profile` already ignores `raw` loads. Prove it with a
   test that calls `call_command("loaddata", ...)` using a small fixture file
   (user plus profile) instead of the serializer round trip used in
   `LoadDataSignalTests`, and check there is exactly one Profile afterwards.
5. **Harder.** Add `django-ratelimit` (or write a tiny decorator that counts
   failed attempts in the cache) to the contact form: at most 5 submissions per
   hour per IP. Write tests for the 6th request.

## Recap

- Production changes four things most: `DEBUG=False`, a private
  `SECRET_KEY`, correct `ALLOWED_HOSTS` and HTTPS.
- Configuration is read from environment variables; `.env` is for your laptop
  and is never committed.
- `DATABASE_URL` selects a hosted database; the local `DB_*` settings are the
  fallback. Migrations move structure, `dumpdata`/`loaddata` move rows.
- When loading data, signals must honour `raw=True` (this project's do, so no
  duplicate Profiles or mass emails), but pk collisions and sequence resets are
  still yours to handle.
- `collectstatic` + WhiteNoise serves static files; `check --deploy` audits
  your settings; gunicorn runs the app.
- Rotate leaked secrets first, clean history second, and test your backups.
- Django's defaults (CSRF, auto-escaping, ORM, password hashing, clickjacking
  header) protect you only if you keep them on and use forms, the ORM and
  templates the intended way.

## Next

Continue with [integrations.md](integrations.md) for email, M-Pesa and Google
Maps end to end. Docs index: [README.md](../README.md).
