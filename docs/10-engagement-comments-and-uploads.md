# 10 - Engagement, Comments, Article Pages and Image Uploads (Lessons 19, 20, 22, 23)

A blog is not finished when people can read it. Readers want to react (like,
rate), join the conversation (comment) and see pictures. Authors want a proper
page for their article and a way to upload a cover image. This guide covers all
of that, and the security thinking that goes with letting strangers submit
data and files.

## What you will learn

- How to model "one per user per thing" with `UniqueConstraint` and
  `CheckConstraint`.
- How to compute counts and averages in the database with `annotate`
  (`blogs/engagement.py`) without the N+1 query trap.
- Progressive enhancement: a form that works with plain HTTP and gets nicer
  with `fetch()`, including how a `401` is handled.
- How to build a comments feature with an "owner or moderator" delete rule.
- How the article detail page decides who may see a draft.
- How image uploads work with Cloudinary: `CloudinaryField`, URL
  transformations, a reusable form mixin, and validation.
- File upload security rules you must always apply.

## Prerequisites

- Models and migrations: [02-models-migrations-and-admin.md](02-models-migrations-and-admin.md)
- Views, URLs, templates: [03-urls-views-and-templates.md](03-urls-views-and-templates.md)
- Forms: [04-forms.md](04-forms.md)
- Roles: [rbac.md](rbac.md) and [06-authentication.md](06-authentication.md)

---

## Part A. Likes and 1-5 star ratings (lesson 19)

### A.1 The idea: one row per user per article

A like is a fact: "user 7 likes article 3". A rating is: "user 7 gave article 3
four stars". Each fact is **one row** in its own table. Counting likes is then
just counting rows. The rule we must protect is *a user can like an article
only once and have only one rating per article*.

You could enforce that in Python ("check first, then insert"), but two
simultaneous requests can both pass the check. The robust way is to let the
**database** enforce it with a constraint. From `blogs/models.py`:

```python
class Like(models.Model):
    """A user's like on an article (one per user per article)."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="article_likes")
    article = models.ForeignKey(Article, on_delete=models.CASCADE, related_name="likes")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "article"], name="unique_like_per_user_article"),
        ]
```

And the rating, which also limits the value to 1 to 5 twice (a validator for
forms, a `CheckConstraint` for the database):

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

Notes for learners:

- `related_name="likes"` is what lets you write `article.likes.count()`.
- Validators run in forms and `full_clean()`; they do **not** run on
  `Model.objects.create(...)`. The `CheckConstraint` is the safety net that
  works for every code path.
- Constraints live in the migration (see
  [02-models-migrations-and-admin.md](02-models-migrations-and-admin.md)).

### A.2 Counting efficiently: `annotate`

A card on the home page needs, per article: number of likes, number of ratings,
average rating, number of comments. The slow way is a loop that runs 3 extra
queries per article (the "N+1 problem"). The fast way is to let the database
compute these in the same query. From `blogs/engagement.py`:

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

Why `distinct=True`? When SQL joins an article to its likes **and** ratings
**and** comments, every combination appears. An article with 2 likes and 3
ratings produces 6 joined rows, so a plain `Count("likes")` would say 6. With
`distinct=True` it counts each distinct like once and gives 2. (`Avg` of the
stars is not distorted because every rating is repeated the same number of
times.)

The second helper adds the **current user's** state:

```python
def attach_user_state(articles, user):
    """Set `liked` and `my_rating` on each article for this user (2 queries total)."""
    articles = list(articles)
    if user.is_authenticated and articles:
        ids = [a.pk for a in articles]
        liked = set(Like.objects.filter(user=user, article_id__in=ids).values_list("article_id", flat=True))
        rated = dict(Rating.objects.filter(user=user, article_id__in=ids).values_list("article_id", "stars"))
    else:
        liked, rated = set(), {}
    for article in articles:
        article.liked = article.pk in liked
        article.my_rating = rated.get(article.pk, 0)
        article.rounded_average = round(article.average_rating or 0)
    return articles
```

