# Guide 02 - Models, Migrations, the ORM and the Admin

Models are where your data lives. In this guide you learn how Python classes become database tables, how migrations keep the database in step with your code, how to query data with the ORM, how raw SQL relates to it, and how the Django admin and custom management commands give you tools for free.

## What you will learn

- Define models with fields, relations, `Meta` options and constraints
- Use the migration workflow: `makemigrations`, `migrate`, `showmigrations`, data migrations
- Query with the ORM: `filter`, `get`, `exclude`, `annotate`, `aggregate`, `select_related`, `F`, `Q`
- Read and write the SQL that sits underneath (`blogs/sql.py` fundamentals)
- Register models in the Django admin and customise it
- Write a custom management command (`seed_blogs`)
- Set up and inspect PostgreSQL

## Prerequisites

- [Guide 01 - Project setup and settings](01-project-setup-and-settings.md) (a running project and a configured database)
- Basic Python classes

---

## 1. Models

**Idea.** A *model* is a Python class that subclasses `django.db.models.Model`. Each class is a **table**, each attribute a **column**, each instance a **row**. Django adds an automatic `id` primary key.

```text
class Article(models.Model)      ->   table blogs_article
    title = CharField(...)       ->   column title  varchar(200)
    author = ForeignKey(Author)  ->   column author_id  (references blogs_author.id)
article = Article(title="Hi")    ->   one row
```

Tables are named `<app>_<model lowercase>`: `blogs_article`, `accounts_profile`.

### 1.1 Real models from this project

`blogs/models.py` (top of file):

```python
class Author(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="author_profile",
    )
    first_name = models.CharField(max_length=255)
    last_name = models.CharField(max_length=255)
    email = models.EmailField(unique=True)
    
    def __str__(self):             
        return f"{self.first_name} {self.last_name}"
        
class Article(models.Model):
    title = models.CharField(max_length=200)
    body = models.TextField()
    author = models.ForeignKey(Author, on_delete=models.CASCADE)
    published_on = models.DateField(auto_now_add=True)
    is_published = models.BooleanField(default=False)
    image = CloudinaryField("image", folder="blogs/articles", null=True, blank=True)

    def __str__(self):
        return self.title
```

### 1.2 Common field types

| Field | Stores | Used in this project |
|-------|--------|----------------------|
| `CharField(max_length=)` | short text (required max length) | `Article.title` |
| `TextField` | long text | `Article.body`, `Comment.body` |
| `EmailField` | text validated as email | `Author.email`, `Subscriber.email` |
| `BooleanField` | True/False | `Article.is_published` |
| `DateField` / `DateTimeField` | dates / timestamps | `published_on`, `created_at` |
| `PositiveIntegerField` | integers >= 0 | `Food.calories` |
| `PositiveSmallIntegerField` | small positive integers | `Rating.stars` |

### 1.3 Field options you will use constantly

| Option | Meaning |
|--------|---------|
| `null=True` | The **database** column may hold `NULL` |
| `blank=True` | **Validation** (forms/admin) allows an empty value |
| `default=` | Value used when none is given |
| `unique=True` | No two rows may share this value (`Author.email`) |
| `choices=` | Restrict to a list (see `Role` in `accounts/models.py`) |
| `auto_now_add=True` | Set to "now" once, when the row is created |
| `auto_now=True` | Set to "now" on every save (`Rating.updated_at`) |
| `db_index=True` | Build an index so lookups are faster (`Comment.created_at`) |
| `validators=[...]` | Extra checks (`MinValueValidator(1)`) |

`null` is about the database; `blank` is about forms. For text fields prefer `blank=True` alone (store empty string), as `Profile.bio` does.

### 1.4 Relationships

| Relation | Meaning | Example here |
|----------|---------|--------------|
| `ForeignKey` | many-to-one | many articles -> one author (`Article.author`) |
| `OneToOneField` | one-to-one | one profile per user (`Profile.user`), one author per user |
| `ManyToManyField` | many-to-many | (not used here; Django makes a join table) |

Every `ForeignKey` needs `on_delete`, which says what happens when the parent row is deleted:

| `on_delete` | Effect | Where |
|-------------|--------|-------|
| `CASCADE` | delete the children too | deleting an `Author` deletes their `Article`s; deleting an `Article` deletes its likes and comments |
| `SET_NULL` | set the FK to `NULL` (needs `null=True`) | `Author.user` - deleting a user keeps the author record |
| `PROTECT` | forbid deleting the parent | (not used here) |

`related_name` names the **reverse** accessor. With `related_name="comments"` on `Comment.article`, you can write `article.comments.all()`. With `related_name="profile"`, `user.profile` works. The reverse of `Like.user` is `user.article_likes`.

Inside a `ForeignKey` the database column is named `<field>_id`, and Django exposes both: `comment.user` (the object, may trigger a query) and `comment.user_id` (just the number). The view `can_delete_comment` uses the cheap one: `comment.user_id == user.id`.

### 1.5 `Meta`, `__str__` and properties

```python
class Comment(models.Model):
    """A reader's comment on a published article."""

    MAX_LENGTH = 1000

    article = models.ForeignKey(Article, on_delete=models.CASCADE, related_name="comments")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="article_comments")
    body = models.TextField(max_length=MAX_LENGTH)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.user} on {self.article}: {self.body[:40]}"
```

- `class Meta` holds table-level options such as default `ordering`.
- `__str__` controls how an object is printed - and how it appears in the admin. Always write one.
- Methods and `@property` add behaviour. `Article.image_url` is a property that builds a Cloudinary URL ([guide 10](10-engagement-comments-and-uploads.md)).
- `settings.AUTH_USER_MODEL` (a string) is the correct way to point at the user model instead of importing `User` directly.

### 1.6 Constraints: rules the database enforces

Validation in forms can be bypassed (an API call, a shell, a bug). A *constraint* is enforced by the database itself. `blogs/models.py`:

```python
class Rating(models.Model):
    """A user's 1-5 star rating of an article (one per user per article)."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="article_ratings")
    article = models.ForeignKey(Article, on_delete=models.CASCADE, related_name="ratings")
    stars = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "article"], name="unique_rating_per_user_article"),
            models.CheckConstraint(condition=models.Q(stars__gte=1, stars__lte=5), name="rating_stars_between_1_and_5"),
        ]
```

| Constraint | Meaning | Effect |
|------------|---------|--------|
| `UniqueConstraint(fields=["user", "article"])` | the *pair* must be unique | A user cannot rate the same article twice; a second `INSERT` raises `IntegrityError` |
| `CheckConstraint(condition=Q(...))` | every row must satisfy the condition | `stars` can never be 0 or 6, even if code forgets to validate |

`Like` has the same unique pair (`unique_like_per_user_article`). Note `CheckConstraint(condition=...)` is the current spelling; older Django versions used `check=`.

---

## 2. Migrations

**Idea.** A migration is a Python file that describes a change to the database schema. Django compares your models to the history of migrations and writes the difference. The history lives in each app's `migrations/` folder and is committed to Git, so teammates and servers rebuild the **same** schema.

```text
 edit models.py --> makemigrations --> 000N_*.py file --> migrate --> tables change
                    (writes a file)     (commit to Git)    (runs SQL)
```

### 2.1 The commands

| Command | Purpose |
|---------|---------|
| `python manage.py makemigrations` | Detect model changes and create migration files |
| `python manage.py makemigrations blogs --name add_x` | Same, for one app with a custom name |
| `python manage.py migrate` | Apply all unapplied migrations |
| `python manage.py migrate blogs 0003` | Move one app to a specific migration (forwards or **backwards**) |
| `python manage.py showmigrations` | List migrations with `[X]` applied / `[ ]` pending |
| `python manage.py sqlmigrate blogs 0004` | Print the SQL a migration would run |

Django records applied migrations in a table called `django_migrations`, which is how it knows what is pending.

### 2.2 This project's history

`blogs/migrations/`:

```text
0001_initial.py       Author, Article, Food
0002_subscriber.py    Subscriber
0003_author_user.py   Author.user link (lesson 8, permissions)
0004_like_rating.py   Like, Rating (+ constraints)
0005_article_image.py Article.image
0006_comment.py       Comment
```

