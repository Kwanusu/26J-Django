# Guide 04: Forms

Lesson 5 of the course. Forms are how users send data to your site: writing an
article, posting a comment, registering, paying. Django's form system turns
that into three jobs it does for you: **render** the HTML, **validate** what
came back, and **hand you clean Python values**.

## What you will learn

- How a plain HTML form differs from a Django form, and why you want the latter.
- `forms.Form` versus `forms.ModelForm`, and when to pick each.
- The three layers of validation: field rules, `clean_<field>()` and `clean()`.
- Why `{% csrf_token %}` is mandatory on every POST form.
- How to render a form by hand, with `{{ form.as_p }}` and with a reusable partial.
- File uploads: `enctype="multipart/form-data"` and `request.FILES`.
- How this project uses all of it: `BlogForm`, `CommentForm`, `LoginForm`,
  `RegisterForm`, `ProfileForm`, `RoleForm`, `PaymentForm`.
- Why the newsletter and contact views (raw `request.POST`) are the "before"
  picture, and how to rewrite them as proper forms.

## Prerequisites

- [02-models-migrations-and-admin.md](02-models-migrations-and-admin.md): you know what a model and a field are.
- [03-urls-views-and-templates.md](03-urls-views-and-templates.md): you know how a URL reaches a view and a template.
- Python classes and inheritance at a basic level.

---

## 1. HTML forms versus Django forms

A browser form is just HTML. When the user presses the button the browser
sends an HTTP request (here `POST`) with `name=value` pairs:

```html
<form method="post" action="/subscribe/">
  <input type="email" name="email">
  <button type="submit">Subscribe</button>
</form>
```

Django receives those pairs as `request.POST`, a dictionary-like object of
**strings**. Nothing is checked: the browser's `required` and `type="email"`
attributes can be bypassed by anyone with `curl`. You must validate on the
server, always.

A Django form class describes the fields once and then gives you:

| Job | Raw `request.POST` | Django form |
|---|---|---|
| Render inputs | write HTML by hand | `{{ form.title }}` |
| Check required / length / type | `if` statements | declared on the field |
| Convert types | `int(...)`, `try/except` | `cleaned_data` is already `int`, `date`, ... |
| Show errors next to the field | build messages yourself | `form.errors` |
| Re-fill the form after an error | copy values back by hand | automatic (bound form) |
| Save to the database | `Model(...).save()` | `form.save()` (ModelForm) |

### The request flow of a form page

```
GET  /blogs/add/   -> view builds an UNBOUND form  -> template shows empty inputs
POST /blogs/add/   -> view builds a BOUND form with request.POST (+ request.FILES)
                       form.is_valid() ?
                          yes -> use form.cleaned_data / form.save(), then redirect
                          no  -> render the same template; form now carries errors
```

Two vocabulary words:

- **Unbound form**: no data, used for the first display (`BlogForm(user=request.user)`).
- **Bound form**: constructed with data (`BlogForm(request.POST, request.FILES, ...)`). Only a bound form can be validated.

Always **redirect after a successful POST** (the "Post/Redirect/Get" pattern)
so a browser refresh does not resubmit the form.

---

## 2. `Form` versus `ModelForm`

`forms.Form` declares every field by hand. Use it when the form does **not**
map to one database row (login code, payment request, search box).

`forms.ModelForm` builds its fields from a model. You list which fields to
include in `Meta`, and you get `form.save()` for free. Use it whenever the
form creates or edits a model instance.

```python
# illustrative: the same idea, two ways
class ArticleForm(forms.ModelForm):          # fields come from the Article model
    class Meta:
        model = Article
        fields = ["title", "body"]

class SearchForm(forms.Form):                # not tied to any table
    q = forms.CharField(max_length=100)
```

Model field to form field mapping (the common ones):

