# Guide 05: REST API with Django REST Framework

Lessons 6, 7 and 8 of the course. So far the site returns HTML to browsers.
Here the same articles and authors are exposed as **JSON** so that phone apps,
JavaScript front ends and other programs can use them, with permissions, token
login and interactive documentation.

## What you will learn

- What a REST API is: resources, JSON, HTTP verbs and status codes.
- Django REST Framework (DRF): serializers, viewsets, routers, pagination.
- How `ModelSerializer` turns models into JSON and validates incoming JSON.
- Permissions: the project's `ArticlePermission` and `StaffOrReadOnlyPermission`,
  and how they connect to the roles in [rbac.md](rbac.md).
- JWT authentication with `djangorestframework-simplejwt`: access and refresh
  tokens, rotation, blacklisting, the logout endpoint.
- Auto-generated docs: Swagger UI at `/api/docs/` (drf-spectacular) and ReDoc at `/api/redoc/` (drf-yasg).
- How to call the API with `curl` and with Swagger's **Authorize** button.
- The error format of the API, and the `/v1/` versioning prefix.
- How like, rating and comment counts reach the API (`blogs/engagement.py`).

## Prerequisites

- [02-models-migrations-and-admin.md](02-models-migrations-and-admin.md): `Article` and `Author` models.
- [03-urls-views-and-templates.md](03-urls-views-and-templates.md): URL routing and views.
- [04-forms.md](04-forms.md): serializers are the API cousins of forms, so the
  validate-then-save idea should be familiar.
- `curl` installed (it ships with Windows 10+, macOS and Linux).

---

## 1. What is a REST API?

An **API** (application programming interface) is a way for programs to talk
to your site. **REST** is a convention for designing one over HTTP:

- Everything is a **resource** with a URL (`/v1/blogs/`, `/v1/blogs/7/`).
- The **HTTP verb** says what to do with it.
- The body is **JSON**, a text format both Python and JavaScript understand.
- The server is **stateless**: each request carries everything needed (here, a token), with no login session.
- The **status code** says how it went.

JSON example (an article, as this API returns it):

```json
{
  "id": 7,
  "title": "Hello Django",
  "body": "First post...",
  "author": 1,
  "is_published": true,
  "published_on": "2026-12-01",
  "image_url": null,
  "comment_count": 0,
  "like_count": 2,
  "rating_count": 1,
  "average_rating": 4.0
}
```

JSON maps cleanly to Python: object to `dict`, array to `list`, string to
`str`, `true/false/null` to `True/False/None`.

### Verbs and what this project does with them

| Verb | Meaning | Collection `/v1/blogs/` | Item `/v1/blogs/7/` |
|---|---|---|---|
| GET | read | list (paginated) | retrieve one |
| POST | create | create an article | not allowed (405) |
| PUT | replace everything | not allowed | full update |
| PATCH | change some fields | not allowed | partial update |
| DELETE | remove | not allowed | delete |

A **safe** method (GET, HEAD, OPTIONS) never changes data. DRF's
`permissions.SAFE_METHODS` is exactly that tuple, and you will see it in the
permission classes below.

### Status codes you will meet

| Code | Name | When it appears here |
|---|---|---|
| 200 | OK | successful read or update |
| 201 | Created | a POST that created an article |
| 204 | No Content | successful DELETE |
| 205 | Reset Content | successful logout in this project |
| 400 | Bad Request | invalid JSON or failed validation |
| 401 | Unauthorized | missing, expired or invalid token |
| 403 | Forbidden | logged in, but your role may not do this |
| 404 | Not Found | no such id |
| 405 | Method Not Allowed | e.g. POST to an item URL |
| 500 | Server Error | a bug on the server |

Remember the difference: **401 = who are you?** (authentication failed),
**403 = I know you, but no** (authorisation failed).

---

## 2. Installing DRF in the project

File: `config/settings.py`. The relevant `INSTALLED_APPS` entries:

```python
    'rest_framework',
    'rest_framework_simplejwt',
    'drf_spectacular',
```

and the global DRF configuration:

```python
REST_FRAMEWORK = {
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 10,
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework_simplejwt.authentication.JWTAuthentication",],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated"
    ]
}
```

| Key | Effect |
|---|---|
| `DEFAULT_PAGINATION_CLASS`, `PAGE_SIZE` | Lists are split into pages of 10 unless a view overrides it |
| `DEFAULT_SCHEMA_CLASS` | Lets drf-spectacular describe the API (section 9) |
| `DEFAULT_AUTHENTICATION_CLASSES` | Every API view reads `Authorization: Bearer <token>` and sets `request.user` |
| `DEFAULT_PERMISSION_CLASSES` | **Default-deny**: unless a view says otherwise, you must be authenticated |

Default-deny is a good security posture: forgetting to set permissions on a new
view makes it private, not public. In this project the two viewsets deliberately
override the default (they are public for reading), as you will see.

### The request flow in DRF

```
HTTP request
   -> URL router -> ViewSet method (list / create / ...)
        1. authentication  (who is this?)        -> request.user
        2. permissions     (may they?)           -> 401 / 403
        3. serializer      (validate / convert)  -> 400
        4. database work
   -> Response (JSON + status code)
```

---

## 3. Serializers

A **serializer** does for the API what a form does for HTML: it converts
between Python objects and a transport format, and validates input.

- **Serialising** (output): model instance to `dict` to JSON.
- **Deserialising** (input): JSON to `dict` to validated data to model instance.

File: `blogs/serializers.py`.