Each file lists `dependencies` (which migration must run first) and `operations`. The first migration begins:

```python
class Migration(migrations.Migration):

    initial = True

    dependencies = [
    ]

    operations = [
        migrations.CreateModel(
            name='Author',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('first_name', models.CharField(max_length=255)),
```

Never hand-edit applied migrations that others have run; make a new migration instead.

### 2.3 Data migrations

Most migrations change structure. A **data migration** changes *rows* using `RunPython`. This project has three in `accounts/migrations/`.

**0002 - backfill profiles.** When the `Profile` model was added, existing users had none. This migration creates one for each:

```python
def create_missing_profiles(apps, schema_editor):
    User = apps.get_model(*settings.AUTH_USER_MODEL.split("."))
    Profile = apps.get_model("accounts", "Profile")
    for user in User.objects.filter(profile__isnull=True):
        Profile.objects.create(user=user)


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(create_missing_profiles, migrations.RunPython.noop),
    ]
```

**0005 - assign initial roles.** Derives a starting role from existing flags and groups:

```python
def assign_roles(apps, schema_editor):
    """Derive a sensible starting role for users created before RBAC existed."""
    Profile = apps.get_model("accounts", "Profile")
    for profile in Profile.objects.select_related("user"):
        user = profile.user
        groups = set(user.groups.values_list("name", flat=True))
        if user.is_superuser or user.is_staff:
            profile.role = "admin"
        elif "Editor" in groups:
            profile.role = "editor"
        elif "Author" in groups:
            profile.role = "author"
        else:
            profile.role = "viewer"
        profile.save(update_fields=["role"])
```

**0008 - set the Site domain.** Points `django.contrib.sites` at your own domain so emailed links are correct:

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

Rules of data migrations:

1. Use `apps.get_model(...)` to get the *historical* model, never `from accounts.models import Profile` (the real model may have changed by the time the migration runs).
2. The second argument to `RunPython` is the reverse function; `RunPython.noop` means "nothing to undo".
3. Make them safe to re-run (`update_or_create`, `filter(profile__isnull=True)`).
4. A data migration depends on the schema migration that created the columns it uses.

Create an empty one with `python manage.py makemigrations accounts --empty --name my_data_fix`.

### 2.4 Switching databases (why blogs "disappeared")

A migration only builds **empty** tables. If you point `DATABASE_URL` at a new database, the schema appears after `migrate`, but the *rows* (articles, users) stayed in the old database. To bring data across:

```bash
# 1) with the OLD database configured
python manage.py dumpdata blogs accounts --natural-foreign --natural-primary -o data.json   # illustrative flags
# 2) point .env at the NEW database, then
python manage.py migrate
python manage.py loaddata data.json
```

Or just re-seed sample data with `python manage.py seed_blogs` (section 6). Remember `data.json` can contain personal data; do not commit it.

---

## 3. The ORM: querying data in Python

**Idea.** Every model has a *manager*, `Model.objects`. Calling it returns a **QuerySet**: a lazy description of a query. Nothing hits the database until you iterate, slice-and-evaluate, call `list()`, `len()`, `bool()`, `.count()`, `.exists()` and so on.

Try these in `python manage.py shell`:

```python
from blogs.models import Article, Author
Article.objects.all()                       # every row
Article.objects.filter(is_published=True)   # WHERE is_published = true
Article.objects.exclude(is_published=True)  # WHERE NOT (...)
Article.objects.get(pk=1)                   # exactly one row, else DoesNotExist / MultipleObjectsReturned
Article.objects.filter(title__icontains="django")  # field lookups use double underscores
Article.objects.order_by("-published_on")   # newest first
Article.objects.count()
```

Create, update, delete:

```python
author = Author.objects.create(first_name="Ann", last_name="Doe", email="ann@example.com")
article = Article(title="Hello", body="...", author=author)
article.save()
article.is_published = True
article.save(update_fields=["is_published"])
article.delete()
```

### 3.1 Lookups across relations

Double underscores traverse foreign keys: `author__first_name__icontains`, `profile__role`. In `console/views.py`:

```python
queryset = queryset.filter(Q(title__icontains=q) | Q(author__first_name__icontains=q)
                           | Q(author__last_name__icontains=q))
```

Common lookup suffixes: `exact`, `iexact`, `contains`, `icontains`, `in`, `gt`, `gte`, `lt`, `lte`, `startswith`, `isnull`, `date`.

### 3.2 `get_or_create`, `update_or_create`

These avoid check-then-insert races. `blogs/views.py` (like toggle) and `seed_blogs.py`:

```python
like, created = Like.objects.get_or_create(user=request.user, article=article)
if not created:
    like.delete()
```

```python
Rating.objects.update_or_create(user=request.user, article=article, defaults={'stars': stars})
```

Combined with the unique constraints from section 1.6, a user can never end up with two likes.

### 3.3 `Q` objects: OR and NOT

`filter(a=1, b=2)` means AND. For OR, combine `Q` objects with `|`, AND with `&`, negate with `~`. From `console/views.py` (user search):

```python
queryset = queryset.filter(
    Q(username__icontains=q) | Q(email__icontains=q)
    | Q(first_name__icontains=q) | Q(last_name__icontains=q)
)
```

`F` objects refer to another column (illustrative, not used in this repo):

```python
from django.db.models import F
Article.objects.filter(updated_on__gt=F("published_on"))   # compare two columns
Food.objects.update(calories=F("calories") + 10)           # increment in the database, no race
```

### 3.4 `aggregate`: one summary value

`aggregate` collapses a whole queryset into a dictionary. The calorie counter in `blogs/views.py`:

```python
items = Food.objects.filter(consumed_on=today) 
...
total_calories = items.aggregate(total=Sum('calories'))["total"] or 0
```

`or 0` handles the empty case (SUM of nothing is `None`). The dashboard in `console/views.py` does two at once:

```python
rating_stats = Rating.objects.aggregate(n=Count("id"), avg=Avg("stars"))
```

### 3.5 `annotate`: a summary value on **each** row

`annotate` adds a computed attribute to every object. `blogs/engagement.py` counts likes, ratings and comments per article in one query:

```python
def with_engagement(queryset):
    """Annotate articles with like_count, rating_count and average_rating."""
    return queryset.annotate(
        like_count=Count("likes", distinct=True),
        rating_count=Count("ratings", distinct=True),
        comment_count=Count("comments", distinct=True),
        average_rating=Avg("ratings__stars"),
    )
```

Afterwards each article has `article.like_count`, `article.average_rating`, and you can even `order_by("-like_count")`. The console's "top articles" does exactly that:

```python
"top_articles": with_engagement(
    Article.objects.filter(is_published=True).select_related("author")
).order_by("-like_count", "-average_rating", "-id")[:5],
```

`distinct=True` is needed because joining several relations at once multiplies rows (3 likes x 4 ratings = 12 joined rows); without it the counts would be wrong.

Also in the dashboard, `values()` + `annotate()` is a **group by**:

```python
role_rows = {r["role"]: r["n"] for r in Profile.objects.values("role").annotate(n=Count("id"))}
```

This is SQL's `SELECT role, COUNT(id) FROM accounts_profile GROUP BY role`.

### 3.6 `select_related` and the N+1 problem

By default, `article.author` runs a **new query** the first time you touch it. Looping over 50 articles and printing the author makes 1 + 50 queries: the **N+1 problem**.

`select_related("author")` does a SQL `JOIN` and fetches the author in the same query (use it for ForeignKey / OneToOne). `home` in `blogs/views.py`:

```python
articles = with_engagement(
    Article.objects.filter(is_published=True).select_related('author').order_by('-published_on', '-id')
)
```

Reaching through two relations works too: `article.comments.select_related('user__profile')` in `_render_article`.

`prefetch_related` is the sibling for reverse/many-to-many relations (it runs a second query and joins in Python; illustrative: `Author.objects.prefetch_related("article_set")`).

### 3.7 Avoiding extra queries by hand

`attach_user_state` in `blogs/engagement.py` shows a related trick. Instead of asking "did this user like this article?" once per article, it fetches every like for the page in **one** query:

```python
liked = set(Like.objects.filter(user=user, article_id__in=ids).values_list("article_id", flat=True))
rated = dict(Rating.objects.filter(user=user, article_id__in=ids).values_list("article_id", "stars"))
```

`values_list(..., flat=True)` returns plain values instead of model objects, which is lighter.

### 3.8 Seeing the SQL

```python
print(Article.objects.filter(is_published=True).query)
```

(The counter view used to print `qs.query` as a teaching aid; that debug `print` was removed, as it should not ship to production.) In the shell you can also inspect `django.db.connection.queries` when `DEBUG=True`.

### 3.9 Slicing and pagination

`queryset[:3]` becomes `LIMIT 3` (see `more = ...[:3]` in `_render_article`). `Paginator` in `console/views.py` builds numbered pages:

```python
def _paginate(request, queryset, per_page=20):
    page = Paginator(queryset, per_page).get_page(request.GET.get("page"))
```

---

## 4. SQL fundamentals (lesson 9)

The ORM generates SQL for you, but you should be able to read it and write it. `blogs/sql.py` in this repo is a **notes file**, not executable code: it holds only comments listing the core statements:

```python
# SELECT - extracts data from the database
# UPDATE - Make changes to existing 
# DELETE - Removes data completely from the db
# INSERT INTO - Adds a new entry of data 
# CREATE DATABASE - Creates a new database
# ALTER DATABASE - Modify the database
# CREATE TABLE - Create a new table
# ALTER TABLE - Modify the table
# DROP TABLE - Delete a table
# CREATE INDEX - Create an index(search key/term)
# DROP INDEX - Delete an index
```

Side-by-side with the ORM (the SQL is what Django generates for PostgreSQL, simplified; table names are `blogs_article`, etc.):

| Goal | ORM | SQL |
|------|-----|-----|
| all published articles | `Article.objects.filter(is_published=True)` | `SELECT * FROM blogs_article WHERE is_published = true;` |
| newest first | `.order_by('-published_on')` | `... ORDER BY published_on DESC;` |
| first 3 | `[:3]` | `... LIMIT 3;` |
| add a row | `Subscriber.objects.create(email=e)` | `INSERT INTO blogs_subscriber (email, created_at) VALUES ('a@b.c', now());` |
| edit | `.filter(pk=1).update(is_published=True)` | `UPDATE blogs_article SET is_published = true WHERE id = 1;` |
| remove | `.filter(pk=1).delete()` | `DELETE FROM blogs_article WHERE id = 1;` |
| sum | `aggregate(Sum('calories'))` | `SELECT SUM(calories) FROM blogs_food;` |
| group by | `values('role').annotate(n=Count('id'))` | `SELECT role, COUNT(id) FROM accounts_profile GROUP BY role;` |
| join | `select_related('author')` | `... FROM blogs_article INNER JOIN blogs_author ON ...` |

Always include `WHERE` on `UPDATE` and `DELETE` unless you really mean every row.

Run raw SQL from Django when the ORM is awkward (illustrative):

```python
from django.db import connection
with connection.cursor() as cursor:
    cursor.execute("SELECT id, title FROM blogs_article WHERE is_published = %s", [True])
    rows = cursor.fetchall()
```

Always pass values as parameters (`%s` plus a list), never build SQL with f-strings; otherwise you create an **SQL injection** hole ([guide 12](12-deployment-and-security.md)).

---

## 5. The Django admin

**Idea.** The admin is an auto-generated back-office for your models. You register a model and get list, search, add, edit and delete pages.

`blogs/admin.py` is the minimal form:

```python
from django.contrib import admin
from .models import Article, Author, Comment, Like, Rating, Subscriber

# Register your models here.
admin.site.register(Article)
admin.site.register(Author)
admin.site.register(Subscriber)

admin.site.register(Comment)
admin.site.register(Like)
admin.site.register(Rating)
```

`accounts/admin.py` customises it. First, show the profile on the user's own page using an **inline**:

```python
class ProfileInline(admin.StackedInline):
    model = Profile
    can_delete = False
    exclude = ("totp_secret",)   # never display the secret
    readonly_fields = ("last_seen",)


class UserWithProfileAdmin(UserAdmin):
    inlines = [ProfileInline]


admin.site.unregister(User)
admin.site.register(User, UserWithProfileAdmin)
```

Second, a read-only audit log with the `@admin.register` decorator and `ModelAdmin` options:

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

| `ModelAdmin` option | Effect |
|---------------------|--------|
| `list_display` | columns on the list page |
| `list_filter` | sidebar filters |
| `search_fields` | enables the search box |
| `readonly_fields` | shown but not editable |
| `exclude` / `fields` | hide or order form fields |
| `has_add_permission` etc. | switch actions off |

In this project the Django admin is restricted to **superusers**; day-to-day management happens in the custom dashboard at `/manage/` ([guide 11](11-admin-dashboard.md)).

Create an admin login with `python manage.py createsuperuser`, then visit `/admin/`.

---

## 6. Custom management commands

**Idea.** Any module in `<app>/management/commands/` becomes a `manage.py` subcommand. Use them for seeding data, cleanup jobs and imports.

Structure (both `__init__.py` files must exist):

```text
blogs/management/commands/__init__.py
blogs/management/commands/seed_blogs.py   ->  python manage.py seed_blogs
```

`blogs/management/commands/seed_blogs.py` (condensed - see the file for the topic lists):

```python
class Command(BaseCommand):
    help = "Seeds 50 distinct blog articles into the database."

    def handle(self, *args, **options):
        authors = []
        for data in AUTHORS_DATA:
            author, _ = Author.objects.get_or_create(
                email=data["email"],
                defaults={
                    "first_name": data["first_name"],
                    "last_name": data["last_name"],
                },
            )
            authors.append(author)

        today = timezone.localdate()
        created_count = 0

        for index in range(1, 51):
            ...
            article, created = Article.objects.get_or_create(
                title=title,
                defaults={
                    "body": body,
                    "author": author,
                    "is_published": index % 7 != 0,
                },
            )

            if created:
                target_date = today - timedelta(days=50 - index)
                Article.objects.filter(pk=article.pk).update(published_on=target_date)
                created_count += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Seed complete: {created_count} new articles created (50 targeted)."
            )
        )
```

Things to notice:

- The class must be named `Command` and implement `handle()`.
- `get_or_create` makes it **idempotent**: running it twice does not duplicate rows.
- `auto_now_add=True` ignores values passed on creation, so the command uses `.update()` afterwards to backdate `published_on`.
- `index % 7 != 0` makes every 7th article a draft, so you can test published vs draft behaviour.
- `self.stdout.write(self.style.SUCCESS(...))` prints green output; prefer it to `print`.

Adding command-line options (illustrative):

```python
def add_arguments(self, parser):
    parser.add_argument("--count", type=int, default=50)

def handle(self, *args, **options):
    n = options["count"]
```

---

## 7. PostgreSQL basics

PostgreSQL is the production-grade database this project targets. Install it from https://www.postgresql.org/download/ (Windows installer; `brew install postgresql` on macOS; `sudo apt install postgresql` on Debian/Ubuntu).

Create a database and user (run in `psql`; on Windows use "SQL Shell (psql)" or `psql -U postgres`; on Linux `sudo -u postgres psql`):

```sql
CREATE DATABASE blog_db;
CREATE USER blog_user WITH PASSWORD 'choose-a-password';
GRANT ALL PRIVILEGES ON DATABASE blog_db TO blog_user;
```

On PostgreSQL 15+ you must also let the user create tables in the public schema:

```sql
\c blog_db
GRANT ALL ON SCHEMA public TO blog_user;
```

Put the names in `.env` as `DB_NAME`, `DB_USER`, `DB_PASSWORD` (see [guide 01](01-project-setup-and-settings.md)).

Useful `psql` meta-commands:

| Command | Does |
|---------|------|
| `\l` | list databases |
| `\c blog_db` | connect to a database |
| `\dt` | list tables (you will see `blogs_article`, `accounts_profile`, `django_migrations`...) |
| `\d blogs_article` | describe a table, including constraints and indexes |
| `\q` | quit |