Pattern: **fetch all the user's likes for these articles in one query, put them
in a set, then look up in memory.** Two queries total, no matter how many
articles.

The home view combines them (`blogs/views.py`):

```python
    articles = with_engagement(
        Article.objects.filter(is_published=True).select_related('author').order_by('-published_on', '-id')
    )
    context = {
        'articles': attach_user_state(articles, request.user),
        'star_values': STAR_VALUES,
        'next': request.get_full_path(),
    }
```

`select_related('author')` adds a JOIN so showing `article.author` does not
query again.

### A.3 The like and rate views

```python
@require_POST
def like_article(request, pk):
    """Toggle the current user's like on a published article."""
    if not request.user.is_authenticated:
        return _login_needed(request)
    article = get_object_or_404(Article, pk=pk, is_published=True)
    like, created = Like.objects.get_or_create(user=request.user, article=article)
    if not created:
        like.delete()
    return _engagement_response(request, article.pk)
```

- `@require_POST`: changing data must never be a GET (links can be
  prefetched, and CSRF protection only covers unsafe methods). Wrong method
  gives `405`.
- `get_or_create` plus "delete if it already existed" makes a **toggle**.
- `is_published=True` in the lookup means a draft returns `404`.

Rating uses the same shape but validates its input first:

```python
    try:
        stars = int(request.POST.get('stars', ''))
    except ValueError:
        return HttpResponseBadRequest('stars must be a number from 1 to 5')
    if stars not in STAR_VALUES:
        return HttpResponseBadRequest('stars must be a number from 1 to 5')
    existing = Rating.objects.filter(user=request.user, article=article).first()
    if existing and existing.stars == stars:
        existing.delete()
    else:
        Rating.objects.update_or_create(user=request.user, article=article, defaults={'stars': stars})
    return _engagement_response(request, article.pk)
```

`update_or_create` means "change my rating" never creates a second row.
Clicking the star you already chose removes your rating. **Never trust the
browser**: the HTML only shows five buttons, but anyone can POST `stars=99`,
so the view re-checks.

### A.4 Progressive enhancement: works without JavaScript

The widget is a normal `<form method="post">`. Without JavaScript the browser
submits it, the server toggles the like and redirects back: slower (full page
reload) but functional. With JavaScript, we intercept the submit, call
`fetch()`, and swap in the refreshed HTML. That layering is called
**progressive enhancement**.

```
 no JS:   click -> form POST -> server -> 302 redirect -> full page reload
 with JS: click -> fetch POST (X-Requested-With header)
                -> server -> returns just the widget HTML (200)
                -> JS replaces the old widget in the page
```

The server tells the two cases apart by a header. From `blogs/views.py`:

```python
def _engagement_response(request, article_pk):
    """Answer a like/rate request: the refreshed widget for fetch(), a redirect otherwise."""
    article = attach_user_state(
        with_engagement(Article.objects.filter(pk=article_pk)), request.user
    )[0]
    next_url = request.POST.get('next') or reverse('home')
    if request.headers.get('x-requested-with') == 'XMLHttpRequest':
        return render(request, 'includes/engagement.html', {
            'article': article, 'next': next_url, 'star_values': STAR_VALUES,
        })
    if not url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        next_url = reverse('home')
    return redirect(next_url)
```

Two details:

1. The same template, `includes/engagement.html`, renders both the full page
   and the AJAX reply, so there is one source of truth for the markup.
2. `next` comes from the form, so an attacker could craft a form with
   `next=https://evil.example/`. `url_has_allowed_host_and_scheme` rejects
   other hosts (an **open redirect** defence; tested in
   `test_ajax_returns_refreshed_widget_and_redirect_is_safe`).

### A.5 The template: `includes/engagement.html`

The widget starts with the marker the JavaScript uses and the form that carries
`data-engage`:

```html
<div class="engagement mt-5 flex items-center justify-between border-t border-slate-100 pt-4" id="engagement-{{ article.pk }}">
    <div class="flex items-center gap-1">
    <form method="post" action="{% url 'like_article' article.pk %}" data-engage>
        {% csrf_token %}
        <input type="hidden" name="next" value="{{ next }}">
        <button type="submit" ...
                aria-pressed="{% if article.liked %}true{% else %}false{% endif %}"
```