| Model field | Form field | Widget (the HTML) |
|---|---|---|
| `CharField` | `CharField` | `<input type="text">` |
| `TextField` | `CharField` | `<textarea>` |
| `EmailField` | `EmailField` | `<input type="email">` |
| `BooleanField` | `BooleanField` | `<input type="checkbox">` |
| `ForeignKey` | `ModelChoiceField` | `<select>` of rows |
| `DateField` | `DateField` | `<input type="text">` / date |
| `FileField` / `ImageField` | `FileField` / `ImageField` | `<input type="file">` |

Rule of thumb for `Meta.fields`: always list fields explicitly. Never use
`fields = "__all__"` on a form that ordinary users submit, because adding a
sensitive column to the model later would silently expose it.

---

## 3. A real ModelForm: `BlogForm`

File: `blogs/forms.py`.

```python
class BlogForm(ImageUploadFormMixin, forms.ModelForm):
    author = forms.ModelChoiceField(
        queryset=Author.objects.all(),
        empty_label="Select an Author",
    )

    image = image_form_field("Cover image")
    image_fields = ("image",)

    class Meta:
        model = Article
        fields = ["author", "title", "body", "image", "is_published"]
        widgets = {
            "body": forms.Textarea(attrs={"rows": 6}),
        }
```

What is going on:

- `class Meta: model = Article` ties the form to the `Article` model, so
  `title`, `body` and `is_published` come from the model automatically.
- `author` is **redeclared** at class level to customise it: the dropdown's
  blank choice reads "Select an Author".
- `widgets` changes how a field renders without changing its logic (here, a
  6-row textarea).
- `image` is a Cloudinary field, so the project replaces it with a plain
  `FileField` made by the helper `image_form_field` (see section 8).
- `ImageUploadFormMixin` comes **before** `forms.ModelForm` in the bases. Python
  looks at bases left to right, so the mixin's `clean()` and `__init__` wrap the
  ModelForm's.

### Restricting the author field to the logged-in user

Authors may only write as themselves, so they must not see the author picker.
The form accepts an extra keyword argument, `user`:

```python
    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        # Authors can only write as themselves, so they do not get the picker.
        self.restrict_to_user = bool(user) and get_role(user) == Role.AUTHOR and not user.is_superuser
        if self.restrict_to_user:
            del self.fields["author"]
```

`self.fields` is the form's mutable copy of its field dictionary. Deleting
`"author"` means the field is not rendered and not required in validation.
The view then fills it in on the server, where the user cannot tamper with it
(`blogs/views.py`):

```python
@role_required(Role.ADMIN, Role.EDITOR, Role.AUTHOR)
def add_blog(request):
    if request.method == 'POST':
        form = BlogForm(request.POST, request.FILES, user=request.user)
        if form.is_valid():
            blog = form.save(commit=False)
            if form.restrict_to_user:
                blog.author = author_profile_for(request.user)
            blog.save()
            return redirect('dashboard')
    else:
        form = BlogForm(user=request.user)
    return render(request, 'add_blog.html', {'form': form})
```

Key ideas in this view:

- `request.POST, request.FILES, user=request.user`: text goes in the first
  argument, uploaded files in the second, your custom argument by keyword.
- `form.save(commit=False)` builds the `Article` object **without** writing it,
  so you can set `blog.author` yourself before `blog.save()`.
- Never trust the client for ownership. An author could POST `author=3` by hand;
  deleting the field and setting it server-side makes that impossible.
- If validation fails, the view falls through to `render(...)` with the **bound**
  form, which now contains the user's input and the error messages.

The `edit_blog` view reuses the same form for editing by passing
`instance=article`:

```python
    form = BlogForm(request.POST or None, request.FILES or None, instance=article, user=request.user)
    if request.method == 'POST' and form.is_valid():
        form.save()
```

`request.POST or None` is a shortcut: an empty POST dict is falsy, so a GET
request passes `None` and gets an unbound form.

### Styling inputs in `__init__`

The remainder of `BlogForm.__init__` loops over `self.fields` and appends
Tailwind CSS classes to every widget's `class` attribute (checkboxes get
different classes). Doing this once in the form class keeps templates short and
consistent. Widget attributes set this way end up in the HTML as
`<input class="w-full rounded-lg ...">`.

