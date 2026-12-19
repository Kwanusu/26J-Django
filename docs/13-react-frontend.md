# 13. A React front end for your API

Everything so far was a Django site that renders HTML. In this guide you will
build a **separate** React app that reads the same data over the REST API.
This is how most modern products are built: one backend, many clients.

## What you will learn

- How a single-page app (SPA) talks to Django over JSON
- What CORS is and why the browser blocks you until you configure it
- How JWT login, refresh and logout work from JavaScript
- How to design a calm, readable interface with a few CSS tokens

## Prerequisites

Guides [05 (REST API)](05-rest-api.md) and [07 (social login and 2FA)](07-social-login-and-two-factor.md),
plus Node 20 or newer.

## 1. Run both servers

```bash
# terminal 1: the API
python manage.py runserver            # http://localhost:8000

# terminal 2: the React app
cd frontend
npm install
cp .env.example .env.local            # then edit the values
npm run dev                           # http://localhost:5173
```

Two origins, two servers. The browser treats `localhost:5173` and
`localhost:8000` as different **origins** (a different port is enough).

## 2. CORS: letting the browser through

A page from one origin may not read responses from another unless the server
says it is allowed. That rule is enforced by the browser, not by Django, and
the server grants permission with headers. We use `django-cors-headers`:

```python
# config/settings.py
INSTALLED_APPS = [..., 'corsheaders', 'rest_framework', ...]
MIDDLEWARE = ['django.middleware.security.SecurityMiddleware',
              'corsheaders.middleware.CorsMiddleware', ...]   # high up, before CommonMiddleware

FRONTEND_URL = config('FRONTEND_URL', default='http://localhost:5173')
CORS_ALLOWED_ORIGINS = [o.strip().rstrip('/') for o in FRONTEND_URL.split(',') if o.strip()]
```

In production set `FRONTEND_URL=https://reads.example.com` in `.env`
(comma-separate several). Never use `CORS_ALLOW_ALL_ORIGINS = True` on a real site.

Check it yourself:

```bash
curl -i -X OPTIONS http://localhost:8000/api/payments/stk-push/ \
  -H "Origin: http://localhost:5173" \
  -H "Access-Control-Request-Method: POST" \
  -H "Access-Control-Request-Headers: authorization,content-type"
# look for: access-control-allow-origin: http://localhost:5173
```

The request your browser sends first, asking permission, is called a **preflight**.

## 3. Project map

```
frontend/
  index.html            one HTML shell; React fills #root
  vite.config.js        dev server and test settings
  .env.example          VITE_* settings (all public!)
  src/
    main.jsx            fonts, styles, router, auth provider
    App.jsx             the route table
    lib/
      config.js         reads import.meta.env
      api.js            fetch wrapper: tokens, refresh, errors, endpoints
      auth.jsx          AuthProvider and useAuth()
      hooks.js          useAsync(), useTitle()
      format.js         dates, reading time, excerpts, money
    components/         Layout, Stories, Stars, GoogleButton, MapView ...
    pages/              Home, Article, Writers, Login, Write, Support, Visit
    index.css           Tailwind import, @theme (colours, fonts), a few @apply patterns
    styles/tokens.css   the colour palette (light and dark) as CSS variables
    __tests__/          vitest tests
```

## 4. Talking to the API (`lib/api.js`)

All network code lives in one file, so pages never build URLs or headers.

```js
const articles = await api.articles.list(2)        // GET /v1/blogs/?page=2
await api.payments.start('0712345678', 250)        // POST /api/payments/stk-push/
```

It does four jobs:

1. **Adds the token.** `Authorization: Bearer <access>` on every call.
2. **Refreshes quietly.** On a `401` it calls `/api/token/refresh/` once and
   retries. Several requests failing together share *one* refresh, which
   matters because refresh tokens **rotate** (each can be used once).
3. **Turns errors into `ApiError`.** DRF answers `{"phone": ["Enter a valid number"]}`;
   the client exposes `error.message` and `error.fields` so forms can show each message.
4. **Signs the user out** (event `auth:expired`) when the refresh token is rejected.

### Where do the tokens live?

In `localStorage`. That is simple and works across tabs, but any JavaScript on
the page can read it, so a cross-site-scripting (XSS) bug would leak sessions.
React escapes output by default, which is the main defence; keep dependencies
few, never use `dangerouslySetInnerHTML` with user text, and keep access
tokens short-lived. A stricter design keeps the refresh token in an
`HttpOnly` cookie set by Django; that is a good extension exercise.

## 5. The pages and the endpoints they use

| Page | Endpoint(s) |
|------|-------------|
| Home, Article | `GET /v1/blogs/`, `GET /v1/blogs/{id}/`, `GET /v1/authors/` |
| Login, Register | `POST /api/token/`, `POST /api/auth/register/`, `POST /api/auth/google/`, `GET /api/me/` |
| Write / Edit | `POST /v1/blogs/`, `PATCH /v1/blogs/{id}/` |
| Support | `POST /api/payments/stk-push/`, then poll `GET /api/payments/{id}/` |
| Visit | `GET /api/location/` |