The five stars are generated by a loop over `star_values` (passed in from the
view), each button submitting `name="stars" value="{{ i }}"`:

```html
            {% for i in star_values %}
            <button type="submit" name="stars" value="{{ i }}" class="rounded p-0.5 transition hover:scale-110"
```

Accessibility is built in: `aria-pressed`, `aria-label` and `title` explain the
button to screen readers.

### A.6 The JavaScript in `base.html`

```html
    <script>
        // Like / rate without a page reload; the forms still work without JavaScript.
        document.addEventListener('submit', async (event) => {
            const form = event.target;
            if (!form.matches('form[data-engage]')) return;
            event.preventDefault();
            const widget = form.closest('.engagement');
            try {
                const response = await fetch(form.action, {
                    method: 'POST',
                    body: new FormData(form, event.submitter),
                    headers: {'X-Requested-With': 'XMLHttpRequest'},
                    credentials: 'same-origin',
                });
                if (response.status === 401) {
                    window.location.href = "{% url 'login' %}?next=" + encodeURIComponent(location.pathname + location.search);
                } else if (response.ok) {
                    widget.outerHTML = await response.text();
                }
            } catch (e) {
                form.submit();
            }
        });
    </script>
```

Line by line:

| Code | Why |
|------|-----|
| `document.addEventListener('submit', ...)` | **event delegation**: one listener handles every present and future form, including the widget we replace later |
| `form.matches('form[data-engage]')` | only touch our forms |
| `event.preventDefault()` | stop the normal full-page submit |
| `new FormData(form, event.submitter)` | includes the CSRF token and the **clicked star button's** `stars` value |
| `X-Requested-With` header | how the server recognises a fetch call |
| `credentials: 'same-origin'` | send the session cookie |
| `response.status === 401` | not logged in: send the visitor to the login page and come back |
| `widget.outerHTML = await response.text()` | swap the old widget for the server's new one |
| `catch (e) { form.submit(); }` | network trouble: fall back to the plain form |

### A.7 Handling anonymous users: 401 vs redirect

```python
def _login_needed(request):
    """Anonymous like/rate attempts: 401 for fetch(), login redirect otherwise."""
    if request.headers.get('x-requested-with') == 'XMLHttpRequest':
        return HttpResponse(status=401)
    return redirect_to_login(request.POST.get('next') or reverse('home'))
```

Why not always redirect? `fetch` follows redirects silently and would hand
JavaScript the login page's HTML, which it would paste into the widget. A `401
Unauthorized` is an unambiguous signal the script can act on.

### A.8 Counts in the API

The REST serializer reuses the annotations, so API and website never disagree:

```python
class ArticleSerializer(serializers.ModelSerializer):
    like_count = serializers.IntegerField(read_only=True)
    rating_count = serializers.IntegerField(read_only=True)
    average_rating = serializers.FloatField(read_only=True)
```

and `BlogViewSet.queryset = with_engagement(...)`. See
[05-rest-api.md](05-rest-api.md).

---

## Part B. Comments (lesson 23)

### B.1 The model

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
```

Unlike likes, there is **no** unique constraint: a user may comment many
times. `on_delete=CASCADE` means deleting an article removes its comments.
`MAX_LENGTH` is a class constant so the model, the form and the template all
share one number. Note `TextField(max_length=...)` only affects the HTML form
widget; it is **not** enforced by the database, so the form also validates:

```python
class CommentForm(forms.ModelForm):
    class Meta:
        model = Comment
        fields = ["body"]
        ...
    def clean_body(self):
        body = self.cleaned_data["body"].strip()
        if not body:
            raise forms.ValidationError("Write something before posting.")
        if len(body) > Comment.MAX_LENGTH:
            raise forms.ValidationError(f"Comments are limited to {Comment.MAX_LENGTH} characters.")
        return body
```