---

## 4. Validation: three layers

Calling `form.is_valid()` runs validation and fills either `form.cleaned_data`
(on success) or `form.errors` (on failure).

```
Layer 1  Field rules      required, max_length, min_value, EmailField, validators=[...]
Layer 2  clean_<field>()  one field, custom rule, may also normalise the value
Layer 3  clean()          rules involving several fields (e.g. password == confirm)
```

Order: each field is cleaned in turn (layer 1 then its `clean_<field>`), and
only then does `clean()` run. Errors from `clean()` that you raise with
`ValidationError` land in `form.non_field_errors`.

### Layer 2 in the project: `CommentForm.clean_body`

File: `blogs/forms.py`.

```python
class CommentForm(forms.ModelForm):
    class Meta:
        model = Comment
        fields = ["body"]
        labels = {"body": "Add a comment"}
        widgets = {
            "body": forms.Textarea(attrs={
                "rows": 3,
                "maxlength": Comment.MAX_LENGTH,
                "placeholder": "Share your thoughts...",
                ...
            }),
        }

    def clean_body(self):
        body = self.cleaned_data["body"].strip()
        if not body:
            raise forms.ValidationError("Write something before posting.")
        if len(body) > Comment.MAX_LENGTH:
            raise forms.ValidationError(f"Comments are limited to {Comment.MAX_LENGTH} characters.")
        return body
```

The contract of a `clean_<field>` method:

1. Read the value from `self.cleaned_data["<field>"]`.
2. Raise `forms.ValidationError("message")` if it is bad.
3. **Return** the (possibly changed) value. Forgetting `return` makes the field `None`.

Here the method also trims whitespace, so a comment of only spaces is rejected.
Notice the `maxlength` HTML attribute on the widget is a convenience for the
user; `clean_body` is the real guard.

The view that uses it (`blogs/views.py`):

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
```

Two good habits to copy: the form only contains `body` (the user and article
come from the request and URL, not from the client), and an invalid form
returns status **400** while re-rendering the page with the errors.

### Layer 2 again: unique email in `RegisterForm`

File: `accounts/forms.py`.

```python
class RegisterForm(UserCreationForm):
    """Built-in UserCreationForm plus a required, unique email address."""

    email = forms.EmailField(required=True)

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "email")

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data["email"]
        if commit:
            user.save()
        return user
```

Why this is a nice example:

- It **extends** a built-in form (`UserCreationForm`) instead of rewriting it,
  keeping password validation and the password-confirmation check for free.
- `email__iexact` is a case-insensitive lookup, and the value is lowercased so
  `Ann@x.com` and `ann@x.com` are the same account.
- It overrides `save()` using the `commit=False` pattern: let the parent build
  the user, add the extra data, then save.

`ProfileForm.clean_email` uses the same idea for editing, with one difference:
`.exclude(pk=self.instance.user_id)` so users do not clash with themselves.

### Layer 3: `clean()`

This project's own `ImageUploadFormMixin.clean()` (file `config/images.py`)
is the best example of whole-form validation. It runs after every field is
cleaned and can call `self.add_error(field, message)` to attach an error to a
specific field:

```python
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

The standard skeleton of a `clean()` that compares two fields (illustrative):

```python
def clean(self):
    cleaned = super().clean()
    if cleaned.get("password") != cleaned.get("confirm"):
        raise forms.ValidationError("Passwords do not match.")   # goes to non_field_errors
    return cleaned
```

---

## 5. CSRF protection

**Cross-Site Request Forgery**: a malicious page makes your browser send a
POST to a site where you are logged in (your cookies go along automatically).
Django defends with a secret token that only pages served by your site know.

- `django.middleware.csrf.CsrfViewMiddleware` is listed in `MIDDLEWARE` in `config/settings.py`.
- Every HTML form that uses POST must include `{% csrf_token %}`, which renders
  a hidden input. You can see it in `subscribe.html`, `contact.html`,
  `add_blog.html` and the form partial.
