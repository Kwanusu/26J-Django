# Guide 03 - URLs, Views and Templates

This is the heart of everyday Django: a browser asks for a URL, Django finds a **view** (a Python function), the view talks to the database and returns a page built from a **template**. Master this loop and you can build most websites.

## What you will learn

- The request/response cycle, end to end
- URL routing: `path()`, converters, `include()`, URL names, `reverse()` and `{% url %}`
- Writing function views, handling GET vs POST, redirects (Post/Redirect/Get)
- The messages framework (one-time notices)
- `get_object_or_404`, custom 404 and 403 pages
- The template language: variables, filters, tags, inheritance, includes
- Decorators: `login_required`, `require_POST`, and this project's `role_required`
- Where TailwindCSS comes from in this project

## Prerequisites

- [Guide 01 - Project setup and settings](01-project-setup-and-settings.md)
- [Guide 02 - Models, migrations and the admin](02-models-migrations-and-admin.md) (you need to read and write model data)

---

## 1. The request/response cycle

```text
 Browser                 Django
   |  GET /blogs/7/        |
   |---------------------->|  middleware (security, sessions, auth, ...)
   |                       |  URL resolver: which path() matches "blogs/7/"?
   |                       |  --> views.article_detail(request, pk=7)
   |                       |        |-- query the database (models)
   |                       |        '-- render(request, "article_detail.html", context)
   |                       |  middleware (response direction)
   |<----------------------|  HTTP 200 + HTML
```

Everything you write is one of three pieces: **URL pattern** (routing), **view** (logic), **template** (presentation). Models (guide 02) supply the data.

---

## 2. URL routing

**Idea.** `urls.py` is a list of patterns. Django walks the list from the top and calls the view of the first pattern that matches the path.

The root file `config/urls.py` delegates by prefix ([guide 01](01-project-setup-and-settings.md)); the blogs app has its own `blogs/urls.py`:

```python
urlpatterns = [
    path('v1/', include(router.urls)),
    path("", views.home, name="home"),
    path('about/', views.about, name='about'),
    path('contact/', views.contact, name='contact'),
    path('counter/', views.counter, name='counter'),
    path('subscribe/', views.subscribe, name='subscribe'),
    path('blogs/add/', views.add_blog, name='add_blog'),
    path('blogs/<int:pk>/', views.article_detail, name='article_detail'),
    path('blogs/<int:pk>/comments/', views.add_comment, name='add_comment'),
    path('comments/<int:pk>/delete/', views.delete_comment, name='delete_comment'),
    path('blogs/<int:pk>/like/', views.like_article, name='like_article'),
    path('blogs/<int:pk>/rate/', views.rate_article, name='rate_article'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('blogs/<int:pk>/edit/', views.edit_blog, name='edit_blog'),
    path('blogs/<int:pk>/delete/', views.delete_blog, name='delete_blog'),
    ...
]
```

A `path()` takes three things: a **route string**, a **view**, and (optionally) a **name**.

### 2.1 Path converters

Angle brackets capture part of the URL and pass it to the view as a keyword argument:

| Converter | Matches | Example |
|-----------|---------|---------|
| `<int:pk>` | digits only, passed as `int` | `blogs/<int:pk>/` matches `/blogs/7/` -> `pk=7` |
| `<str:name>` | any non-empty text without `/` | `<str:name>` |
| `<slug:slug>` | letters, digits, `-`, `_` | `<slug:slug>` |
| `<uuid:id>` | a UUID | |
| `<path:rest>` | text including `/` | |

`/blogs/abc/` does not match `<int:pk>`, so Django answers 404 before your view even runs.

### 2.2 Order matters

`blogs/add/` is listed **before** `blogs/<int:pk>/`. Here it would not collide (`add` is not an integer), but with a `<str:...>` converter it would, so put specific routes before general ones.

### 2.3 `include()` and prefixes

`path('manage/', include('console.urls'))` mounts another URLconf under `/manage/`. A pattern `''` inside it becomes `/manage/`. The blogs app is mounted at `''`, so its routes start at the site root.