The form exposes only `body`. The `user` and `article` are set by the view from
`request.user` and the URL, so a visitor can **never** post a comment as
someone else (this defends against **mass assignment**; see
[12-deployment-and-security.md](12-deployment-and-security.md)).

### B.2 Add and delete views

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

This is the classic **Post/Redirect/Get** pattern: after a successful POST we
redirect, so refreshing the browser does not resubmit the comment. When the
form is invalid we re-render the same page (status `400`) with the form's
errors visible and the typed text preserved.

### B.3 Who may delete? Owner or moderator

```python
def can_delete_comment(user, comment):
    """Authors of a comment and moderators (admin, editor) may delete it."""
    return user.is_authenticated and (
        comment.user_id == user.id or user_has_role(user, Role.ADMIN, Role.EDITOR)
    )
```

```python
@require_POST
def delete_comment(request, pk):
    if not request.user.is_authenticated:
        return redirect_to_login(reverse('home'))
    comment = get_object_or_404(Comment.objects.select_related('article'), pk=pk)
    if not can_delete_comment(request.user, comment):
        raise PermissionDenied
    ...
```

Two defences work together, and you need **both**:

1. **The view** refuses (`PermissionDenied` gives a `403`).
2. **The template** only shows the Delete button when allowed. The view sets
   `comment.can_delete = can_delete_comment(request.user, comment)` for each
   comment and the template checks `{% if comment.can_delete %}`.

Hiding a button is a courtesy, not security: anyone can send the POST by hand.
The server-side check is the security. Because the same function is used in
both places, the UI and the rule cannot drift apart.

### B.4 Moderation page in the console

Admins also moderate from `/manage/comments/` (see
[11-admin-dashboard.md](11-admin-dashboard.md)): list all comments, search them,
delete any. Comment counts also appear on cards (via `comment_count`) and in
the API.

---

## Part C. The article detail page (lesson 22)

`/blogs/<id>/` shows the full text, cover image, like/star widget and comments.

```python
def _render_article(request, pk, comment_form=None, status=200):
    article = get_object_or_404(with_engagement(Article.objects.select_related('author')), pk=pk)
    is_preview = not article.is_published
    if is_preview and not (request.user.is_authenticated and can_edit_article(request.user, article)):
        raise Http404
    article = attach_user_state([article], request.user)[0]
    comments = list(article.comments.select_related('user__profile'))
    for comment in comments:
        comment.can_delete = can_delete_comment(request.user, comment)
    ...
```

### C.1 Draft preview rules

| Visitor | Published article | Draft |
|---------|-------------------|-------|
| Anonymous | page | 404 |
| Logged in, unrelated | page | 404 |
| Author of the article | page | page with "Draft preview" banner |
| Editor / admin | page | page with banner |

We answer `404`, not `403`, so a stranger cannot even learn that a draft with
that id exists. In a preview, the like widget and the comment form are hidden
(`{% if not is_preview %}` in the template), and `like_article`/`add_comment`
use `is_published=True` in their lookups, so even a hand-crafted request cannot
react to a draft.

The REST API applies the same idea. `BlogViewSet.get_queryset()` hides drafts
from the public, shows an Author their own drafts and shows Editors and staff
everything, so a draft cannot be read through `/v1/blogs/` either
([05-rest-api.md](05-rest-api.md)). Whenever a rule protects data in the website,
ask where the *other* door (the API) is.

`can_edit_article` is the same function the edit button uses:

```python
def can_edit_article(user, article):
    """Admins/editors may edit anything; authors only their own articles."""
    if user_has_role(user, Role.ADMIN, Role.EDITOR):
        return True
    return user_has_role(user, Role.AUTHOR) and article.author.user_id == user.id
```

### C.2 Other details worth reading

- `select_related('user__profile')` loads each commenter's avatar data in one
  query instead of one per comment.
- Reading time: `max(1, round(len(article.body.split()) / 200))` (about 200
  words per minute).
- The body is rendered `{{ article.body|linebreaks }}`. `linebreaks` turns blank
  lines into paragraphs **and keeps HTML escaped**, so an author who types
  `<script>` shows text, not code. The tests prove it
  (`Second paragraph with &lt;b&gt;tags&lt;/b&gt;`). Never use `|safe` on user text.
