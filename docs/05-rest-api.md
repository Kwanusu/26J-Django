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
- Auto-generated docs with `drf-spectacular` and Swagger UI at `/api/docs/`.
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
        fields = ['title', 'body', 'author', 'is_published', 'published_on',
                  'image_url', 'comment_count', 'like_count', 'rating_count', 'average_rating']
```

Points to notice:

- `ModelSerializer` generates fields and validation from the model (like `ModelForm`).
  `fields = '__all__'` on `AuthorSerializer` is fine for a small model that is
  not sensitive; on anything with private columns, list the fields.
- `author` is a `ForeignKey`, so it appears as the author's **id** (a number),
  not a nested object. Clients send `"author": 1`.
- `published_on` is `auto_now_add=True` on the model, which makes it read-only
  automatically; the client cannot set it.
- The five extra fields (`like_count`, `rating_count`, `average_rating`,
  `image_url`, `comment_count`) are declared with `read_only=True`. They are not
  columns. They come from the queryset annotation (section 4) and the model's
  `image_url` property, and the API never accepts them as input.
- The id is not in `fields`, so responses do **not** include `"id"`. Clients
  find an item's id from the URL they asked for. (Adding `'id'` to the list is a
  one-word improvement; see the surprises list at the end.)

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

    def perform_create(self, serializer):
        author_profile = Author.objects.filter(user=self.request.user).first()
        if author_profile:
            serializer.save(author=author_profile)
        else:
            serializer.save()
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

### `perform_create`

DRF calls `perform_create(serializer)` after validation succeeds, so it is
the place to inject server-side values. Here: if the logged-in user has an
`Author` profile, it is stamped on the article via `serializer.save(author=...)`,
overriding whatever the client sent. This is the API version of the
`commit=False` idea from [04-forms.md](04-forms.md).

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
| `BLACKLIST_AFTER_ROTATION` | the old refresh token is then invalidated (needs the blacklist app, see warning below) |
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
                {"message": "Successfully logged out."},
                status=status.HTTP_205_RESET_CONTENT
            )

        except TokenError:
            return Response(
                {"error": "Invalid or expired refresh token."},
                status=status.HTTP_400_BAD_REQUEST
            )
```

- `APIView` is the lower-level DRF class: you write `post()` yourself.
- A plain `Serializer` (not `ModelSerializer`) validates input that is not a model.
- `serializer.is_valid(raise_exception=True)` turns bad input into an automatic 400.
- It is `AllowAny` because logging out should work even with an expired access token.

> **Important, the blacklist app is not installed.** `token.blacklist()` and
> `BLACKLIST_AFTER_ROTATION` only work when
> `'rest_framework_simplejwt.token_blacklist'` is in `INSTALLED_APPS` (and you
> have run `python manage.py migrate`). In this repo it is **not** listed in
> `config/settings.py`, so the `RefreshToken` class has no `blacklist` method
> and `/api/logout/` fails with a server error, and rotated tokens are not
> actually invalidated. Exercise 5 asks you to fix it.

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

Expected: `201 Created` and the new article as JSON (for a user with the Author or
Editor group, or staff). Then:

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
| Logout, bad token | 400 | `{"error": "Invalid or expired refresh token."}` (custom, from `LogoutView`) |

Rule: validation errors are a **dictionary keyed by field name**, everything else
uses `"detail"`. The custom logout view uses `"error"` and `"message"` instead,
a small inconsistency you can harmonise.

---

## 9. API documentation with drf-spectacular

Documentation that is written by hand goes stale. **drf-spectacular** reads your
serializers, viewsets and permissions and generates an **OpenAPI** schema, a
machine-readable description of every endpoint. **Swagger UI** turns the schema
into a clickable page.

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
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path('api/schema/swagger-ui/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
```

| URL | What it serves |
|---|---|
| `/api/schema/` | the raw OpenAPI schema (YAML download) |
| `/api/docs/` | Swagger UI (use this one) |
| `/api/schema/swagger-ui/` | the same UI at a second address |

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
5. **Use Swagger.** Follow section 9 end to end, including the Authorize button.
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
| `400 {"author": ["This field is required."]}` | Serializer requires `author`; `perform_create` only overrides it after validation | Send `"author": <id>` in the JSON |
| `400 JSON parse error` | Missing `Content-Type: application/json` or bad quotes (very common in PowerShell) | Add the header; use `curl.exe` and a body file on Windows |
| `curl` in PowerShell asks about parameters or prints an HTML object | `curl` is an alias of `Invoke-WebRequest` | Type `curl.exe` |
| `405 Method not allowed` | PUT/PATCH/DELETE on the list URL, or POST on a detail URL | Check the verb table in section 4 |
| `404 Invalid page` | Page number beyond the last | Read `next` in the response instead of counting |
| POST works in Swagger but 403 in the browser form | Different auth: the site uses sessions + CSRF, the API uses JWT | Use the right mechanism for each |
| Logout returns 500 | `token_blacklist` app not installed | See the warning in section 6 |
| Changes to `SIMPLE_JWT` have no effect on existing tokens | Lifetime is baked into each token when issued | Log in again for a new token |

---

## Exercises

1. **Expose the id.** Add `'id'` to `ArticleSerializer.fields` and confirm the
   JSON now has it. Why is it safe (and useful) to expose it?
2. **Search.** Add `?search=django` support to `BlogViewSet`
   (`filter_backends = [SearchFilter]`, `search_fields = ['title', 'body']`),
   then confirm the new parameter shows up in `/api/docs/`.
3. **Hide drafts from the public.** Currently the queryset includes unpublished
   articles, so anonymous users can read drafts. Override `get_queryset()` so
   that anonymous and Viewer users only see `is_published=True`, while editors
   and the article's author see everything. Write tests with `APIClient`
   (see [09-testing.md](09-testing.md)).
4. **A custom action.** Implement the `like` action from section 11, with
   a test that calling it twice toggles the like and that an anonymous call
   returns 401.
5. **Make logout real.** Add `'rest_framework_simplejwt.token_blacklist'` to
   `INSTALLED_APPS`, run `python manage.py migrate`, then verify: after
   `/api/logout/`, calling `/api/token/refresh/` with the same refresh token
   returns 401. Also verify rotation: reuse of an old refresh token after a
   refresh must fail.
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
- **JWT**: short access token for requests, long refresh token to renew, rotation to limit reuse, blacklist to revoke (which this repo still needs the blacklist app for).
- **Swagger UI** (`/api/docs/`) is generated from the code, so it never lies about what the code does.
- Endpoints live at `/v1/blogs/` and `/v1/authors/`; the version prefix lets you evolve safely.

## Next

Continue with [06-authentication.md](06-authentication.md): how the website
itself logs people in, registers them and resets passwords, and how that
differs from the token approach you just used.