```python
class AuthorSerializer(serializers.ModelSerializer):
    class Meta:
        model = Author
        fields = '__all__'

class ArticleSerializer(serializers.ModelSerializer):
    like_count = serializers.IntegerField(read_only=True)
    rating_count = serializers.IntegerField(read_only=True)
    average_rating = serializers.FloatField(read_only=True)
    image_url = serializers.CharField(read_only=True)
    comment_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Article
        fields = ['id', 'title', 'body', 'author', 'is_published', 'published_on',
                  'image_url', 'comment_count', 'like_count', 'rating_count', 'average_rating']
        # Authors are always saved as themselves (BlogViewSet.perform_create), so
        # they need not send an author id. Editors and staff still can.
        extra_kwargs = {'author': {'required': False}}
```

Points to notice:

- `ModelSerializer` generates fields and validation from the model (like `ModelForm`).
  `fields = '__all__'` on `AuthorSerializer` is fine for a small model that is
  not sensitive; on anything with private columns, list the fields.
- `author` is a `ForeignKey`, so it appears as the author's **id** (a number),
  not a nested object. Clients with the Editor role (or staff) send
  `"author": 1`. Authors may leave it out: `extra_kwargs = {'author':
  {'required': False}}` makes the field optional on input, because the server
  fills it in (see `perform_create` below).
- `published_on` is `auto_now_add=True` on the model, which makes it read-only
  automatically; the client cannot set it.
- The five extra fields (`like_count`, `rating_count`, `average_rating`,
  `image_url`, `comment_count`) are declared with `read_only=True`. They are not
  columns. They come from the queryset annotation (section 4) and the model's
  `image_url` property, and the API never accepts them as input.
- `'id'` is the first entry in `fields`, so every response includes the
  article's id. *What was wrong:* it used to be missing, so a client that had
  just listed or created articles had no way to build the `/v1/blogs/7/` URL for
  one of them. *How it is fixed:* one word added to `fields`. *Why it matters:*
  a response should carry whatever a client needs for the next request.

Try it in the shell to see the two directions:

```python
from blogs.serializers import AuthorSerializer
AuthorSerializer(Author.objects.first()).data            # output
s = AuthorSerializer(data={"first_name": "A", "last_name": "B", "email": "bad"})
s.is_valid(), s.errors                                  # input validation
```

---

## 4. Viewsets and routers

A **ViewSet** bundles the standard actions for one resource in one class. A
**router** generates the URLs. Together, five lines replace fifty.

File: `blogs/views.py`.

```python
class BlogViewSet(viewsets.ModelViewSet):
    """
    A viewset that automatically provides `list`, `create`, `retrieve`,
    `update` and `destroy` actions for Blogs.
    """
    queryset = with_engagement(Article.objects.select_related('author').all())
    serializer_class = ArticleSerializer
    permission_classes = [ArticlePermission]
    pagination_class = StandardPagination

    def get_queryset(self):
        """Drafts are private: the public sees published articles only.

        Staff and Editors see everything; an Author also sees their own drafts.
        """
        queryset = super().get_queryset()
        user = self.request.user
        if user.is_authenticated and (user.is_staff or user_in_group(user, "Editor")):
            return queryset
        visible = Q(is_published=True)
        if user.is_authenticated:
            visible |= Q(author__user=user)
        return queryset.filter(visible)

    def perform_create(self, serializer):
        author_profile = Author.objects.filter(user=self.request.user).first()
        if author_profile:
            serializer.save(author=author_profile)    # authors always write as themselves
        elif 'author' in serializer.validated_data:
            serializer.save()                         # editors/staff may name the author
        else:
            raise serializers.ValidationError({'author': 'This field is required.'})
```

and, in the same file:

```python
class AuthorViewSet(viewsets.ModelViewSet):
    queryset = Author.objects.all()
    serializer_class = AuthorSerializer
    permission_classes = [StaffOrReadOnlyPermission]
    pagination_class = StandardPagination
```

(The `@extend_schema...` decorators above each class are documentation; see section 9.)

What `ModelViewSet` gives you, and the router URLs it produces. File
`blogs/urls.py`:

```python
router = DefaultRouter()
router.register(r'blogs', BlogViewSet, basename='blogs')
router.register(r'authors', AuthorViewSet, basename='authors')

urlpatterns = [
    path('v1/', include(router.urls)),
    ...
]
```

| Method + URL | ViewSet action | Meaning |
|---|---|---|
| GET `/v1/blogs/` | `list` | page of articles |
| POST `/v1/blogs/` | `create` | new article |
| GET `/v1/blogs/7/` | `retrieve` | one article |
| PUT `/v1/blogs/7/` | `update` | replace |
| PATCH `/v1/blogs/7/` | `partial_update` | change some fields |
| DELETE `/v1/blogs/7/` | `destroy` | delete |
| same six for `/v1/authors/` | | |

`DefaultRouter` also adds an API root at `/v1/` that lists the endpoints.

### Why the queryset is annotated

`with_engagement` lives in `blogs/engagement.py`:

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

The database computes the counts in the same query that fetches the articles
(`annotate`), so listing 10 articles costs one query, not 10 or 40. Each
`Article` object coming out of the queryset therefore has `.like_count`,
`.rating_count`, `.comment_count` and `.average_rating` attributes, and the
`read_only` serializer fields simply read them. The home page uses the same
helper, so the website and the API always agree. See
[10-engagement-comments-and-uploads.md](10-engagement-comments-and-uploads.md).

`average_rating` is `null` in JSON for an article nobody has rated (SQL `AVG` of
nothing).

### `select_related('author')`

`select_related` makes the database JOIN the author in the same query, which
avoids one extra query per article when something touches `article.author`.

### `get_queryset`: drafts stay private