- The custom `404.html` extends `base.html`, so missing pages keep the navbar.
  Django passes `request_path` to the default 404 view, which the template shows.
  With `DEBUG=True` Django shows its own debug 404 instead; `config/urls.py` adds
  a `/__404__/` preview route only when `settings.DEBUG` is on.

---

## Part D. Image uploads on Cloudinary (lesson 20)

### D.1 Why not store files in the project folder?

Uploaded files are not code. On many hosts (Heroku-style, containers) the
local disk is wiped on every deploy, and a single server's disk cannot be shared
between several servers. A **media service** such as Cloudinary stores the file,
serves it from a fast CDN, and can resize it for you through the URL.

```
 browser --(multipart form)--> Django --validate--> Cloudinary API (upload)
                                    |                   |
                          saves public_id in DB   <-----+
 later:  <img src="https://res.cloudinary.com/<cloud>/image/upload/w_800,.../blogs/articles/abc">
```

Only a short **public id** (like `blogs/articles/abc123`) goes in your
database; the image bytes live at Cloudinary.

### D.2 Configuration

In `config/settings.py`:

```python
CLOUDINARY_URL = config('CLOUDINARY_URL', default='')
if CLOUDINARY_URL:
    os.environ['CLOUDINARY_URL'] = CLOUDINARY_URL   # read by the cloudinary SDK on import
import cloudinary  # noqa: E402  (must come after CLOUDINARY_URL is exported)
cloudinary.config(secure=True)
```

`CLOUDINARY_URL` has the form `cloudinary://<api_key>:<api_secret>@<cloud_name>`
(copy it from your Cloudinary dashboard into `.env`; never commit it). The SDK
reads it from the environment when imported, which is why the code exports it
first. `secure=True` makes generated URLs `https`. If the variable is empty,
uploads are simply disabled (see below) and the site still works.

### D.3 Storing images: `CloudinaryField`

```python
class Article(models.Model):
    ...
    image = CloudinaryField("image", folder="blogs/articles", null=True, blank=True)
```

`Profile.avatar` in `accounts/models.py` does the same with
`folder="blogs/avatars"`. A `CloudinaryField` is a column holding the public id;
when you save an uploaded file to it, the field uploads the file and stores the
resulting id. `null=True, blank=True` makes the image optional.

### D.4 Building URLs with transformations

Cloudinary resizes on demand: you ask for a size in the URL. The models wrap
that in properties:

```python
    @property
    def image_url(self):
        """Cover image cropped to 16:9 (served from Cloudinary), or None."""
        return self.image.build_url(width=800, height=450, crop="fill", gravity="auto",
                                    fetch_format="auto", quality="auto") if self._has_image() else None

    @property
    def thumb_url(self):
        return self.image.build_url(width=96, height=64, crop="fill", gravity="auto",
                                    fetch_format="auto", quality="auto") if self._has_image() else None
```

| Option | Meaning |
|--------|---------|
| `width`, `height` | output size (so a 6000 px photo is never sent to a phone) |
| `crop="fill"` | fill the box exactly, cropping the overflow |
| `gravity="auto"` | crop around the interesting part (`face` for avatars) |
| `fetch_format="auto"` | best format the browser supports (WebP/AVIF) |
| `quality="auto"` | smallest file that still looks good |

The result looks like `https://res.cloudinary.com/<cloud>/image/upload/c_fill,g_auto,h_450,w_800/.../blogs/articles/abc123`
(illustrative). The `_has_image()` guard matters: a freshly uploaded,
not-yet-saved file has no Cloudinary URL yet, and an article without an image
returns `None`, which templates test with `{% if article.image_url %}`.

`Profile` offers `avatar_url` (96 px square, face-aware) and
`avatar_large_url` (240 px) in the same way.

### D.5 Validation: `config/images.py`

Anything a user uploads is untrusted input. The constants and the field:

```python
MAX_IMAGE_BYTES = 5 * 1024 * 1024
ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif"}


def uploads_enabled():
    return bool(settings.CLOUDINARY_URL)


def image_form_field(label):
    return forms.FileField(
        label=label,
        required=False,
        widget=forms.FileInput(attrs={"accept": ",".join(sorted(ALLOWED_IMAGE_TYPES))}),
        help_text="JPG, PNG, WebP or GIF, up to 5 MB.",
    )
```

The `accept` attribute only filters the file picker in the browser. It is a
convenience, **not** a defence; the real checks run on the server, in a mixin
both forms share:

```python
class ImageUploadFormMixin:
    image_fields = ()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in self.image_fields:
            if getattr(self.instance, name, None):
                self.fields[f"remove_{name}"] = forms.BooleanField(
                    required=False, label=f"Remove current {self.fields[name].label.lower()}"
                )

    def clean(self):
        cleaned = super().clean()
        for name in self.image_fields:
            upload = cleaned.get(name)
            # With no new file, FileField hands back the initial (existing) value.
            if isinstance(upload, UploadedFile):
                if upload.content_type not in ALLOWED_IMAGE_TYPES:
                    self.add_error(name, "Upload a JPG, PNG, WebP or GIF image.")
                elif upload.size > MAX_IMAGE_BYTES:
                    self.add_error(name, "The image is larger than 5 MB.")
                elif not uploads_enabled():
                    self.add_error(name, "Image uploads are not configured (set CLOUDINARY_URL).")
            elif cleaned.get(f"remove_{name}"):
                cleaned[name] = None
            else:
                cleaned[name] = getattr(self.instance, name)
        return cleaned
```

What it solves, in the order a student would hit the problems:

1. **Type and size** are checked before anything is sent to Cloudinary.
2. **Keeping the existing image.** A form with a file input that is left empty
   would otherwise overwrite the stored image with nothing. The last `else`
   puts the current value back.
3. **Removing the image** is an explicit "Remove current ..." checkbox.
4. **Graceful degradation.** Without `CLOUDINARY_URL` the user gets a friendly
   form error, not a crash.

The mixin is used by `BlogForm` (field `image`, `image_fields = ("image",)`)
and `ProfileForm` (field `avatar`). Because it is a *mixin*, it must come
**before** `forms.ModelForm` in the base-class list:

```python
class BlogForm(ImageUploadFormMixin, forms.ModelForm):
```

Templates that upload files need the right encoding. In `add_blog.html`:

```html
<form method="post" class="space-y-5" novalidate enctype="multipart/form-data">
```

and the views must pass `request.FILES` to the form
(`BlogForm(request.POST, request.FILES, user=request.user)`). **Forgetting
`enctype` or `request.FILES` is the most common reason "my upload does
nothing".**

### D.6 File upload security rules

| Rule | How this project follows it |
|------|-----------------------------|
| Never trust the file name or extension | we never use the file name; Cloudinary assigns the id |
| Never trust the browser's content type alone | the type is checked and Cloudinary re-encodes images; for stricter checks you can open the file with Pillow |
| Limit size | 5 MB check before upload (also set `DATA_UPLOAD_MAX_MEMORY_SIZE` / web server limits in production) |
| Allow-list, not block-list | only four image types are accepted |
| Do not serve uploads from your own origin | files are served from `res.cloudinary.com`, so an uploaded `.html` cannot run on your site's domain |
| Never `|safe` anything user-controlled | templates escape by default |
| Keep secrets out of git | `CLOUDINARY_URL` is read from `.env` |
| Require login and a role to upload | `add_blog` needs admin/editor/author; profile needs login |

The tests (`blogs/test_images.py`) show an `.html` file posing as an upload
being rejected with the upload function never called. See
[09-testing.md](09-testing.md) for how Cloudinary is mocked.

---

## Try it yourself

1. **See the annotations.** Open a Django shell and compare queries:
   ```bash
   python manage.py shell
   ```
   ```python
   from django.db import connection, reset_queries
   from django.conf import settings
   from blogs.models import Article
   from blogs.engagement import with_engagement
   settings.DEBUG = True
   reset_queries()
   rows = [(a.title, a.like_count, a.average_rating) for a in with_engagement(Article.objects.all())]
   print(len(connection.queries), "query")
   ```