- A POST without a valid token gets **403 Forbidden**.
- Do not use `@csrf_exempt` to "fix" a 403. The only legitimate exemption in a
  project like this is a server-to-server webhook (the M-Pesa callback; see
  [integrations.md](integrations.md)).
- The JSON API does not use CSRF tokens. It authenticates with a JWT in the
  `Authorization` header, which browsers never attach on their own. See
  [05-rest-api.md](05-rest-api.md).

---

## 6. Rendering forms

Django offers three levels, from fastest to most flexible.

**Level 1: render everything.** `{{ form.as_p }}` (or `as_div`, `as_table`).
Good for prototypes.

**Level 2: loop over fields** and control the layout yourself.

**Level 3: field by field**, like `add_blog.html` does:

```django
<form method="post" class="space-y-5" novalidate enctype="multipart/form-data">
    {% csrf_token %}
    ...
    <div>
        <label for="{{ form.title.id_for_label }}" class="...">Title</label>
        {{ form.title }}
        {% if form.title.errors %}
            <p class="mt-1.5 text-xs font-medium text-red-600">{{ form.title.errors|striptags }}</p>
        {% endif %}
    </div>
```

Useful attributes of a bound field: `{{ form.title }}` (the input),
`.id_for_label`, `.label`, `.help_text`, `.errors`, `.value`.
`novalidate` turns off the browser's own pop-ups so the server's styled
messages are what the user sees.

### The reusable partial

File: `accounts/templates/accounts/includes/form.html`. Level 2 turned into a
component, used by login, registration, profile and more.

```django
{# Renders a form with labels and inline errors. Usage: {% include 'accounts/includes/form.html' with submit_label='Save' %} #}
<form method="post" class="auth-form space-y-5" novalidate{% if form.is_multipart %} enctype="multipart/form-data"{% endif %}>
    {% csrf_token %}
    {% if next %}<input type="hidden" name="next" value="{{ next }}">{% endif %}

    {% if form.non_field_errors %}
    <div class="rounded-lg border border-red-300 bg-red-50 px-4 py-3 text-sm text-red-700">
        {% for error in form.non_field_errors %}<p>{{ error }}</p>{% endfor %}
    </div>
    {% endif %}

    {% for field in form %}
    <div>
        ...
        {{ field }}
        {% if field.help_text %}<div class="mt-1 text-xs text-slate-500">{{ field.help_text|safe }}</div>{% endif %}
        {% for error in field.errors %}<p class="mt-1.5 text-xs font-medium text-red-600">{{ error }}</p>{% endfor %}
    </div>
    {% endfor %}

    <button type="submit" class="...">
        {{ submit_label|default:"Submit" }}
    </button>
</form>
```

(Class lists and the "Forgot password?" link are trimmed here with `...`.)

Why it is well designed:

- `{% for field in form %}` works for **any** form, so one partial serves all of them.
- `form.is_multipart` is true if the form has a file field, and the partial
  adds `enctype="multipart/form-data"` only then.