The Support page shows a reusable pattern for slow, asynchronous work:
start the job, then **poll** every 3 seconds until the status is no longer
`pending`, and cancel the timer when the component unmounts.

Things the API deliberately does **not** do yet: registration, likes,
ratings and comments. The app shows their counts and links to the Django
site for them. Adding those endpoints is a good exercise.

## 6. Backend changes this guide required

Building a real client exposed two problems, both now fixed and tested:

- **Two-factor bypass.** `POST /api/token/` used to issue tokens even for
  accounts with 2FA enabled. It now answers `403` for them
  (`accounts/api.py`, `TwoFactorAwareTokenObtainPairSerializer`).
- **Email leak.** `GET /v1/authors/` was public and included author emails.
  Emails are now shown only to staff and editors (`AuthorSerializer`).

Lesson: a public API is a new door into your data. Review every field you expose.

## 7. The design system (Tailwind CSS v4)

Styling uses **Tailwind CSS**: you write small utility classes directly on the
elements (`border-t border-rule py-4 text-soft`) instead of naming things and
writing CSS for each name. Vite loads it through the `@tailwindcss/vite` plugin
in `vite.config.js`, and `src/index.css` starts with `@import 'tailwindcss'`.

The palette lives in `styles/tokens.css` as plain CSS variables (with a dark
version under `prefers-color-scheme`). `index.css` maps them to Tailwind names
in an `@theme inline` block, so `bg-paper`, `text-ink`, `border-rule` and
`text-accent` all follow the theme, light or dark. The same block sets the two
fonts: a serif for reading (Newsreader) and a sans for interface labels (IBM Plex Sans).

A handful of patterns used in many places (`.btn`, `.label`, `.field-input`,
`.link`, `.auth-panel`) are defined once in `@layer components` with `@apply`. Everything
else is utilities in the JSX. Rule of thumb: repeat a utility list two or three
times, fine; more than that, extract a React component or an `@apply` class.

Choices worth copying:

- **Contrast and restraint.** One accent colour, thin rules instead of boxes and shadows.
- **Readable measure.** `max-width: 66ch` for article text.
- **Real hierarchy.** A lead story, then rows; a "readers' picks" list computed from ratings.
- **Accessibility.** A skip link, visible focus rings, landmarks, `aria-current` on the active
  link, and `prefers-reduced-motion` respected.

Re-skin the site by editing `tokens.css` (colours) or the `@theme` block (fonts).

## 8. Tests and build

```bash
cd frontend
npm test          # vitest: formatting, API client (refresh, errors), pages, admin access
npm run build     # production bundle in frontend/dist
```

The tests mock `fetch`, so they need no running backend.

## 8b. Sign in and sign up pages

`/login` and `/register` are full-screen, split-layout pages (no masthead): the
form card on the left, a brand panel on the right with three feature cards and
two live numbers (stories and writers) read from the public API. On phones the
panel is hidden and the form fills the screen.

What to notice:

- **`AuthShell.jsx`** holds the layout once; `Login.jsx` and `Register.jsx` only supply fields.
- **`Field.jsx`** is a reusable input: label, leading icon, per-field error from the API,
  and a show/hide toggle for passwords (`aria-pressed`, labelled button).
- **"Keep me signed in"** decides where the tokens live: `localStorage` (survives closing the
  browser) or `sessionStorage` (gone when the tab closes). See `tokens` in `lib/api.js`.
- **`POST /api/auth/register/`** (`accounts/api.py`) creates a `viewer`, validates the password
  with Django's own validators, rejects duplicate usernames and emails case-insensitively, and is
  rate-limited (`DEFAULT_THROTTLE_RATES['register']`, 20 per hour per IP; `429` beyond that).
  It returns a JWT pair, so the new user is signed in at once.
- **Forgot password** links to the website's reset page; two-factor accounts are sent to the website too.

## 8c. Cover pictures for every story

Most seeded articles have no uploaded photo, and a feed of text-only rows looks flat.
Rather than leave gaps, the backend draws a cover for any article without a photo
(`blogs/covers.py`):

- It is a **pure function of the title**: the same story always gets the same SVG,
  nothing is stored, and no upload is needed. A hash of the title picks one of six
  warm palettes and one of four compositions (sun, arches, dots, waves).
- `GET /covers/<id>.svg` serves it with a one-day cache header.
- `Article.cover_url` returns the Cloudinary photo if there is one, otherwise the SVG URL.
  The API exposes it as `cover_url` (absolute, never null). The Django templates and the
  React app both show it, so the two sites match.

When an author later uploads a real photo, it replaces the generated cover automatically.

## 8d. The Django site's own login and register pages

`accounts/templates/registration/` has the same split layout (`split_base.html`), built with the
Tailwind CDN and the same colour tokens as the React app, including the dark theme. Notes:

- Django renders each `<input>`; the page's CSS styles whatever widget comes out (`.sf input`).
- "Keep me signed in" is a plain checkbox. When unticked, `LoginView` calls
  `request.session.set_expiry(0)`, so the session ends when the browser closes.
- The whole Django site's accent comes from one block in `base.html` that remaps Tailwind's
  `indigo-*` classes to the brand orange.

## 9. The admin dashboard

Administrators manage the platform from `/admin` in the React app. It is a
second client of the same idea: a JSON API for staff, and a UI over it.

### The API (`console/api.py`, mounted at `/api/console/`)

| Endpoint | Purpose |
|----------|---------|
| `GET stats/` | headline numbers, role split, M-Pesa totals, failed logins |
| `GET users/` `PATCH users/{id}/` | search and filter; change role, activate or deactivate |
| `GET articles/`, `POST articles/{id}/toggle-publish/`, `DELETE articles/{id}/` | all articles, drafts included |
| `GET comments/`, `DELETE comments/{id}/` | moderation |
| `GET subscribers/`, `GET subscribers/export/`, `DELETE subscribers/{id}/` | audience and CSV export |
| `GET payments/` | M-Pesa payments (read only) |
| `GET activity/` | the audit log |

Plus `GET /api/me/`, which tells any signed-in client its role.

Every view uses one permission class, `IsPlatformAdmin`, built on the same
`user_has_role` helper as the website. Editors and authors get `403`.
The safety rules from the server-rendered console are kept: you cannot change
your own role or status, and superusers can only be changed in the Django admin.
Role changes go through `Profile.save()`, so the signal still syncs groups and writes the audit entry.

> **Security rule:** hiding a link in React is a courtesy, not protection.
> The API check is the real lock. The tests prove every endpoint answers
> `401` to visitors and `403` to non-admins.

### The UI (`frontend/src/admin/`)

- `AdminLayout.jsx` is the gate: sign-in prompt, a 403 page, or the section menu.
- `ListPage.jsx` is one table component driven by config (`resource`, `filters`,
  `columns`). Search, filters and page number live in the URL, so a filtered view can be bookmarked.
- `pages.jsx` defines each section in a few lines. Adding a section means writing one config object.
- `Overview.jsx` shows the numbers; its bars are plain `div` widths, no chart library.

Try it: create an admin (`python manage.py createsuperuser`, or set a user's
role to Admin in the Django admin), sign in at the React app, and look for the
**Admin** link in the masthead.

## Try it yourself

1. Sign in as a normal user, open **Write**, and publish a story. Find it on the home page.
2. Switch your account to the Viewer role and try again. What status and message do you see?
3. Change `--accent` in `styles/tokens.css` and watch the whole site change.
4. Stop Django and reload the home page: what does the user see?

## Common mistakes

| Symptom | Cause |
|---------|-------|
| "blocked by CORS policy" in the console | `FRONTEND_URL` does not match the exact origin (scheme, host, port) |
| Login works but every call is `401` | Using `Token` instead of `Bearer`, or an expired access token with no refresh |
| Env change has no effect | Vite reads `.env` only at start-up; restart `npm run dev` |
| Secrets in the bundle | Anything in `VITE_*` is public. Never put a secret there |

## Exercises

1. Add `POST /v1/blogs/{id}/like/` to Django and a Like button to the article page.
2. Add a registration endpoint and page, so new readers need not leave the app.
3. Move the refresh token into an `HttpOnly` cookie.
4. Deploy: build the app, host `dist/` on any static host, set `FRONTEND_URL` on the server.

## Recap

A React client is just another consumer of your API. Django must allow its
origin (CORS), the client must manage tokens carefully, and a public API
needs the same privacy review as any page.

## 10. The home page and the stories archive

The React app now mirrors the polish of the Django site:

- `/` is a real landing page (`pages/Home.jsx`): hero with live story and writer counts, a featured story, six latest story cards, a "Why" section, a writers strip and a call to action. It makes the same two API calls as before (first page of articles, authors list).
- `/stories` (`pages/Stories.jsx`) is the full paged archive as a card grid.
- `components/StoryCard.jsx` holds `StoryCard`, `FeaturedCard` and `CardsSkeleton`; `components/Avatar.jsx` draws a tinted initial for each author.
- The navbar (`components/Layout.jsx`) is sticky, has a user menu and a mobile menu, and the footer has four link columns, in the same arrangement as the Django `navbar.html`.
- The home page lays out its own full-width sections; every other page sits in the standard column (`Layout` checks the route).

## 11. "My profile" stays inside the React app

The React app signs you in with JWTs, while the Django website signs you in with a session cookie. They are two separate logins, so a link from React to a Django page that needs a login (the old `/accounts/profile/`) sends you to Django's sign-in page, and signing in there returns you to Django, not to React.

The fix is to keep React users in React: `/profile` (`pages/Profile.jsx`) reads and updates your details through `GET`/`PATCH /api/profile/`. As a rule, never link from the React app to a Django page that requires login.