A viewset's `queryset` attribute is a fixed starting point; overriding
`get_queryset()` lets you shape it **per request**. *What was wrong:* the
viewset used to expose `Article.objects.all()`, so anyone, even anonymous, could
list or fetch unpublished drafts through the API while the website hid them.
*How it is fixed:* three audiences, in order:

| Caller | Sees |
|---|---|
| Staff or Editor group | every article |
| Authenticated user with an Author profile (an Author, or anyone who has written an article) | published articles **plus** articles whose `author__user` is them |
| Anonymous | published articles only |

The `Q` object lets the "published **or** mine" rule run as one SQL `OR`
(`visible |= Q(author__user=user)`). Because every action (list, retrieve,
update, delete) goes through `get_queryset`, an Author asking for someone else's
draft by id gets a plain **404**, as if it did not exist, which is better than
403 because it does not even confirm the draft exists. *Why filter in the
queryset rather than in the permission class?* Filtering the rows is the one
place that covers every action, including list, where there is no single object
for `has_object_permission` to judge.

### `perform_create`

DRF calls `perform_create(serializer)` after validation succeeds, so it is
the place to inject server-side values. Three cases:

1. The user has an `Author` profile: it is stamped on the article via
   `serializer.save(author=...)`, overriding whatever the client sent. Authors
   can only write as themselves.
2. No Author profile (an Editor or staff member) but the request named an
   `author`: `serializer.save()` uses it.
3. Neither: the view raises `serializers.ValidationError({'author': ...})`,
   which DRF turns into `400 {"author": ["This field is required."]}`.

Case 3 is why `author` is optional in the serializer yet still enforced here:
the rule depends on *who is asking*, which a plain field option cannot express.
This is the API version of the `commit=False` idea from [04-forms.md](04-forms.md).

### Pagination

File: `blogs/views.py`.

```python
class StandardPagination(PageNumberPagination):
    """Allow clients to pass ?page_size= up to `max_page_size`"""
    page_size = 10
    page_size_query_param = "page_size"
    max_page_size = 50
```

Both viewsets set `pagination_class = StandardPagination`, so lists look like:

```json
{
  "count": 23,
  "next": "http://127.0.0.1:8000/v1/blogs/?page=2",
  "previous": null,
  "results": [ { "title": "...", "...": "..." } ]
}
```

Usage: `/v1/blogs/?page=2`, `/v1/blogs/?page=1&page_size=25`. Asking for more
than 50 is silently capped at 50. A page number past the end returns
`404 {"detail": "Invalid page."}`.

Why paginate? Returning 10,000 rows in one response is slow for everybody, and
unbounded responses are an easy way to knock a server over.

---

## 5. Permissions

Authentication answers *who*; permissions answer *may they*. A DRF permission
class has two hooks:

| Hook | Called | Question |
|---|---|---|
| `has_permission(request, view)` | on every request | may this user use this endpoint at all? |
| `has_object_permission(request, view, obj)` | when a view fetches one object (retrieve, update, destroy) | may this user touch **this** object? |

### `ArticlePermission`

File: `blogs/views.py`.

```python
class ArticlePermission(permissions.BasePermission):
    """
    Role-Based Access Control for Article endpoints:
    - Anonymous / anyone: read-only (GET, HEAD, OPTIONS) on public endpoints.
    - 'Editor' group or staff (is_staff): full read/write/delete access.
    - 'Author' group: can create articles; can edit/delete only their own articles.
    - 'Viewer' group (or other authenticated users): read-only access.
    """
    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True

        user = request.user
        if not user or not user.is_authenticated:
            return False

        if user.is_staff or user_in_group(user, "Editor"):
            return True

        if user_in_group(user, "Author"):
            return view.action in { "create", "update", "partial_update", "destroy"}
        return False

    def has_object_permission(self, request, view, obj):
        # Read-only requests on a specific object are allowed.
        if request.method in permissions.SAFE_METHODS:
            return True

        user = request.user
        if not user or not user.is_authenticated:
            return False

        # Staff/Admins and Editors can modify or delete any article.
        if user.is_staff or user_in_group(user, "Editor"):
            return True

        # Authors can modify/delete only articles they own.
        if user_in_group(user, "Author"):
            author_user = getattr(obj.author, "user", None)
            return author_user == user

        return False
```

It uses a small helper (same file):

```python
def user_in_group(user, group_name):
    """"Helper function to check whether an authenticated user belongs to a django group"""
    return bool(
        user
        and user.is_authenticated
        and user.groups.filter(name=group_name).exists()
    )
```

Decision table for write requests (reads are always allowed):

| Caller | Create | Edit / delete own | Edit / delete others' |
|---|---|---|---|
| Anonymous | 401 | 401 | 401 |
| Viewer group / no group | 403 | 403 | 403 |
| Author group | yes | yes | 403 |
| Editor group or `is_staff` | yes | yes | yes |

Why two layers? `has_permission` runs before any object is loaded, so it can
reject a Viewer cheaply. `has_object_permission` runs only after the object is
fetched and is where ownership is checked. (DRF runs object checks only for
detail routes, not for `list` or `create`.)

Why `author_user == user` reaches the right answer: `Article.author` points at
an `Author` row, and `Author.user` (a nullable one-to-one, see `blogs/models.py`)
links that row to a login. An article whose author has no linked user can only
be edited by editors and staff.

### `StaffOrReadOnlyPermission`

For authors-as-resources the rule is simpler:

```python
class StaffOrReadOnlyPermission(permissions.BasePermission):
    """Allow read-only access to anyone, but restrict writes to staff or Editors."""

    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and (user.is_staff or user_in_group(user, "Editor"))
        )
```

### How this connects to roles (RBAC)

