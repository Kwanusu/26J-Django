# 26J Django – Class Notes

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
| 7 | API docs with drf-spectacular (Swagger UI) | `/api/docs/`, `SPECTACULAR_SETTINGS` |
| 8 | Authentication and role-based permissions (groups, staff-or-read-only) | `ArticlePermission`, `Author.user` (migration 0003) |
| 9 | PostgreSQL configuration and SQL fundamentals | `config/settings.py`, `blogs/sql.py` |
| 10 | Custom management commands (seeding data) | `blogs/management/commands/seed_blogs.py` |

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
```

Then:

```bash
python manage.py migrate
python manage.py seed_blogs      # optional sample data
python manage.py createsuperuser
python manage.py runserver
```

## Useful URLs

- `/` – home, `/about/`, `/contact/`, `/counter/`, `/subscribe/`
- `/v1/blogs/`, `/v1/authors/` – REST API
- `/api/docs/` – Swagger UI
- `/admin/` – Django admin