- `non_field_errors` shows errors from `clean()` (for example "wrong username
  or password" from `AuthenticationForm`).
- `{% include '...' with submit_label='Save' %}` passes a variable into the partial.

One security note: `help_text|safe` disables HTML escaping. It is fine because
help texts are written by developers (Django's password rules), never by users.

---

## 7. `LoginForm`, `ProfileForm`, `RoleForm`

File: `accounts/forms.py`.

`LoginForm` subclasses Django's `AuthenticationForm` and only changes the label
and the autofocus; the "accept an email too" part lives in the authentication
backend (see [06-authentication.md](06-authentication.md)):

```python
class LoginForm(AuthenticationForm):
    """Login form that accepts a username or an email address."""

    username = forms.CharField(
        label="Username or email",
        widget=forms.TextInput(attrs={"autofocus": True}),
    )
```

`ProfileForm` is a ModelForm for `Profile` that also edits three fields of the
**related** `User` model. It declares `first_name`, `last_name` and `email` as
extra fields, pre-fills them in `__init__` from `self.instance.user`, orders
them with `order_fields`, and writes them back in `save()`:

```python
    def save(self, commit=True):
        profile = super().save(commit=commit)
        user = profile.user
        user.first_name = self.cleaned_data["first_name"]
        user.last_name = self.cleaned_data["last_name"]
        user.email = self.cleaned_data["email"]
        if commit:
            user.save()
        return profile
```

Lesson: a form does not have to match one model one-to-one. Extra fields are
just fields; you decide what to do with them in `save()`.

`OTPForm` is a plain `forms.Form` with a single `code` field (six-digit code
from an authenticator app). `RoleForm` is the smallest possible ModelForm:

```python
class RoleForm(forms.ModelForm):
    """Used by admins to change a user's role."""

    class Meta:
        model = Profile
        fields = ("role",)
```

Its power is in what it **excludes**. A user editing a role cannot sneak in a
change to `bio` or `two_factor_enabled`, because those fields are not in the
form, so extra POST keys are ignored. It is used with no HTML at all by the
`user_role_update` view in `accounts/views.py`, which validates with
`RoleForm(request.POST, instance=target)` and the `role` field's `choices`
reject any value that is not a real role. See [rbac.md](rbac.md).

---

## 8. File uploads

Two rules, both must hold:

1. The HTML form needs `enctype="multipart/form-data"` (otherwise the browser
   sends only the file's name).
2. The view must pass `request.FILES` as the **second** argument.

Miss either and the form behaves as if no file was chosen, with no error.

In this project, images live on Cloudinary through a `CloudinaryField`, which
a stock ModelForm cannot render well. The solution in `config/images.py`:

```python
def image_form_field(label):
    return forms.FileField(
        label=label,
        required=False,
        widget=forms.FileInput(attrs={"accept": ",".join(sorted(ALLOWED_IMAGE_TYPES))}),
        help_text="JPG, PNG, WebP or GIF, up to 5 MB.",
    )
```

and the `ImageUploadFormMixin` shown in section 4, which:

- validates content type and size (the `clean()` above),
- keeps the existing image if the user submits without choosing a new file
  (a bare `FileField` would otherwise clear it),
- adds a "Remove current ..." checkbox when an image already exists.

An uploaded file arrives as an `UploadedFile` with `.name`, `.size`,
`.content_type` and `.read()`. Note that `content_type` is supplied by the
browser, so treat it as a hint, not proof. More on uploads in
[10-engagement-comments-and-uploads.md](10-engagement-comments-and-uploads.md).

---

## 9. `PaymentForm`: a Form with a normalising validator

File: `payments/forms.py`.

```python
class PaymentForm(forms.Form):
    phone = forms.CharField(label='M-Pesa phone number', max_length=20)
    amount = forms.IntegerField(label='Amount (KES)', min_value=1, max_value=150000)

    def clean_phone(self):
        try:
            return normalize_phone(self.cleaned_data['phone'])
        except ValueError as exc:
            raise forms.ValidationError(str(exc))
```

- No model is involved, so this is a plain `Form`.
- `IntegerField(min_value=1, max_value=150000)` rejects `abc`, `0` and `200000`
  and returns a real `int`.
- `clean_phone` translates a domain error into a form error. The helper
  `normalize_phone` (in `payments/mpesa.py`) accepts `0712345678`, `712345678`,
  `+254712345678`, and so on, and always returns `2547XXXXXXXX`. Whatever the
  user typed, `cleaned_data['phone']` holds the one canonical format. This is
  the second job of `clean_<field>`: **normalising**.

The view uses it like this (`payments/views.py`):

```python
form = PaymentForm(request.POST or None)
if request.method == 'POST' and form.is_valid():
    payment = Payment.objects.create(
        user=request.user,
        phone=form.cleaned_data['phone'],
        amount=form.cleaned_data['amount'],
        ...
```

Always read from `cleaned_data`, never from `request.POST`, after validation.
See [integrations.md](integrations.md) for what happens next (the STK Push).

---

## 10. The "before" picture: raw POST handling

Not every view in the project uses a form class. Two of them, written early in
the course, read `request.POST` directly. They work, and they are valuable
examples of what forms save you from.

### Newsletter subscribe (`blogs/views.py`)

This view first looked like this (the "before"):

```python
def subscribe(request):
  if request.method == 'POST':
    email = request.POST['email']
    if Subscriber.objects.filter(email=email).exists():
      messages.error(request, 'You are already subscribed.')
    else:
      subscriber = Subscriber(email=email)
      subscriber.save()
      send_templated_email('Welcome aboard', 'welcome', email)
      messages.success(request, 'Thank you for subscribing!')
      return redirect('subscribe')
  return render(request, 'subscribe.html')
```

It had four real problems, from most to least serious:

| Issue | Consequence |
|---|---|
| `request.POST['email']` | A POST without an `email` key raises `MultiValueDictKeyError`, so the user gets a 500 error instead of a message. |
| No email validation | `type="email"` in the HTML is only a hint; `curl -d email=junk` stores junk. |
| Not normalised | `A@x.com` and `a@x.com` are different subscribers. |
| Uniqueness checked by hand | Two simultaneous requests can both pass `.exists()` and the second `save()` then raises `IntegrityError`. |

Each one is now fixed. The view in the repo today:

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

*What changed and why.*

- **`request.POST.get('email', '')`** returns an empty string for a missing field, so there is no `MultiValueDictKeyError`. Bad input becomes a friendly message, never a 500.
- **`.strip().lower()`** normalises, so ` A@x.com ` and `a@x.com` are one subscriber.
- **`_is_valid_email`** (the same helper the contact view uses, built on Django's `validate_email`) rejects junk even when it bypasses the browser's `type="email"` hint. Rule: the browser's checks are for comfort, the server's checks are for safety.
- **`get_or_create`** replaces "look, then save". It asks the database to find or insert in one step and tells you which happened (`created`). Because `Subscriber.email` is `unique=True`, the database itself enforces uniqueness, so two simultaneous sign-ups can no longer both pass an `.exists()` check and crash on the second `save()`.
- The stray `from django.contrib import messages` that used to sit in the middle of the file now lives with the other imports at the top, where readers expect to find them.

One weakness remains: the form still does not remember what the user typed after an error, and the validation lives in the view. That is what a `ModelForm` improves next.

### The next improvement: the same view as a proper form (illustrative)

```python
# blogs/forms.py (illustrative, not in the repo)
class SubscribeForm(forms.ModelForm):
    class Meta:
        model = Subscriber
        fields = ["email"]

    def clean_email(self):
        return self.cleaned_data["email"].strip().lower()
```

`ModelForm` automatically adds the `unique=True` check from the model
(`Subscriber.email` is declared `unique=True`) and the email format check:

```python
# blogs/views.py (illustrative)
def subscribe(request):
    form = SubscribeForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        subscriber = form.save()
        send_templated_email("Welcome aboard", "welcome", subscriber.email)
        messages.success(request, "Thank you for subscribing!")
        return redirect("subscribe")
    return render(request, "subscribe.html", {"form": form})
```

In the template you would replace the hand-written `<input>` with
`{{ form.email }}` and `{{ form.email.errors }}`. Notice the view shrinks to
five lines of decisions, the error appears next to the field, the typed value is
kept, and every error case is covered by the form instead of hand-written code.

### The contact view

`contact` in `blogs/views.py` reads `name`, `email` and `message` from
`request.POST`, strips them, checks that none are empty, validates the email
with `validate_email` (through the helper `_is_valid_email`), and then sends
two emails. It does the right checks, just by hand and in a view that also
builds the map context. Its weaknesses:

- Validation results are one shared string (`confirmation`), so the page cannot
  show an error beside the exact field, and a failed attempt shows the generic
  message while the inputs come back blank (the template inputs do not use values).
- The view mixes three concerns: validating, sending email, building page context.
- There is no maximum length on `message`, so a visitor can POST megabytes.
- Nothing slows down spammers (see exercise 4 and [12-deployment-and-security.md](12-deployment-and-security.md)).

An improved version (illustrative):

```python
class ContactForm(forms.Form):
    name = forms.CharField(max_length=100)
    email = forms.EmailField()
    message = forms.CharField(max_length=2000, widget=forms.Textarea(attrs={"rows": 5}))

    def clean_name(self):
        return self.cleaned_data["name"].strip()
```

The view then becomes `form = ContactForm(request.POST or None)`, and on
`form.is_valid()` it sends the emails using `form.cleaned_data`. The email
sending itself is covered in [integrations.md](integrations.md).

---

## Try it yourself

All commands run from the project root with your virtual environment active.

**Activate the environment**

| Windows (PowerShell) | macOS / Linux |
|---|---|
| `.venv\Scripts\activate` | `source .venv/bin/activate` |

**1. Explore a form in the Django shell**

```bash
python manage.py shell
```

```python
from blogs.forms import CommentForm
f = CommentForm({"body": "   "})      # bound, with bad data
f.is_valid()                           # False
f.errors                               # {'body': ['This field is required.']}
f = CommentForm({"body": "  Nice post  "})
f.is_valid()                           # True
f.cleaned_data                         # {'body': 'Nice post'}   <- trimmed by clean_body
print(CommentForm())                   # the rendered HTML
```

Why was the first error "This field is required" and not "Write something
before posting"? Because layer 1 (the field's `required`) failed first, and
`clean_body` is skipped when the field itself is invalid.

**2. Test phone normalisation**

```python
from payments.forms import PaymentForm
f = PaymentForm({"phone": "0712 345 678", "amount": "100"})
f.is_valid(), f.cleaned_data          # (True, {'phone': '254712345678', 'amount': 100})
PaymentForm({"phone": "123", "amount": "0"}).errors
```

**3. See CSRF in action**

Start the server (`python manage.py runserver`), then send a POST without a
token:

```bash
curl -i -X POST http://127.0.0.1:8000/subscribe/ -d "email=a@b.com"
```

You should get `403 Forbidden` (CSRF verification failed). Open `/subscribe/`
in the browser with developer tools open and find the hidden
`csrfmiddlewaretoken` input.

**4. Try to break the newsletter view**

Using the browser's Network tab "copy as cURL", or a CSRF-less test client:

```python
# in python manage.py shell
from django.test import Client
c = Client()                     # the test client skips CSRF checks by default
r = c.post("/subscribe/", {})    # no 'email' key
print(r.status_code)             # 200: the page is shown again with an error message
r = c.post("/subscribe/", {"email": "junk"})   # not an email address
```

Both are handled now. To feel what the original bug was, temporarily change
`request.POST.get('email', '')` back to `request.POST['email']` in
`blogs/views.py`, repeat the first call, and watch the `MultiValueDictKeyError`
(the 500 error from section 10). Revert it afterwards.

**5. Try the author restriction**

Log in as a user whose role is `author` (see [rbac.md](rbac.md)), open
`/blogs/add/`, and confirm there is no Author dropdown. Log in as an admin or
editor and it appears.

---

## Common mistakes

| Symptom | Cause | Fix |
|---|---|---|
| `403 CSRF verification failed` on submit | Missing `{% csrf_token %}` inside the `<form>` | Add it right after the opening `<form method="post">` tag |
| Uploaded image is ignored, no error | Missing `enctype="multipart/form-data"` or forgot `request.FILES` | Add both (the partial adds the enctype for you when `form.is_multipart`) |
| Form never shows errors after a failed submit | View builds a **new** unbound form instead of re-rendering the bound one | Pass the same `form` object to `render()` |
| `form.is_valid()` is always `False` on first page load | Passing `request.POST` even on GET (an empty bound form) | `Form(request.POST or None)` or branch on `request.method` |
| Field is `None` after validation | `clean_<field>` has no `return` | End the method with `return value` |
| `KeyError: 'field'` inside `clean()` | Field already failed layer 1, so it is not in `cleaned_data` | Use `cleaned.get("field")` in `clean()` |
| `ValueError: ... could not be created because the data didn't validate` | Called `form.save()` after `is_valid()` returned False | Only save inside `if form.is_valid():` |
| `MultiValueDictKeyError` | `request.POST['x']` with a missing key (the original `subscribe` bug) | Use `request.POST.get('x', '')` as `subscribe` now does, or, better, a form |
| Two sign-ups at once give `IntegrityError` | "Check `.exists()` then `save()`" is not atomic | Use `get_or_create` on the unique column, or catch `IntegrityError` |
| Dropdown not filtered / user can pick anyone | Relying on the template to hide choices | Restrict on the server: change `queryset` or delete the field in `__init__` (see `BlogForm`) |
| Save after `commit=False` forgets many-to-many data | `commit=False` skips `save_m2m()` | Call `form.save_m2m()` after saving the object (not needed here: `Article` has no M2M) |
| `TypeError: __init__() got an unexpected keyword argument 'user'` | Passed `user=` to a form that does not accept it | Add `user=None` to that form's `__init__` signature and pop it before `super().__init__` |

---

## Exercises

1. **Warm-up.** In the shell, build `BlogForm()` and print `form.fields.keys()`.
   Then build `BlogForm(user=some_author_user)` and compare. Explain the
   difference in two sentences. (Hint: `get_role` in `accounts/permissions.py`.)

2. **Add a rule.** In `blogs/forms.py`, add a `clean_title` method to `BlogForm`
   that rejects titles shorter than 5 characters and strips surrounding
   whitespace. Write a test in `blogs/tests.py` that proves both behaviours
   (see [09-testing.md](09-testing.md)).

3. **Cross-field rule.** Add a `clean()` to `BlogForm` that refuses to publish
   (`is_published=True`) an article whose body is under 50 words. Attach the
   error to the `is_published` field with `self.add_error`. Decide when to use
   `raise ValidationError` versus `add_error`.

4. **Replace the raw view.** Create `ContactForm` (section 10), rewrite the
   `contact` view to use it, and update `contact.html` to show per-field errors
   and to keep what the user typed. Make sure the Google Maps context still
   reaches the template. Add a hidden "honeypot" field (named `website`) that
   must stay empty, and reject the submission if a bot fills it.

5. **Proper subscribe.** The hand-written `subscribe` view is now safe; make it
   *clean*. Implement `SubscribeForm` (a `ModelForm`) for the newsletter, keep
   the typed value and show the error next to the field, and keep the race
   condition covered (for example by catching `IntegrityError` around
   `form.save()`). Your tests must still pass the existing `SubscribeTests` in
   `blogs/test_email_maps.py` (missing or bad email gives a normal page, and
   duplicates are detected ignoring case and spaces) plus a GET request.

---

## Recap

- A form is **declare fields, bind data, validate, use `cleaned_data`**.
- `Form` for free-standing input, `ModelForm` when you create or edit a model row.
- Validation layers: field rules, `clean_<field>()` (validate and normalise), `clean()` (cross-field).
- Every POST form needs `{% csrf_token %}`; every file form needs `enctype="multipart/form-data"` plus `request.FILES`.
- Set sensitive values (owner, user, article) on the server, using `commit=False` or by removing the field.
- One shared partial (`accounts/includes/form.html`) can render any form with errors.
- The newsletter and contact views show the cost of skipping forms: more hand-written code. `subscribe` now has the protections (`.get()`, normalising, validation, atomic `get_or_create`) but a `ModelForm` would give them with less code.

## Next

Continue with [05-rest-api.md](05-rest-api.md): the same data, delivered as JSON
to other programs instead of HTML to browsers.