The website uses the `Profile.role` field (`admin`, `editor`, `author`,
`viewer`); the API checks **Django groups**. The two are kept in sync:
`accounts/models.py` defines which groups each role belongs to, and the code
that changes a role mirrors it onto the groups.

```python
ROLE_GROUPS = {
    Role.ADMIN: ("Editor",),
    Role.EDITOR: ("Editor",),
    Role.AUTHOR: ("Author",),
    Role.VIEWER: ("Viewer",),
}
MANAGED_GROUPS = ("Editor", "Author", "Viewer")
```

So an `admin` is in the `Editor` group for API purposes, and changing someone's
role on the site changes what they can do in the API. The full story is in
[rbac.md](rbac.md); the signal that keeps them aligned is explained in
[08-middleware-and-signals.md](08-middleware-and-signals.md).

> Note: the permission classes do not consult `Profile.role` directly. If you
> create a user in the shell and put them in a group by hand, the API honours
> the group, but the website will not know about it. Prefer changing roles
> through the site or the Profile.

---

## 6. JWT authentication

A browser keeps you logged in with a **session cookie**. API clients (mobile
apps, scripts) normally use **tokens** instead. A **JWT** (JSON Web Token) is a
signed string containing claims such as the user id and an expiry time. The
server verifies the signature, so it does not need to look anything up in
the database.

This project uses two tokens (package `djangorestframework-simplejwt`):

| Token | Lifetime here | Purpose |
|---|---|---|
| **access** | 15 minutes | sent with every API request |
| **refresh** | 7 days | used only to obtain a new access token |

Short-lived access tokens limit the damage if one leaks; the long-lived refresh
token is used rarely and kept safer.

```
 POST /api/token/  {username, password}
        |
        v
 { "access": "eyJ...", "refresh": "eyJ..." }
        |                         |
        | every request           | when access expires (401)
        v                         v
 Authorization: Bearer <access>   POST /api/token/refresh/ {refresh}
                                        -> { "access": "...", "refresh": "..." }  (rotation)
```

### Settings

File: `config/settings.py`.

```python
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=15),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKEN": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "USER_ID_FIELD": "id",
    "USER_ID_CLAIM": "user_id",
    "ALGORITHM": "HS256",
    "SIGNING_KEY": SECRET_KEY,
    "AUTH_HEADER_TYPES": ("Bearer",),
    "VERIFYING_KEY": "",
    "LEEWAY": 0,
    "UPDATE_LAST_LOGIN": False,
}
```

| Setting | Meaning |
|---|---|
| `ROTATE_REFRESH_TOKEN` | each refresh call returns a **new** refresh token too |
| `BLACKLIST_AFTER_ROTATION` | the old refresh token is then invalidated (needs the blacklist app, see the note below) |
| `ALGORITHM` `HS256` / `SIGNING_KEY` | tokens are signed with the project's `SECRET_KEY`. Anyone with that key can forge tokens, so it must never be committed |
| `AUTH_HEADER_TYPES` | header looks like `Authorization: Bearer <token>` |
| `LEEWAY` | clock-skew tolerance in seconds |
| `UPDATE_LAST_LOGIN` | do not write `last_login` when a token is issued |

### The endpoints

File: `config/urls.py`.

```python
    path('api/token/', TokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('api/token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    path('api/token/verify/', TokenVerifyView.as_view(), name='token_verify'),
```

| Endpoint | Body | Returns |
|---|---|---|
| `POST /api/token/` | `username`, `password` | `access` and `refresh` |
| `POST /api/token/refresh/` | `refresh` | new `access` (and new `refresh` because of rotation) |
| `POST /api/token/verify/` | `token` | `{}` with 200 if valid, 401 if not |

Because the project registers `EmailOrUsernameBackend` in `AUTHENTICATION_BACKENDS`
(`accounts/backends.py`), the `username` field of the token endpoint can also be
an email address; simplejwt calls Django's `authenticate()`, which tries each
backend in turn.

### Logout

JWTs are stateless, so "logging out" means **invalidating the refresh token** so
it can never be exchanged again (the 15-minute access token simply expires).
The project provides `POST /api/logout/`:

```python
class LogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField()


class LogoutView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = LogoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        refresh_token = serializer.validated_data["refresh"]

        try:
            token = RefreshToken(refresh_token)
            token.blacklist()

            return Response(
                {"detail": "Successfully logged out."},
                status=status.HTTP_205_RESET_CONTENT
            )

        except TokenError:
            return Response(
                {"detail": "Invalid or expired refresh token."},
                status=status.HTTP_400_BAD_REQUEST
            )
```

- `APIView` is the lower-level DRF class: you write `post()` yourself.
- A plain `Serializer` (not `ModelSerializer`) validates input that is not a model.
- `serializer.is_valid(raise_exception=True)` turns bad input into an automatic 400.
- It is `AllowAny` because logging out should work even with an expired access token.

> **Important, the blacklist app must be installed.** `token.blacklist()` and
> `BLACKLIST_AFTER_ROTATION` only work when
> `'rest_framework_simplejwt.token_blacklist'` is in `INSTALLED_APPS` **and** you
> have run `python manage.py migrate`. *What was wrong:* the app used to be
> missing from `config/settings.py`, so `RefreshToken` had no `blacklist` method,
> `/api/logout/` crashed with a server error, and rotated refresh tokens were
> never actually invalidated. *How it is fixed:* `config/settings.py` now lists
> `'rest_framework_simplejwt.token_blacklist',` in `INSTALLED_APPS`. *Why it
> works:* the app adds two tables, **outstanding tokens** (every refresh token the
> server issued) and **blacklisted tokens** (the revoked ones). When you build a
> `RefreshToken(...)` from a string, SimpleJWT checks it against the blacklist and
> raises `TokenError` if it is listed, which `LogoutView` turns into a clean 400.
> If you ever see `no such table: token_blacklist_outstandingtoken`, you forgot to
> run `migrate` after adding the app.