2. **Prove progressive enhancement.** Open the home page, log in, then disable
   JavaScript in your browser's dev tools and click a heart. It still works
   (full reload). Re-enable JavaScript: no reload, and the Network tab shows a
   `POST` with the `X-Requested-With` header.
3. **See the 401 path.** Log out, open dev tools -> Network, click a heart. You
   should see a `401` and then land on the login page with `?next=`.
4. **Upload an image.** Put your `CLOUDINARY_URL` in `.env` (never commit it),
   restart the server, log in as an author, add a blog with a cover image, and
   check the home page `<img src>`. Change `w_800` in the URL by hand to
   `w_200` in the browser to see on-the-fly resizing.
5. **Run the related tests:**
   ```bash
   python manage.py test blogs.tests.LikeAndRatingTests blogs.tests.CommentTests blogs.test_images
   ```

## Common mistakes

| Symptom | Cause | Fix |
|---------|-------|-----|
| Like count is double or triple what it should be | `Count()` over several joins without `distinct=True` | use `Count("x", distinct=True)` |
| `IntegrityError: UNIQUE constraint ... unique_like_per_user_article` | `Like.objects.create` called twice | use `get_or_create` / `update_or_create` |
| Upload form saves but no image | missing `enctype="multipart/form-data"` or `request.FILES` | add both |
| Saving the profile erases the avatar | bare `FileField` returns `None` when empty | use `ImageUploadFormMixin` (keeps current value) |
| "Image uploads are not configured" | `CLOUDINARY_URL` empty | set it in `.env`, restart |
| Heart click returns the login page HTML inside the widget | view redirected instead of sending `401` for fetch | keep the `X-Requested-With` check in `_login_needed` |
| Delete button hidden but the URL still deletes | only the template was checked | keep the check in the view (`PermissionDenied`) |
| Draft visible to everyone | forgot `is_published` / permission check | use `_render_article`'s rule |
| User text renders as HTML | `|safe` or `mark_safe` on user input | remove it; rely on auto-escaping |
| `AttributeError: 'UploadedFile' ... build_url` | calling `build_url` on an unsaved upload | guard with `_has_image()` |

## Exercises

1. **Easy.** Add a `title` to the comment count on cards showing "3 comments"
   using `{{ article.comment_count }} comment{{ article.comment_count|pluralize }}`.
2. **Easy.** Raise the comment limit to 2000 characters. Which files change?
   (Hint: only one constant, plus a migration. Why a migration?)
3. **Medium.** Add a `Bookmark` model (one per user per article) with a
   `UniqueConstraint`, and a `bookmark_article` toggle view copying
   `like_article`. Write three tests: toggle, anonymous, draft.
4. **Medium.** Let users edit their own comments within 10 minutes. Where do
   you enforce the time limit: template, view, or both? Write the test first.
5. **Harder.** Add a Pillow check to `ImageUploadFormMixin.clean` that opens the
   upload with `PIL.Image.open(upload).verify()` and rejects files that are
   not valid images even when the declared type says `image/png`.
   (Illustrative: add `Pillow` to `requirements.txt` first.)

## Recap

- Model "once per user" facts with a `UniqueConstraint`; protect value ranges
  with a `CheckConstraint`.
- Compute aggregates in the database with `annotate` and `distinct=True`; fetch
  per-user state in bulk, not in a loop.
- Build forms that work without JavaScript, then enhance with `fetch`;
  signal "log in" to scripts with `401`.
- Always repeat permission checks on the server; hiding buttons is not security.
- Cloudinary stores the file, your database stores the public id, and URL
  options resize images on demand.
- Validate uploads by allow-listed type and size, keep existing files unless the
  user says otherwise, and never mark user content as safe.

## Next

Continue with [11-admin-dashboard.md](11-admin-dashboard.md) to see how
administrators moderate all of this. Docs index: [README.md](../README.md).
