# Django Course Guides

A project-based path from "what is Django?" to a deployed, secured web app with
authentication, roles, a REST API, payments, email and maps. Every guide explains
the **idea first**, then shows the **real code in this repository** that uses it,
so you can open the file and see it working.

The project is a blog platform (`blogs`, `accounts`, `console`, `payments` apps).
Lesson numbers below match the table in the [main README](../README.md) and the
order of the git history (`git log --oneline --reverse`).

## How to use these guides

1. Read them **in order**: each builds on the previous one.
2. Keep the project open in your editor. When a guide names a file, open it.
3. Run every **Try it yourself** step. You learn Django by running it.
4. Do the **Exercises** on a new git branch (`git switch -c exercise-forms`), so you can always return to `main`.
5. Stuck? Read the **Common mistakes** table at the end of the guide, then the error message from the bottom up.

## Learning path

| # | Guide | Lessons | You will be able to |
|---|-------|---------|---------------------|
| 1 | [Project setup and settings](01-project-setup-and-settings.md) | 1, 9 | create a project, understand `settings.py`, keep secrets in `.env` |
| 2 | [Models, migrations and the admin](02-models-migrations-and-admin.md) | 2, 9, 10 | design tables, query with the ORM, write management commands |
| 3 | [URLs, views and templates](03-urls-views-and-templates.md) | 3, 4, 22, 23 | route requests, write views, build pages from templates |
| 4 | [Forms](04-forms.md) | 5 | validate user input safely with `Form` and `ModelForm` |
| 5 | [REST API](05-rest-api.md) | 6, 7, 8 | build a JSON API with DRF, JWT login, Swagger and ReDoc docs |
| 6 | [Authentication](06-authentication.md) | 11, 12, 13 | log users in/out, reset passwords, extend the user with a profile |
| 7 | [Social login and two-factor](07-social-login-and-two-factor.md) | 14, 15 | add "Continue with Google" and authenticator-app codes |
| 8 | [Role-based access control](rbac.md) | 16 | decide who may do what, in views, URLs, templates and the API |
| 9 | [Middleware and signals](08-middleware-and-signals.md) | 17 | run code on every request or whenever a model changes |
| 10 | [Testing](09-testing.md) | 18 | write tests that protect your app, mock outside services |
| 11 | [Engagement, comments and uploads](10-engagement-comments-and-uploads.md) | 19, 20, 22, 23 | likes, ratings, comments, Cloudinary images |
| 12 | [Admin dashboard](11-admin-dashboard.md) | 21 | build a staff console and lock down Django's admin |
| 13 | [Email, M-Pesa and Google Maps](integrations.md) | 24 | integrate third-party services the safe way |
| 14 | [Deployment and security](12-deployment-and-security.md) | , | ship to production without leaking secrets |
| 15 | [A React front end](13-react-frontend.md) | 25 | build a separate client for your API: CORS, JWT in JavaScript, a readable design |
| 16 | [Deploy to Render and Vercel](14-deploy-render-and-vercel.md) | 26 | put the API and the React app online and connect them |

## The big picture

```
 Browser
   │  HTTP request
   ▼
┌──────────────────────── Django ────────────────────────┐
│ MIDDLEWARE  (security, sessions, CSRF, auth, roles …)   │  ← guide 9
│      │                                                   │
│      ▼                                                   │
│ urls.py ──▶ view ──▶ forms / models (ORM) ──▶ database   │  ← guides 3, 4, 2
│                │                                         │
│                ├──▶ template ──▶ HTML response           │  ← guide 3
│                └──▶ serializer ──▶ JSON response (API)   │  ← guide 5
│                                                          │
│ signals: fire when a model is saved (emails, profiles)   │  ← guide 9
└──────────────────────────────────────────────────────────┘
        │                         │
        ▼                         ▼
   SMTP / M-Pesa / Maps       Cloudinary (images)            ← guides 11, 13
```

## Project map

| Folder | What lives there |
|--------|------------------|
| `config/` | settings, root URLs, WSGI/ASGI, `emailing.py`, `images.py` |
| `blogs/` | articles, authors, comments, likes, ratings, newsletter, REST API |
| `accounts/` | profiles, roles, login/registration, 2FA, middleware, signals, audit log |
| `console/` | the custom admin dashboard at `/manage/` |
| `payments/` | M-Pesa STK Push |
| `docs/` | these guides |

## Command cheat-sheet

| Task | Command |
|------|---------|
| Create venv | `python -m venv .venv` |
| Activate venv | Windows: `.venv\Scripts\activate` · macOS/Linux: `source .venv/bin/activate` |
| Install packages | `pip install -r requirements.txt` |
| Start a project / app | `django-admin startproject config .` · `python manage.py startapp blogs` |
| Run the server | `python manage.py runserver` |
| Create migrations | `python manage.py makemigrations` |
| Apply migrations | `python manage.py migrate` |
| See migration state | `python manage.py showmigrations` |
| Create an admin user | `python manage.py createsuperuser` |
| Seed sample data | `python manage.py seed_blogs` |
| Open a Python shell with your models | `python manage.py shell` |
| Run all tests | `python manage.py test` |
| Run one app / class / test | `python manage.py test payments` · `… blogs.tests.SomeClass` · `… blogs.tests.SomeClass.test_name` |
| Check for problems | `python manage.py check` · `python manage.py check --deploy` |
| Collect static files | `python manage.py collectstatic` |
| Export / import data | `python manage.py dumpdata > data.json` · `python manage.py loaddata data.json` |

## Glossary

| Term | Meaning |
|------|---------|
| **Project** | the whole site: settings plus a set of apps (`config/`) |
| **App** | one self-contained feature (`blogs`, `accounts`, …) |
| **Model** | a Python class that is a database table |
| **Migration** | a versioned change to the database structure |
| **ORM** | lets you query the database with Python instead of SQL |
| **View** | a function/class that takes a request and returns a response |
| **Template** | an HTML file with placeholders filled in by a view |
| **Middleware** | code that wraps every request/response |
| **Signal** | a hook that runs when something happens (e.g. a model is saved) |
| **Serializer** | converts models to JSON and back (DRF) |
| **CSRF** | an attack that tricks a logged-in browser into submitting a form; Django blocks it with a token |
| **JWT** | a signed token a client sends instead of a session cookie |
| **RBAC** | role-based access control: permissions come from a user's role |
| **TOTP** | the 6-digit codes that authenticator apps generate |
| **Callback / webhook** | a request an outside service makes *to your server* |
| **Idempotent** | doing it twice has the same effect as doing it once |