---

## 7. Calling the API

Start the server first:

| Windows (PowerShell) | macOS / Linux |
|---|---|
| `.venv\Scripts\activate` then `python manage.py runserver` | `source .venv/bin/activate` then `python manage.py runserver` |

The examples use `curl`. Notes for Windows: in **PowerShell** `curl` is an alias
for `Invoke-WebRequest`, so type `curl.exe`; and quoting JSON is easier in
**Command Prompt/Git Bash**, or put the JSON in a file and use `-d @body.json`.
On macOS/Linux use single quotes as shown.

### Public reads (no token)

```bash
curl http://127.0.0.1:8000/v1/blogs/
curl "http://127.0.0.1:8000/v1/blogs/?page=1&page_size=5"
curl http://127.0.0.1:8000/v1/blogs/1/
curl http://127.0.0.1:8000/v1/authors/
```

### Get tokens

```bash
curl -X POST http://127.0.0.1:8000/api/token/ \
  -H "Content-Type: application/json" \
  -d '{"username": "ann", "password": "her-password"}'
```

Response: `{"refresh": "eyJ...", "access": "eyJ..."}`. Copy the two values.

Windows PowerShell version of the same call (illustrative; uses a body file so
quoting is painless):

```powershell
'{"username": "ann", "password": "her-password"}' | Set-Content body.json
curl.exe -X POST http://127.0.0.1:8000/api/token/ -H "Content-Type: application/json" -d "@body.json"
```

### Use the access token

```bash
ACCESS="paste-access-token-here"       # PowerShell: $ACCESS = "paste..."

curl -X POST http://127.0.0.1:8000/v1/blogs/ \
  -H "Authorization: Bearer $ACCESS" \
  -H "Content-Type: application/json" \
  -d '{"title": "From the API", "body": "Hello", "author": 1, "is_published": true}'
```

Expected: `201 Created` and the new article as JSON, now including its `"id"`
(for a user with the Author or Editor group, or staff). An Author may leave
`"author"` out: the server stamps their own profile. An Editor or staff member
who has no Author profile **must** send it, otherwise they get
`400 {"author": ["This field is required."]}`. Then:

```bash
curl -X PATCH http://127.0.0.1:8000/v1/blogs/7/ \
  -H "Authorization: Bearer $ACCESS" -H "Content-Type: application/json" \
  -d '{"is_published": false}'

curl -X DELETE http://127.0.0.1:8000/v1/blogs/7/ -H "Authorization: Bearer $ACCESS"
```

(In PowerShell use `$ACCESS` the same way inside double quotes:
`-H "Authorization: Bearer $ACCESS"`.)

### Refresh, verify, logout

```bash
curl -X POST http://127.0.0.1:8000/api/token/refresh/ \
  -H "Content-Type: application/json" -d '{"refresh": "PASTE_REFRESH"}'

curl -X POST http://127.0.0.1:8000/api/token/verify/ \
  -H "Content-Type: application/json" -d '{"token": "PASTE_ACCESS"}'

curl -X POST http://127.0.0.1:8000/api/logout/ \
  -H "Content-Type: application/json" -d '{"refresh": "PASTE_REFRESH"}'
```

Because rotation is on, **always store the new refresh token** that
`/api/token/refresh/` returns.

A successful logout answers `205` with `{"detail": "Successfully logged out."}`.
Logging out is only real if the token is now useless, so prove it by sending the
**same** refresh token a second time:

```bash
curl -i -X POST http://127.0.0.1:8000/api/logout/ \
  -H "Content-Type: application/json" -d '{"refresh": "PASTE_REFRESH"}'
# first call:  HTTP 205  {"detail": "Successfully logged out."}

curl -i -X POST http://127.0.0.1:8000/api/logout/ \
  -H "Content-Type: application/json" -d '{"refresh": "PASTE_REFRESH"}'
# second call: HTTP 400  {"detail": "Invalid or expired refresh token."}
```

The same applies to `/api/token/refresh/`: a blacklisted refresh token is
rejected there too, so a stolen copy cannot mint new access tokens.

### Calling it from Python

```python
# illustrative
import requests
base = "http://127.0.0.1:8000"
tokens = requests.post(f"{base}/api/token/", json={"username": "ann", "password": "..."}).json()
headers = {"Authorization": f"Bearer {tokens['access']}"}
print(requests.get(f"{base}/v1/blogs/", headers=headers).json()["results"])
```

---

## 8. API error format

DRF produces consistent JSON errors, so clients can handle them in one place.

| Situation | Status | Body |
|---|---|---|
| No / bad token on a protected endpoint | 401 | `{"detail": "Authentication credentials were not provided."}` or `{"detail": "Given token not valid for any token type", "code": "token_not_valid", "messages": [...]}` |
| Wrong role | 403 | `{"detail": "You do not have permission to perform this action."}` |
| Unknown id | 404 | `{"detail": "No Article matches the given query."}` (wording varies by DRF version) |
| Validation error | 400 | `{"title": ["This field is required."], "author": ["Invalid pk \"99\" - object does not exist."]}` |
| Wrong verb | 405 | `{"detail": "Method \"POST\" not allowed."}` |
| Logout, bad or already-used token | 400 | `{"detail": "Invalid or expired refresh token."}` (custom, from `LogoutView`) |
| Create without an author (Editor/staff, no `author` sent) | 400 | `{"author": ["This field is required."]}` |