Or let Django open it for you: `python manage.py dbshell`.

---

## Try it yourself

1. Apply migrations and list them:
   ```bash
   python manage.py migrate
   python manage.py showmigrations blogs
   ```
2. Seed and count (the second line works in the shell):
   ```bash
   python manage.py seed_blogs
   python manage.py shell
   ```
   ```python
   from blogs.models import Article
   Article.objects.count()
   Article.objects.filter(is_published=False).count()
   ```
3. See the SQL a migration runs: `python manage.py sqlmigrate blogs 0004`.
4. Break a constraint on purpose, in the shell:
   ```python
   from django.contrib.auth import get_user_model
   from blogs.models import Article, Rating
   u = get_user_model().objects.first(); a = Article.objects.first()
   Rating.objects.create(user=u, article=a, stars=9)
   ```
   Note the model validators do **not** run on `create()`, but the `CheckConstraint` stops it with `IntegrityError`.
5. Open `/admin/`, create an article, then find its row with `\dt` and `SELECT * FROM blogs_article;` in `psql`.

## Common mistakes

| Symptom | Cause | Fix |
|---------|-------|-----|
| `no such table` / `relation "blogs_article" does not exist` | Migrations not applied to **this** database | `python manage.py migrate` |
| Model change has no effect | Forgot `makemigrations` | Run `makemigrations` then `migrate` |
| `You are trying to add a non-nullable field` | New required column and existing rows | Give a `default=`, or `null=True` |
| `DoesNotExist` from `.get()` | No matching row | Use `.filter().first()` or `get_object_or_404` |
| `MultipleObjectsReturned` | `.get()` matched several rows | Make the lookup unique, or use `.filter()` |
| `IntegrityError: duplicate key` | Violated a unique constraint | Use `get_or_create`/`update_or_create`, or catch it |
| Page makes hundreds of queries | N+1 problem | `select_related` / `prefetch_related` |
| Counts are too big after annotating several relations | Join multiplication | `Count(..., distinct=True)` |
| `Conflicting migrations detected` | Two branches made the same-numbered migration | `makemigrations --merge` |
| Blogs gone after switching database | New database is empty | `migrate`, then seed or `loaddata` |
| Data migration crashes on a model import | Imported real model instead of historical | Use `apps.get_model()` |
| `Unknown command: 'seed_blogs'` | Missing `management/commands/__init__.py` or app not installed | Add the files/app |

## Exercises

1. **Easy.** In the shell, list the titles of all draft articles ordered by title.
2. **Easy.** Register `Food` in `blogs/admin.py` with `list_display = ("name", "calories", "consumed_on")`.
3. **Medium.** Write a query that returns each author with the number of published articles they wrote (`annotate` + `Count` with `filter=Q(...)`), ordered by that number descending.
4. **Medium.** Add `--count` to `seed_blogs` (see the illustrative snippet) so it creates a configurable number of articles, then run it twice and confirm no duplicates.
5. **Hard.** Add a `views_count = PositiveIntegerField(default=0)` to `Article`. Make the migration, write a data migration that sets it to 0 for existing rows (it already is - discuss why a default makes this unnecessary), and increment it safely in the detail view with `F("views_count") + 1`.

## Recap

- A model class is a table; fields are columns; relations are foreign keys with an `on_delete` rule.
- Constraints (`UniqueConstraint`, `CheckConstraint`) protect data at the database level.
- `makemigrations` writes history, `migrate` applies it, `showmigrations` reports it; data migrations use `RunPython` and historical models.
- A new database is empty: migrate it, then seed or load data.
- QuerySets are lazy; learn `filter`, `exclude`, `get`, `Q`, `F`, `aggregate`, `annotate`, `select_related`.
- Read SQL fluently: `SELECT/INSERT/UPDATE/DELETE`, `JOIN`, `GROUP BY`; always use parameters.
- The admin is free CRUD; customise it with `ModelAdmin`.
- Management commands are the right tool for scripts such as seeding.

Previous: [01 - Project setup and settings](01-project-setup-and-settings.md) | Next: [03 - URLs, views and templates](03-urls-views-and-templates.md).