### 2.4 URL names, `reverse` and `{% url %}`

**Never hard-code paths** in templates or views. Give each route a `name` and generate the URL from it, so you can later change `about/` to `about-us/` in one place.

In a template:

```django
<a href="{% url 'subscribe' %}">Get the newsletter</a>
<a href="{% url 'article_detail' article.pk %}">{{ article.title }}</a>
```

In Python, `reverse` (from `blogs/views.py`):

```python
'next': reverse('article_detail', args=[pk]),
...
return redirect(reverse('article_detail', args=[pk]) + '#comments')
```

`redirect('counter')` also accepts a URL name directly. Pass converter values positionally (`args=[pk]`) or by name (`kwargs={'pk': pk}`).

Inside the navbar, `request.resolver_match.url_name` tells you which route is active, which is how the current link is highlighted:

```django
{% with current=request.resolver_match.url_name %}
...
<li><a href="{% url 'home' %}" class="rounded-md px-3 py-2 {% if current == 'home' %}text-indigo-600{% else %}text-slate-600 hover:text-slate-900{% endif %}">Home</a></li>
```

(That needs the `request` context processor from guide 01.)

**URL names must be unique.** `reverse()` and `{% url %}` look a name up in the whole project, and if two routes share a name Django quietly picks one of them and gives no warning. This project hit exactly that bug. The REST API's logout route and the site's own logout route were both called `'logout'`. The navbar's `{% url 'logout' %}` then resolved to `/api/logout/`, an endpoint that expects a JSON refresh token, so clicking the site's *Log out* button answered `400 Bad Request` instead of logging you out. The fix was to give the API route its own name in `blogs/urls.py`:

```python
# Named api_logout: the site's own logout (accounts/urls.py) already owns the name 'logout'.
path('api/logout/', LogoutView.as_view(), name='api_logout'),
```

