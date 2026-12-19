# 26J Django – Class Notes

> **Start here:** the step-by-step course guides are in [`docs/README.md`](docs/README.md).

Teaching notes and working code from the Django class. The project is a blog
platform (`blogs` app) built up lesson by lesson; the git history follows the
same order.

## Lessons

| # | Lesson | Where to look |
|---|--------|---------------|
| 1 | Project setup: `startproject`, apps, settings, `.env` with python-decouple | `config/`, `manage.py` |
| 2 | Models, migrations and the admin | `blogs/models.py`, `blogs/migrations/`, `blogs/admin.py` |
| 3 | Templates: inheritance, base layout and navbar, static pages | `blogs/templates/` |
| 4 | Views and URL routing (home, about, contact, calorie counter) | `blogs/views.py`, `blogs/urls.py` |
| 5 | Forms: `ModelForm`, validation, newsletter subscription | `blogs/forms.py`, `add_blog.html`, `subscribe.html` |
| 6 | REST API with Django REST Framework: serializers, viewsets, routers, pagination | `blogs/serializers.py`, `BlogViewSet`, `AuthorViewSet` |
| 7 | API docs: Swagger UI (drf-spectacular) and ReDoc (drf-yasg) | `/api/docs/`, `/api/redoc/`, `SPECTACULAR_SETTINGS` |
| 8 | API permissions (groups, staff-or-read-only) | `ArticlePermission`, `Author.user` (migration 0003) |
| 9 | PostgreSQL configuration and SQL fundamentals | `config/settings.py`, `blogs/sql.py` |
| 10 | Custom management commands (seeding data) | `blogs/management/commands/seed_blogs.py` |
| 11 | Authentication: built-in login, registration, logout, password reset | `accounts/urls.py`, `accounts/templates/registration/` |
| 12 | Extending the user (Profile), custom form and email-or-username backend | `accounts/models.py`, `accounts/forms.py`, `accounts/backends.py` |
| 13 | Shared auth templates (`auth_base.html`, form partial) | `accounts/templates/` |
| 14 | Google social login (django-allauth) | `SOCIALACCOUNT_PROVIDERS`, `/accounts/google/` |
| 15 | Two-factor authentication (TOTP) | `accounts/twofactor.py`, `/accounts/2fa/setup/` |
| 16 | RBAC: roles, role form, decorators, template filter | `docs/rbac.md`, `accounts/decorators.py`, `accounts/templatetags/` |
| 17 | Custom middleware and signals (role rules, audit log, last seen, publish emails) | `accounts/middleware.py`, `accounts/signals.py`, `blogs/signals.py` |
| 18 | Challenges: auth tests, role dashboard, middleware/signals tests | `accounts/tests/`, `blogs/tests.py`, `/dashboard/` |
| 19 | Engagement: likes and 1-5 star ratings (unique per user, fetch-enhanced icons, API counts) | `blogs/engagement.py`, `includes/engagement.html`, `Like`/`Rating` |
| 20 | Image uploads on Cloudinary: profile photo and article cover image | `config/images.py`, `Profile.avatar`, `Article.image` |
| 21 | Custom admin dashboard (`/manage/`) for the admin role; Django admin restricted to superusers; custom password-reset templates | `console/`, `accounts/admin_site.py`, `accounts/templates/accounts/password/` |
| 22 | Article detail page (full text, cover image, like and star icons, draft preview) | `blogs/views.py::article_detail`, `blogs/templates/article_detail.html` |
| 23 | Comments on articles (post, owner/moderator delete, admin moderation page) and a custom 404 page | `Comment` model, `blogs/views.py::add_comment`, `blogs/templates/404.html` |
| 24 | Integrations: email, M-Pesa STK Push, Google Maps | `docs/integrations.md`, `config/emailing.py`, `payments/` |
| 25 | React front end consuming the API (CORS, JWT) | `docs/13-react-frontend.md`, `frontend/` |
| 26 | Deploying: Django on Render, React on Vercel | `docs/14-deploy-render-and-vercel.md`, `render.yaml`, `build.sh`, `frontend/vercel.json` |

## Setup

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows (use source .venv/bin/activate on macOS/Linux)
pip install -r requirements.txt
```

Create a `.env` file in the project root (it is git-ignored):

```
SECRET_KEY=change-me
DEBUG=True
DB_NAME=...
DB_USER=...
DB_PASSWORD=...
DB_HOST=localhost
DB_PORT=5432
CLOUDINARY_URL=                  # cloudinary://<key>:<secret>@<cloud>, enables image uploads
SITE_NAME=Sauti                  # brand name shown in titles, navbar and emails
SITE_URL=http://localhost:8000   # public base URL, used in emailed links
EMAIL_HOST=smtp.gmail.com        # SMTP, used when DEBUG=False (or EMAIL_BACKEND is set)
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_HOST_USER=
EMAIL_HOST_PASSWORD=
DEFAULT_FROM_EMAIL=Sauti <no-reply@example.com>
GOOGLE_CLIENT_ID=                # optional, only needed for "Continue with Google"
GOOGLE_CLIENT_SECRET=
GOOGLE_MAPS_API_KEY=            # contact-page map (see docs/integrations.md)
FRONTEND_URL=http://localhost:5173   # React app origin(s), comma-separated (CORS)
MPESA_ENVIRONMENT=sandbox        # M-Pesa keys: see docs/integrations.md
# DATABASE_URL=                 # optional hosted Postgres; overrides DB_* when set
```

With `DEBUG=True` emails are printed to the console instead of being sent.
Email, Google Maps and M-Pesa keys are covered in `docs/integrations.md`.

Then:

```bash
python manage.py migrate
python manage.py seed_blogs      # optional sample data
python manage.py createsuperuser
python manage.py runserver
python manage.py test            # auth, RBAC, middleware and signal tests
```

Roles (`admin`, `editor`, `author`, `viewer`) are stored on `Profile.role`; new
users start as `viewer`. Create a superuser with `createsuperuser`, log in to `/admin/`
(superusers only) to give someone the `admin` role, then manage everyone from `/manage/users/`.

## Useful URLs

- `/` – home, `/about/`, `/contact/`, `/counter/`, `/subscribe/`
- `/payments/pay/` (M-Pesa STK Push page); API: `/api/payments/stk-push/`, `/api/payments/{id}/`, `/api/payments/callback/` (Safaricom), `/api/auth/google/` (Google ID token to JWT), `/api/location/`; notes in `docs/integrations.md`
- `/accounts/login/`, `/accounts/register/`, `/accounts/profile/`, `/accounts/2fa/setup/`
- `/manage/` – admin dashboard (users and roles, articles, subscribers, activity log; `admin` role only)
- `/blogs/<id>/` – article page (full text, likes, ratings, comments); `/__404__/` previews the 404 page when `DEBUG=True`
- `/dashboard/` – role-aware article list, `/admin/` – Django admin (**superusers only**)
- `/accounts/google/login/` – Google sign-in (redirect URI: `/accounts/google/login/callback/`)
- `/v1/blogs/`, `/v1/authors/` – REST API
- `/api/docs/` – Swagger UI, `/api/redoc/` – ReDoc, `/api/schema/` – raw OpenAPI schema
- `/admin/` – Django admin