Rule: validation errors are a **dictionary keyed by field name**, everything else
uses `"detail"`. The custom logout view used to answer with `"error"` and
`"message"` keys, an inconsistency with the rest of the API. It now uses
`"detail"` for both success and failure, so a client needs one code path for
messages.

---

## 9. API documentation with drf-spectacular

Documentation that is written by hand goes stale. **drf-spectacular** reads your
serializers, viewsets and permissions and generates an **OpenAPI** schema, a
machine-readable description of every endpoint. **Swagger UI** turns the schema
into an interactive page where you can send requests, and **ReDoc** into a clean
three-column reference to read and share. In this project Swagger UI and the raw
schema come from drf-spectacular, and ReDoc comes from **drf-yasg** (see the
note after the URL table for why).

Settings (`config/settings.py`):

```python
SPECTACULAR_SETTINGS = {
    "TITLE": "Blog API",
    "DESCRIPTION": "REST API for Articles and Authors with Role-Based Access Control",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    "TAGS": [
        {"name": "Blogs", "description": "Create, read, update and delete articles."},
        {"name": "Authors", "description": "Manage article authors."},
    ],
    "SWAGGER_UI_SETTINGS": {
        "persistAuthorization": True,
        "displayOperationId": False,
    },
}
```

- `SERVE_INCLUDE_SCHEMA: False` hides the schema endpoint itself from the docs.
- `COMPONENT_SPLIT_REQUEST: True` documents request and response shapes
  separately (so read-only fields do not appear in request bodies).
- `persistAuthorization: True` keeps your token when you refresh the page.

URLs (`blogs/urls.py`):

```python
    # API documentation
    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),                          # raw OpenAPI (drf-spectacular)
    path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),   # Swagger UI (drf-spectacular)
    path('api/redoc/', redoc_schema_view.with_ui('redoc', cache_timeout=0), name='redoc'),     # ReDoc (drf-yasg)
```

with the drf-yasg view defined above `urlpatterns`:

```python
redoc_schema_view = get_schema_view(
    openapi.Info(
        title='Blog API',
        default_version='v1',
        description='REST API for Articles and Authors with Role-Based Access Control',
    ),
    public=True,
    permission_classes=(permissions.AllowAny,),
)
```

`drf_yasg` is also listed in `INSTALLED_APPS` (it ships the ReDoc JavaScript and
templates as static files). Each route has its own unique name; URL names must be
unique, because `{% url %}` and `reverse()` look a name up project-wide; see
[guide 03](03-urls-views-and-templates.md), section 2.4.

| URL | Name | What it serves | Best for |
|---|---|---|---|
| `/api/schema/` | `schema` | the raw OpenAPI schema (YAML; add `?format=json` for JSON) | tools: code generators, Postman import |
| `/api/docs/` | `swagger-ui` | Swagger UI (drf-spectacular) | developers testing the API (has **Authorize** and **Try it out**) |
| `/api/redoc/` | `redoc` | ReDoc (drf-yasg); its own schema is at `/api/redoc/?format=openapi` | reading and sharing: searchable, three-column, prints well |

The footer of every page links to both viewers.

#### Endpoints beyond articles

The docs also cover the integrations from [integrations.md](integrations.md), under their own tags:

| Tag | Endpoints |
|---|---|
| Blogs, Authors | `/v1/blogs/`, `/v1/authors/` |
| Auth | `/api/token/...`, `/api/logout/`, `/api/auth/google/` (Google ID token to JWT) |
| Payments | `/api/payments/stk-push/`, `/api/payments/{id}/`, `/api/payments/callback/` (M-Pesa) |
| Maps | `/api/location/` |

Rule of thumb for adding any endpoint: write it as a DRF view with a serializer, then
describe it for **both** generators (`@extend_schema` and `@swagger_auto_schema`), and
add it to the "appears in both schemas" test (`payments/tests.py`,
`PaymentAndGoogleDocsTests`). Plain Django views (`JsonResponse`) are invisible to both
generators, which is how these endpoints were missing at first.

> **Why two libraries, and the trade-off.** drf-spectacular's ReDoc page loads the
> ReDoc JavaScript from a CDN as `redoc@latest`. That tag jumped to a new major
> version (ReDoc 3) and the page rendered blank, whereas drf-yasg bundles its own
> pinned copy and works. So ReDoc is served by drf-yasg. The cost: drf-yasg builds
> *its own* schema from the DRF views, so the `@extend_schema` text from
> drf-spectacular (summaries, descriptions, tags) shows in Swagger UI but **not** in
> ReDoc, and a new endpoint is documented twice if you want both pages to say
> the same thing. Lesson: an unpinned CDN `@latest` can break a working page
> overnight. If you would rather have a single stack, pin the viewer instead:
> `SPECTACULAR_SETTINGS["REDOC_DIST"] = "https://cdn.jsdelivr.net/npm/redoc@2"`
> and serve ReDoc with `SpectacularRedocView`.

The human-readable text in the docs comes from decorators in `blogs/views.py`:

```python
@extend_schema_view(
    list=extend_schema(
        summary="List blogs",
        description="Paginated list of articles. Public: no authentication required.",
        parameters=PAGINATION_PARAMS,
    ),
    retrieve=extend_schema(summary="Retrieve a blog", description="Get a single article by ID. Public."),
    ...
)
@extend_schema(tags=["Blogs"])
class BlogViewSet(viewsets.ModelViewSet):
```

`extend_schema_view` attaches per-action text; `extend_schema(tags=...)`
groups endpoints under the "Blogs" heading; `PAGINATION_PARAMS` adds `page`
and `page_size` to the query form.