The API docs had the same kind of overlap, in a different shape: two Swagger routes (and later a second library's Swagger and ReDoc routes) all served the same thing. They are now one route per viewer, `name='swagger-ui'` at `/api/docs/` and `name='redoc'` at `/api/redoc/`, both reading the one `schema` route. Rule of thumb: when you add a route, search the project for its name first (`grep -rn "name='logout'"`), and prefix names from a different area (`api_`) to keep them apart. (Apps can also declare `app_name = '...'` in their `urls.py` and be reversed as `'app_name:route'`, which avoids clashes entirely.)

---

## 3. Function views

**Idea.** A view is any callable that takes an `HttpRequest` and returns an `HttpResponse`. The simplest is a function.

Illustrative minimal view:

```python
from django.http import HttpResponse

def hello(request):
    return HttpResponse("Hello")
```

Real views usually call `render(request, template_name, context)`, which loads the template, fills it with the `context` dictionary and wraps it in an `HttpResponse`. From `blogs/views.py`:

```python
def about(request):
    return render(request, 'about.html')
```

### 3.1 The `request` object

| Attribute | Contains |
|-----------|----------|
| `request.method` | `"GET"`, `"POST"`, ... |
| `request.GET` | query-string values (`?q=django`) |
| `request.POST` | submitted form values |
| `request.FILES` | uploaded files |
| `request.user` | the logged-in user or `AnonymousUser` |
| `request.path`, `request.get_full_path()` | the URL |
| `request.headers` | HTTP headers |

### 3.2 A view with a database query: `home`

```python
def home(request):
    """Homepage: proves the request -> URL -> View -> response cycle works.
    """
    articles = with_engagement(
        Article.objects.filter(is_published=True).select_related('author').order_by('-published_on', '-id')
    )
    context = {
        'articles': attach_user_state(articles, request.user),
        'star_values': STAR_VALUES,
        'next': request.get_full_path(),
    }
    return render(request, 'home.html', context)
```

The pattern is always **fetch -> build `context` -> render**. In `home.html` the loop is `{% for article in articles %}`.

### 3.3 A view with a URL argument: `article_detail`

```python
def article_detail(request, pk):
    """Full article with the same like/rating icons as the home cards.

    Drafts are only visible to people who may edit them (preview).
    """
    return _render_article(request, pk)


def _render_article(request, pk, comment_form=None, status=200):
    article = get_object_or_404(with_engagement(Article.objects.select_related('author')), pk=pk)
    is_preview = not article.is_published
    if is_preview and not (request.user.is_authenticated and can_edit_article(request.user, article)):
        raise Http404
    ...
    return render(request, 'article_detail.html', {
        'article': article,
        'is_preview': is_preview,
        ...
    }, status=status)
```

The `pk` argument comes from `<int:pk>` in the URL. Points to learn:

- `get_object_or_404(queryset_or_model, **lookups)` returns the object or raises `Http404`, which Django turns into the 404 page. Use it instead of `.get()` + try/except.
- A **draft** article deliberately gets a 404 for people who may not edit it (`raise Http404`), so its existence is not leaked.
- `render(..., status=status)` lets the same renderer return a 400 when a comment is invalid.
- A leading underscore (`_render_article`) is a convention for "helper, not a view".

### 3.4 GET vs POST

| | GET | POST |
|---|-----|------|
| Purpose | **read** a page | **change** something (create, update, delete) |
| Data travels in | the URL (`?q=...`) | the request body |
| Safe to repeat/bookmark? | yes | no |
| Needs CSRF token? | no | yes |

Rule: never change data on a GET request.

**CSRF.** Django rejects POSTs that lack a secret token tied to the user's session, which stops other websites forging requests. Every POST form therefore contains `{% csrf_token %}` (look at `contact.html`, `calories.html`, `subscribe.html`).

### 3.5 The contact view: one function, two modes

`blogs/views.py`:

```python
def contact(request):
    
    submitted_name = None
    
    if request.method == 'POST':
        submitted_name = request.POST.get('name', '').strip()
        email = request.POST.get('email', '').strip()
        message = request.POST.get('message', '').strip()
        
        if not (submitted_name and email and message):
            confirmation = "Please fill in your name, email and message before submitting."
        elif not _is_valid_email(email):
            confirmation = "Please enter a valid email address."
        else:
            # 1) deliver the message to the site owner (Reply goes straight to the visitor)
            context_email = {'name': submitted_name, 'email': email, 'message': message}
            delivered = send_templated_email(
                f'Contact form: {submitted_name}', 'contact_message',
                settings.CONTACT_RECIPIENT, context_email, reply_to=[email])
            # 2) acknowledge to the visitor
            if delivered:
                send_templated_email('We received your message', 'contact_ack', email, context_email)
                confirmation = f"Thank you, {submitted_name}. Your message has been sent and we emailed you a copy."
            else:
                confirmation = "Sorry, we couldn't send your message right now. Please try again later."
    else: 
        confirmation = None           
    context = {
        'Message':"Welcome to our blogs app. Need assistance? Please reach us on +254725439354",
        'fruits': ['avocados', 'peach', 'pears', 'pineapple'],
        'confirmation': confirmation,
        ...
    }
    return render (request, 'contact.html', context)
```

Read it as a flow:

```text
GET  /contact/  -> confirmation=None -> render empty form
POST /contact/  -> read fields (request.POST.get) -> validate by hand
                     missing field?  -> message, re-render form
                     bad email?      -> message, re-render form
                     ok              -> send two emails -> thank-you message, re-render
```

`request.POST.get('name', '')` returns `''` when the field is missing, so `.strip()` is always safe (never use `request.POST['name']` unless you want a `KeyError` for missing data). Hand-written validation like this is what Django **Forms** replace; see [guide 04](04-forms.md). The email-sending helper and the map are covered in [integrations](integrations.md).

### 3.6 The counter view: database + POST + redirect

```python
def counter(request):
    """
    Display today's food items, total calories and create food items
    """
    today = timezone.localdate()
    
    if request.method == "POST":
        action = request.POST.get("action", "add")
        if action == "reset":
            Food.objects.filter(consumed_on=today).delete()
        elif action == "remove":
            Food.objects.filter(pk=request.POST.get("food_id") or 0, consumed_on=today).delete()
        else:
            name = request.POST.get("name", "").strip()
            calories_count = request.POST.get("calories", "").strip()

            try:
                calories = int(calories_count)
            except ValueError:
                calories = 0

            if name and calories > 0:
                Food.objects.create(
                    name=name,
                    calories=calories,
                    consumed_on=today,
                )
        return redirect('counter')
    items = Food.objects.filter(consumed_on=today)
    total_calories = items.aggregate(total=Sum('calories'))["total"] or 0
    
    context = {
        "items": items,
        "total_calories": total_calories,
        "today": today
    } 
            
    return render(request, 'calories.html', context)  
```

**One URL, three actions.** The page has three forms (add, Reset, Remove) and all post to `/counter/`. The view tells them apart with a hidden input named `action`. In `calories.html` the Reset form carries `<input type="hidden" name="action" value="reset">`, and each Remove form carries `<input type="hidden" name="action" value="remove">` plus `<input type="hidden" name="food_id" value="{{ entry.pk }}">`. The add form sends no `action`, so `request.POST.get("action", "add")` falls back to `"add"`.

*What was wrong.* The Reset and Remove buttons used to post to the same URL with no information about what to delete, and the view only knew how to add, so clicking them silently did nothing. *How it is fixed.* The buttons now say what they want (`action`, `food_id`) and the view branches on it. *Why it is safe.* Both deletes filter on `consumed_on=today`, so a forged `food_id` cannot delete another day's entries, and `request.POST.get("food_id") or 0` means a missing id matches nothing instead of crashing. (The old debug `print(qs.query)` and a duplicated queryset were removed at the same time.)

### 3.7 Post/Redirect/Get

After a successful POST the view returns `redirect('counter')` rather than rendering directly. The browser then performs a fresh GET. If the user presses refresh they re-send a harmless GET instead of "Resubmit the form?". This is the **PRG pattern**; use it for every POST that succeeds.

### 3.8 The messages framework

**Idea.** `django.contrib.messages` stores a short notice in the session for the *next* page view ("flash messages").

In a view (`subscribe`):

```python
def subscribe(request):
    if request.method == 'POST':
        email = request.POST.get('email', '').strip().lower()   # .get(): a missing field is not a crash
        if not email or not _is_valid_email(email):
            messages.error(request, 'Please enter a valid email address.')
        else:
            # get_or_create is atomic on the unique column, so two simultaneous
            # sign-ups cannot both pass an "exists?" check and then crash on save.
            _, created = Subscriber.objects.get_or_create(email=email)
            if not created:
                messages.error(request, 'You are already subscribed.')
            else:
                send_templated_email('Welcome aboard', 'welcome', email)
                messages.success(request, 'Thank you for subscribing!')
                return redirect('subscribe')
    return render(request, 'subscribe.html')    
```

Guide 04 walks through why this version replaced a simpler one (`request.POST['email']` and an "exists?" check).

And displayed once in `base.html`, so **every** page supports it:

```django
{% if messages %}
<div class="mx-auto mt-6 w-full max-w-3xl space-y-2 px-4">
    {% for message in messages %}
    <div class="... {% if message.tags == 'error' %}border-red-200 bg-red-50 text-red-800{% else %}border-emerald-200 bg-emerald-50 text-emerald-800{% endif %}" role="alert">
        <span class="mt-0.5 font-semibold">{% if message.tags == 'error' %}!{% else %}&#10003;{% endif %}</span>
        <span>{{ message }}</span>
    </div>
    {% endfor %}
</div>
{% endif %}
```

Levels: `messages.debug/info/success/warning/error`. The message survives the redirect (that is the point), and disappears after it is displayed. It works because `MessageMiddleware` and the `messages` context processor are enabled in settings.

### 3.9 `add_comment`: decorators, auth, validation, redirect

```python
@require_POST
def add_comment(request, pk):
    if not request.user.is_authenticated:
        return redirect_to_login(reverse('article_detail', args=[pk]) + '#comments')
    article = get_object_or_404(Article, pk=pk, is_published=True)
    form = CommentForm(request.POST)
    if not form.is_valid():
        return _render_article(request, pk, comment_form=form, status=400)
    Comment.objects.create(article=article, user=request.user, body=form.cleaned_data['body'])
    messages.success(request, 'Your comment was posted.')
    return redirect(reverse('article_detail', args=[pk]) + '#comments')
```

Step by step:

1. `@require_POST` answers GET with `405 Method Not Allowed`. The URL exists only to receive the form.
2. Anonymous visitors are sent to the login page with `next` pointing back to the comments (`redirect_to_login(next_url)`).
3. The article must exist **and** be published, else 404.
4. `CommentForm` validates the text; an invalid form re-renders the article page with errors and status 400 ([guide 04](04-forms.md)).
5. Save, flash a message, redirect back to the `#comments` anchor (PRG again).

`#comments` is a URL fragment that scrolls the browser to `<section id="comments">`.

Deleting a comment (`delete_comment`) follows the same shape and adds a permission check that raises `PermissionDenied`, producing the 403 page (section 6). The comment feature as a whole is in [guide 10](10-engagement-comments-and-uploads.md).

### 3.10 Decorators on views

A decorator wraps a view with extra behaviour. Stack them top to bottom (outermost first):

| Decorator | From | Effect |
|-----------|------|--------|
| `@require_POST` | `django.views.decorators.http` | 405 unless POST (`add_comment`, `delete_blog`) |
| `@login_required` | `django.contrib.auth.decorators` | anonymous -> redirect to `settings.LOGIN_URL` with `?next=` (`dashboard`) |
| `@role_required(Role.ADMIN, ...)` | `accounts/decorators.py` (ours) | anonymous -> login; wrong role -> 403 |

```python
@login_required
def dashboard(request):
    """Role-aware article list: staff see everything, authors their own, viewers the published ones."""
```

```python
@role_required(Role.ADMIN, Role.EDITOR, Role.AUTHOR)
@require_POST
def delete_blog(request, pk):
    article = get_object_or_404(Article.objects.select_related('author'), pk=pk)
    if not can_edit_article(request.user, article):
        raise PermissionDenied
    article.delete()
    messages.success(request, 'Article deleted.')
    return redirect('dashboard')
```

Our decorator, in `accounts/decorators.py`, shows how any decorator is built (`wraps` keeps the view's name and docstring):

```python
def role_required(*roles):
    """Function-view decorator: anonymous -> login page, wrong role -> 403."""

    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            if not user_has_role(request.user, *roles):
                raise PermissionDenied
            return view(request, *args, **kwargs)

        return wrapper

    return decorator
```

More on roles in [rbac](rbac.md) and [guide 06](06-authentication.md).

---

## 4. The template language

**Idea.** A template is an HTML file with three kinds of markers. It does presentation only; keep real logic in views.

| Syntax | Name | Purpose |
|--------|------|---------|
| `{{ value }}` | variable | print a value (automatically HTML-escaped) |
| `{{ value\|filter:arg }}` | filter | transform a value |
| `{% tag %}` | tag | logic: `if`, `for`, `block`, `url`, `include`... |
| `{# comment #}` | comment | ignored |

### 4.1 Variables

Dots look up in this order: dictionary key, attribute, list index; and **call** it if it is callable. So `{{ article.author.first_name }}`, `{{ comments.0 }}`, `{{ user.profile.avatar_url }}` all work. A missing value renders as an empty string (not an error). From `home.html`:

```django
<span class="font-medium text-slate-700">{{ article.author }}</span>
```

`{{ article.author }}` calls `Author.__str__`, which is why `__str__` matters.

### 4.2 Filters

From the real templates:

```django
{{ article.body|truncatewords:32 }}                    cut to 32 words
{{ article.published_on|date:"M j, Y" }}               format a date
{{ article.author.first_name|slice:":1" }}             first letter
{{ comment.created_at|timesince }} ago                 "3 hours ago"
{{ comment.user.get_full_name|default:comment.user.username }}   fallback value
{{ article.body|linebreaks }}                          turn blank lines into <p> paragraphs
{{ request.path|urlencode }}                           safe inside a URL
{{ office|json_script:"office-data" }}                 pass a dict to JavaScript safely
```

Escaping: output is HTML-escaped by default, which blocks cross-site scripting. Only mark something safe (`|safe`) when you fully control the text.

### 4.3 Tags

```django
{% if articles %} ... {% else %} ... {% endif %}
{% for article in articles %} ... {% empty %} nothing here {% endfor %}
{% url 'article_detail' article.pk %}
{% csrf_token %}
{% now "Y" %}
{% with current=request.resolver_match.url_name %} ... {% endwith %}
{% load role_tags %}          load a custom filter library
```

`{% empty %}` runs when the loop's list is empty - `article_detail.html` uses it for "No comments yet". Inside a loop you also have `forloop.counter`, `forloop.first`, `forloop.last`.

Conditions support `==`, `!=`, `and`, `or`, `not`, `in`: `{% if current == 'home' %}`.

`navbar.html` uses a **custom filter** from `accounts/templatetags/role_tags.py`: `{% if user|has_role:"admin,editor,author" %}`. Writing your own is part of [rbac](rbac.md).

### 4.4 Template inheritance

**Idea.** Write the shared page skeleton once (`base.html`) with named holes called **blocks**, and let every page fill the holes.

```text
base.html
+-- <head> ... {% block title %} ... {% endblock %}
+-- {% include "navbar.html" %}
+-- {% if messages %} ... flash messages ...
+-- <main> {% block content %}{% endblock %} </main>
+-- <footer> ... </footer>
```

The child page, `blogs/templates/404.html`, starts like this:

```django
{% extends 'base.html' %}

{% block title %}Page not found – {{ site_name }}{% endblock %}

{% block content %}
<section class="mx-auto flex max-w-2xl flex-col items-center px-4 py-20 text-center sm:py-28">
    ...
</section>
{% endblock %}
```

Rules:

- `{% extends %}` must be the **first** tag in the file.
- Anything outside a `{% block %}` in a child template is ignored.
- `{{ block.super }}` pulls in the parent's block content when you want to add to it, not replace it.
- `base.html` also defines an empty `{% block extra_head %}{% endblock %}` so a page can inject extra `<head>` content (no page in this repo uses it yet; the contact page puts its map script inside `{% block content %}` instead).

### 4.5 Includes

`{% include %}` pastes another template in place, using the current context. `base.html` includes the navbar, and the home cards and the detail page both include the like/star widget:

```django
{% include "navbar.html" %}
...
{% include 'includes/engagement.html' %}
```

Use inheritance for the **page skeleton**, includes for **reusable fragments**. Fragments live in an `includes/` folder by convention.

### 4.6 Static pages

A static page is a view that only renders a template with (almost) no data. `about` is exactly that: one view line, one URL line, one template extending `base.html`. `about.html` even has `{% if mission %}` - an optional variable the view never supplies, so it quietly renders nothing.

### 4.7 Where templates are found

Because `APP_DIRS=True`, Django searches `<app>/templates/` of every installed app. `render(request, 'about.html')` finds `blogs/templates/about.html`. Because all apps share one namespace, two apps both having `base.html` would clash; apps that want their own use a subfolder (`accounts/templates/accounts/profile.html`, `console/templates/console/base.html`) and refer to it as `'accounts/profile.html'`.

### 4.8 TailwindCSS via CDN

The classes you see everywhere (`rounded-lg bg-indigo-600 px-4 py-2 ...`) are **TailwindCSS** utility classes. This project loads Tailwind with a script tag in `base.html`:

```html
<script src="https://cdn.tailwindcss.com"></script>
<script>
    tailwind.config = {
        theme: {
            extend: {
                fontFamily: {
                    sans: ['Inter', 'ui-sans-serif', 'system-ui', 'sans-serif'],
                    serif: ['Fraunces', 'ui-serif', 'Georgia', 'serif'],
                },
            },
        },
    };
</script>
```

The CDN build compiles styles in the browser, so it needs no Node.js or build step - perfect for learning. Its own authors say it is for development; a production site should use the Tailwind CLI to generate a static CSS file served by WhiteNoise ([guide 12](12-deployment-and-security.md)). The pages need an internet connection to look right.

---

## 5. The "like/rate" request in one picture

A good capstone for the whole guide - the like button on a card:

```text
home.html  --(include)-->  includes/engagement.html  -- <form method=post action="{% url 'like_article' ... %}">
                                                          |
 POST /blogs/7/like/  -->  urls.py: path('blogs/<int:pk>/like/', views.like_article)
                                                          |
 like_article(request, pk=7):  @require_POST, check login, get_object_or_404,
                               Like.objects.get_or_create ... delete if it existed
                                                          |
 _engagement_response():  fetch()? -> render only the widget
                          plain form? -> redirect back to `next`
```

Even this "advanced" feature is only URL -> view -> model -> template. The details are in [guide 10](10-engagement-comments-and-uploads.md).

---

## 6. Custom 404 and 403 pages

Django has built-in error handlers that look for **`404.html`** and **`403.html`** at the root of your template directories. Put those files in `blogs/templates/` and they replace the plain defaults. Both extend `base.html`, so they keep the navbar and styling.

`blogs/templates/403.html` (the whole file):

```django
{% extends 'base.html' %}

{% block title %}Access denied{% endblock %}

{% block content %}
<div class="mx-auto mt-16 max-w-md px-4 text-center">
    <h1 class="mb-2 text-4xl font-bold text-slate-900">403</h1>
    <p class="mb-6 text-slate-600">Your role does not allow you to open this page.</p>
    <a href="{% url 'home' %}" class="text-indigo-600">Back to the homepage</a>
</div>
{% endblock %}
```

| Status | Raised by | Template | Meaning |
|--------|-----------|----------|---------|
| 404 | no URL matched, `get_object_or_404`, `raise Http404` | `404.html` | not found |
| 403 | `raise PermissionDenied` | `403.html` | you are logged in but not allowed |
| 400 | bad request | `400.html` | malformed request |
| 500 | uncaught exception | `500.html` | server error |

The 404 template can use `{{ request_path }}` (Django supplies it) and checks `{% if user.is_authenticated %}` to adapt its links.

**Important:** with `DEBUG=True` Django shows its *technical* 404 page, hiding your custom one. To preview your design anyway, the project adds a route that is only active in debug mode (from `config/urls.py`):

```python
if settings.DEBUG:
    # With DEBUG on Django shows its technical 404; this route previews the real page.
    urlpatterns += [
        path('__404__/', lambda request: page_not_found(request, Exception('preview'))),
    ]
```

Visit http://127.0.0.1:8000/__404__/. To see the real behaviour for any URL, run with `DEBUG=False` (and make sure `ALLOWED_HOSTS` allows your host).

---

## Try it yourself

1. Run the server and open `/`, `/about/`, `/contact/`, `/counter/`, `/blogs/1/` (seed data first with `python manage.py seed_blogs`).
   ```bash
   python manage.py runserver
   ```
2. Visit `/blogs/99999/` and `/blogs/abc/`. Both give 404 - for different reasons. Which one never reaches a view?
3. Add a new static page **Privacy** in four steps:
   - `blogs/templates/privacy.html` that `{% extends 'base.html' %}` and fills `{% block content %}`
   - a view `def privacy(request): return render(request, 'privacy.html')`
   - `path('privacy/', views.privacy, name='privacy')` in `blogs/urls.py`
   - a link `<a href="{% url 'privacy' %}">Privacy</a>` in the footer of `base.html`
4. Post a comment while logged out. Where do you land, and what is in the address bar (`?next=...`)?
5. Open `/__404__/` with `DEBUG=True`, then change the heading in `404.html` and refresh.

## Common mistakes

| Symptom | Cause | Fix |
|---------|-------|-----|
| `NoReverseMatch: Reverse for 'x' not found` | Wrong name, or missing arguments | Match the `name=` in `urls.py`; pass `article.pk` for routes with `<int:pk>` |
| `TemplateDoesNotExist` | Wrong filename/folder or app not installed | Put it under `<app>/templates/`, check spelling |
| `CSRF verification failed` (403) | POST form lacks `{% csrf_token %}` | Add the tag inside every POST `<form>` |
| View returns `None` -> "didn't return an HttpResponse" | Forgot `return` on a branch | Return `render`/`redirect` in every path |
| `TypeError: view() got an unexpected keyword argument 'id'` | URL parameter name differs from view argument | Make them identical (`<int:pk>` -> `def view(request, pk)`) |
| Variable shows blank | Typo, or not in `context` | Check spelling and the dictionary passed to `render` |
| `MultiValueDictKeyError` | `request.POST['x']` with missing field | Use `request.POST.get('x', '')` |
| Resubmit-form prompt on refresh | Rendered after POST instead of redirecting | `return redirect(...)` after success |
| Custom 404 never shows | `DEBUG=True` | Use `/__404__/` or set `DEBUG=False` |
| `{% extends %}` ignored content | Content placed outside `{% block %}` | Move it inside a block |
| Styles missing | No internet (Tailwind CDN) | Connect, or build Tailwind locally |
| Navbar link goes to the wrong page or a button returns 400 | Two routes share one `name=`; `{% url %}` picked the other one | Give every route a unique name (the API logout is `api_logout`, the site's is `logout`) |
| Page changes on a POST-only URL give 405 | `@require_POST` view opened by GET | Use a form (or `fetch`) with method POST |

## Exercises

1. **Easy.** Add a `/privacy/` page (Try it yourself #3) and highlight it in the navbar when active, using `request.resolver_match.url_name`.
2. **Easy.** In `home.html`, change `truncatewords:32` to `20` and show the word count with `{{ article.body|wordcount }}`.
3. **Medium.** Write a view `author_articles(request, author_id)` mapped at `authors/<int:author_id>/` that lists that author's published articles using `get_object_or_404(Author, pk=author_id)` and a new template that extends `base.html`. Link to it from the article card with `{% url %}`.
4. **Medium.** The counter now handles `add`, `reset` and `remove` inside one view. Add a fourth action, `edit`: let the user change the calories of an entry (a hidden `action=edit` and `food_id`, plus a number input), update it with `Food.objects.filter(pk=..., consumed_on=today).update(calories=...)`, and ignore non-positive numbers. As a stretch, move Remove into its own `@require_POST` view `delete_food` at `counter/<int:pk>/delete/` (using `get_object_or_404`) and compare the two designs: which is easier to test and to read?
5. **Hard.** Make the 403 page show which role was needed: create a custom `handler403` view in `config/urls.py` that renders `403.html` with extra context. Read how Django's `handler403` is documented, and keep the template working with a missing context value.

## Recap

- Request -> middleware -> URL resolver -> view -> template -> response.
- `path()` + converters (`<int:pk>`) route URLs; name every route (names must be unique) and use `{% url %}` / `reverse` instead of hard-coded paths.
- Views fetch data, build a `context` dict and `render` a template. `get_object_or_404` handles missing rows.
- GET reads, POST writes (with `{% csrf_token %}`); redirect after a successful POST; use `messages` for one-time notices.
- Decorators (`require_POST`, `login_required`, `role_required`) guard views.
- Templates: `{{ var|filter }}`, `{% tag %}`, `{% extends %}`/`{% block %}` for layout, `{% include %}` for fragments.
- `404.html` and `403.html` customise error pages; use `/__404__/` to preview with `DEBUG=True`.
- TailwindCSS arrives via a CDN script in `base.html` - handy for learning, replace with a build for production.

Previous: [02 - Models, migrations and the admin](02-models-migrations-and-admin.md) | Next: [04 - Forms](04-forms.md).