#### Documenting a view that is not a serializer view

`LogoutView` is a plain `APIView`, so drf-spectacular cannot guess what it accepts
and would leave it out of the schema (the log showed *"unable to guess
serializer"*). Tell it explicitly with `extend_schema` on the method
(`blogs/views.py`):

```python
    @extend_schema(
        tags=["Auth"],
        summary="Log out (blacklist a refresh token)",
        description="Send the refresh token to invalidate it. The access token simply expires (15 minutes).",
        request=LogoutSerializer,
        responses={205: None, 400: OpenApiResponse(description="Invalid or expired refresh token.")},
    )
    def post(self, request):
```

Rule: if an endpoint is missing from the docs, look for a schema warning in the
terminal (`python manage.py spectacular --validate --fail-on-warn`) and fix it
with `extend_schema`.

### Using Swagger with the Authorize button

1. Open <http://127.0.0.1:8000/api/docs/>.
2. Expand `POST /api/token/`, click **Try it out**, enter your username and
   password, **Execute**, and copy the `access` value from the response.
3. Click **Authorize** (top right). In the bearer/JWT box paste the access token
   (only the token, without the word `Bearer`; Swagger adds it), then **Authorize**.
4. Now try `POST /v1/blogs/` with a JSON body and **Execute**. The padlock icons
   close and the requests carry your token.
5. After 15 minutes the token expires (401). Refresh it via
   `/api/token/refresh/` and authorize again.

> If the Authorize button is missing, the schema has no security scheme.
> drf-spectacular normally detects `JWTAuthentication` from simplejwt
> automatically when `drf-spectacular` finds the extension; check
> `/api/schema/` for `securitySchemes`. If it is absent, you can still test by
> editing the request headers with `curl` as in section 7.

---

## 10. Versioning

The router is mounted at `v1/` in `blogs/urls.py`:

```python
    path('v1/', include(router.urls)),
```

so endpoints are `/v1/blogs/` and `/v1/authors/` (note: **not** `/api/v1/`; the
token, schema, docs and logout routes are under `/api/`).

Why bother? When you need a breaking change (rename a field, change the shape of
a response) you can add `v2/` beside `v1/` and let existing clients migrate at
their own pace. For a small project this URL-prefix approach is the simplest;
DRF also offers `URLPathVersioning` and header-based schemes when you need more.

---

## 11. Likes, ratings and comments in the API

Engagement is **read-only** through the API. Each article carries:

| JSON field | Meaning |
|---|---|
| `like_count` | number of users who liked it |
| `rating_count` | number of 1 to 5 star ratings |
| `average_rating` | mean of the stars, `null` if unrated |
| `comment_count` | number of comments |

Liking, rating and commenting happen through the website views
(`like_article`, `rate_article`, `add_comment`), which need a logged-in session
and CSRF token. They are not API endpoints. If you want a mobile app to like an
article, you would add a `@action` to `BlogViewSet`, for example:

```python
# illustrative, not in the repo
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated

@action(detail=True, methods=["post"], permission_classes=[IsAuthenticated])
def like(self, request, pk=None):
    article = self.get_object()
    like, created = Like.objects.get_or_create(user=request.user, article=article)
    if not created:
        like.delete()
    return Response({"liked": created})
```

The route would be `POST /v1/blogs/7/like/`.

---

## Try it yourself

1. **Look around.** Run the server and open `/v1/`, then `/v1/blogs/`, then
   `/v1/blogs/1/` in the browser. Notice DRF's browsable API.
2. **Count queries.** In `python manage.py shell`:

   ```python
   from django.db import connection, reset_queries
   from django.conf import settings
   settings.DEBUG = True
   from blogs.views import BlogViewSet
   from blogs.serializers import ArticleSerializer
   reset_queries()
   data = ArticleSerializer(BlogViewSet.queryset, many=True).data
   print(len(connection.queries))     # a single query for all articles
   ```
3. **Get tokens with curl** (section 7). Decode the access token at
   <https://jwt.io> (paste only throwaway tokens from a development database)
   and find `user_id` and `exp`.
4. **Test each role.** Create four users with roles admin, editor, author, viewer
   (see [rbac.md](rbac.md)). For each, try `POST /v1/blogs/`, then `PATCH` an
   article by someone else. Fill in the decision table from section 5 yourself
   and compare.
5. **Use Swagger and ReDoc.** Follow section 9 end to end, including the Authorize button. Then open `/api/redoc/` and find the same `POST /v1/blogs/` endpoint: what does ReDoc show that Swagger hides, and the other way round? (Hint: compare the descriptions; they come from two different generators.)
6. **Provoke each error code** from section 8 on purpose (expired token: wait or
   change `ACCESS_TOKEN_LIFETIME` to seconds temporarily).

---

## Common mistakes

| Symptom | Cause | Fix |
|---|---|---|
| `401 Authentication credentials were not provided` | Forgot the header | `-H "Authorization: Bearer <access>"` |
| `401 token_not_valid` after a while | Access token lived 15 min | Call `/api/token/refresh/` for a new one |
| Header sent but still 401 | Wrote `Token ...` or `JWT ...`, or pasted `Bearer ` twice in Swagger | Use exactly `Bearer <token>`; in Swagger paste only the token |
| `403 You do not have permission` | User is a Viewer or not in the Author/Editor group | Check role and groups (section 5), or use a staff account |
| `400 {"author": ["This field is required."]}` | An Editor/staff user with no Author profile did not name an author (Authors do not need to) | Send `"author": <id>` in the JSON |
| An Author cannot see someone else's draft (404) | Intended: `get_queryset` hides drafts from everyone except staff, Editors and the draft's own author | Publish it, or use an Editor/staff account |
| `400 JSON parse error` | Missing `Content-Type: application/json` or bad quotes (very common in PowerShell) | Add the header; use `curl.exe` and a body file on Windows |
| `curl` in PowerShell asks about parameters or prints an HTML object | `curl` is an alias of `Invoke-WebRequest` | Type `curl.exe` |
| `405 Method not allowed` | PUT/PATCH/DELETE on the list URL, or POST on a detail URL | Check the verb table in section 4 |
| `404 Invalid page` | Page number beyond the last | Read `next` in the response instead of counting |
| POST works in Swagger but 403 in the browser form | Different auth: the site uses sessions + CSRF, the API uses JWT | Use the right mechanism for each |
| Logout returns 500 or `no such table: token_blacklist_...` | `token_blacklist` app not installed, or `migrate` not run after adding it | `'rest_framework_simplejwt.token_blacklist'` is in `INSTALLED_APPS` now; run `python manage.py migrate` (section 6) |
| Second logout with the same token returns 400 | Correct: the token is blacklisted | Nothing to fix; log in again for a new refresh token |
| Changes to `SIMPLE_JWT` have no effect on existing tokens | Lifetime is baked into each token when issued | Log in again for a new token |

---

## Exercises

1. **Read-only id.** `'id'` is now in `ArticleSerializer.fields`. Confirm a
   `POST` that sends `"id": 999` does not choose the new article's id (a
   primary key is read-only automatically), and explain why it is safe and
   useful to expose it.
2. **Search.** Add `?search=django` support to `BlogViewSet`
   (`filter_backends = [SearchFilter]`, `search_fields = ['title', 'body']`),
   then confirm the new parameter shows up in `/api/docs/`.
3. **Prove the drafts are private.** `BlogViewSet.get_queryset()` hides drafts
   from the public. Write tests with `APIClient` (see
   [09-testing.md](09-testing.md)) showing that an anonymous list and
   retrieve of a draft return nothing / 404, that the draft's author and an
   Editor can fetch it, and that a different Author gets 404. As an extension,
   let a Viewer see only published articles even when authenticated (what
   would you change in `get_queryset`?).
4. **A custom action.** Implement the `like` action from section 11, with
   a test that calling it twice toggles the like and that an anonymous call
   returns 401.
5. **Verify logout is real.** The blacklist app is installed, so check it end
   to end: after `/api/logout/`, calling `/api/token/refresh/` with the same
   refresh token returns 401, and a second `/api/logout/` with it returns 400.
   Also verify rotation: reuse of an old refresh token after a refresh must
   fail. Then turn it into an automated test (hint: build the token with
   `RefreshToken.for_user(user)` and `str()` it).
6. **Throttling (stretch).** Add `DEFAULT_THROTTLE_CLASSES` /
   `DEFAULT_THROTTLE_RATES` to `REST_FRAMEWORK` so anonymous clients are limited
   to 60 requests per minute, and the token endpoint is harder to brute-force.
   See [12-deployment-and-security.md](12-deployment-and-security.md).

---

## Recap

- REST = resources at URLs, HTTP verbs for actions, JSON bodies, status codes for outcomes.
- A **serializer** validates and converts; a **viewset** supplies the actions; a **router** supplies the URLs.
- `annotate` computes like/rating/comment counts in the database; serializer fields marked `read_only` just display them.
- **Permissions** are layered: `has_permission` (the endpoint) and `has_object_permission` (the row). The API reads Django groups, mirrored from `Profile.role`.
- **JWT**: short access token for requests, long refresh token to renew, rotation to limit reuse, blacklist to revoke (this needs `rest_framework_simplejwt.token_blacklist` in `INSTALLED_APPS` plus `migrate`, which the project now has).
- `get_queryset()` shapes what each caller can see (drafts are private); `perform_create` stamps the author server-side.
- **Swagger UI** (`/api/docs/`, drf-spectacular) and **ReDoc** (`/api/redoc/`, drf-yasg) are generated from the code, so they never lie about what it does. Two generators means two schemas to keep in step; never leave a CDN dependency on `@latest`.
- Endpoints live at `/v1/blogs/` and `/v1/authors/`; the version prefix lets you evolve safely.

## Next

Continue with [06-authentication.md](06-authentication.md): how the website
itself logs people in, registers them and resets passwords, and how that
differs from the token approach you just used.

## Calling the API from a browser app

A page served from another origin (for example a React app on port 5173) needs CORS headers, provided by
`django-cors-headers` and the `FRONTEND_URL` setting. See [13-react-frontend.md](13-react-frontend.md).
Two related notes: `POST /api/token/` answers `403` for accounts with two-factor enabled (they must sign
in through the website), and `GET /v1/authors/` shows emails only to staff and editors.

The staff-only admin API (`/api/console/...`, admin role required) and `GET /api/me/`
are covered in [13-react-frontend.md](13-react-frontend.md#9-the-admin-dashboard).
The sign-up endpoint `POST /api/auth/register/` (username, email, password; returns JWTs; rate-limited)
is described in [13-react-frontend.md](13-react-frontend.md#8b-sign-in-and-sign-up-pages).

### `GET` / `PATCH /api/profile/`

The signed-in user's own profile (needs a JWT). `GET` returns `username`, `first_name`, `last_name`, `email`, `bio`, `phone`, `role`, `two_factor_enabled`, `avatar_url` and `date_joined`. `PATCH` accepts any of `first_name`, `last_name`, `email`, `bio`, `phone`; the email must be valid and not used by another account (`400` with a per-field message otherwise). `role`, `username` and `two_factor_enabled` are read-only here: roles are changed by an administrator.

