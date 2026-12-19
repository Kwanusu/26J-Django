# 14 - Deploying: Django on Render, React on Vercel

Guide 12 explained *what* changes in production. This guide is the hands-on
walk-through: put the Django API on **Render**, the React app on **Vercel**,
and connect the two. Follow the steps in order; each one ends with a way to
check it worked.

## What you will learn

- How the two halves of this project are hosted and how they find each other.
- Building and starting Django on Render (`build.sh`, gunicorn, WhiteNoise).
- Building the React app on Vercel (Vite, single-page-app rewrites).
- Which environment variable goes where, and why `VITE_*` values are public.
- Updating Google sign-in and M-Pesa for your live addresses.
- Reading the most common deployment errors.

## Prerequisites

- [12-deployment-and-security.md](12-deployment-and-security.md) (DEBUG, SECRET_KEY, `DATABASE_URL`).
- [13-react-frontend.md](13-react-frontend.md) (CORS, JWT, `VITE_*` variables).
- Your code pushed to a GitHub repository.
- Free accounts on [render.com](https://render.com) and [vercel.com](https://vercel.com) (sign in with GitHub).
- A hosted Postgres database. This project already uses Supabase through
  `DATABASE_URL`; the same database works in production.

## 1. The big picture

```text
 Browser
   |  loads the site                        calls the API (JSON + JWT)
   v                                                |
 Vercel  -- static React files (frontend/)          v
 https://your-app.vercel.app  ------------->  Render -- Django + gunicorn
                                            https://your-api.onrender.com
                                                    |            |
                                                    v            v
                                              Postgres      Cloudinary
                                             (Supabase)    (image uploads)
```

Two different origins means two things must be true:

1. The React app must know **where the API is** (`VITE_API_URL`).
2. The API must **allow the React app's origin** (`FRONTEND_URL`, used for CORS).

Almost every deployment bug in this project is one of those two being wrong.

### Files in the repository that make this work

| File | Purpose |
|------|---------|
| `build.sh` | Render build step: install, `collectstatic`, `migrate` |
| `render.yaml` | Optional Render "Blueprint" describing the service |
| `requirements.txt` | now includes `gunicorn`, the production web server |
| `config/settings.py` | HTTPS settings that switch on when `DEBUG=False` and `SITE_URL` is `https://...` |
| `frontend/vercel.json` | build settings and the rewrite that makes React Router URLs work |

## 2. Before you deploy: a checklist

```bash
git status                       # nothing uncommitted you still need
.venv/Scripts/python.exe manage.py test      # Windows; use python manage.py test elsewhere
cd frontend && npm test && npm run build
```

Never commit `.env`. It is in `.gitignore`; keep it that way. Secrets are typed
into the dashboards below instead.

## 3. Part A - Django on Render

### 3.1 Create the web service

**Option 1 - Blueprint (fastest).** In Render choose **New + > Blueprint**,
pick your repository, and Render reads `render.yaml`. It lists every variable;
the ones marked `sync: false` appear as empty boxes you fill in (section 3.2).

**Option 2 - by hand.** Choose **New + > Web Service**, connect the repo, then:

| Field | Value |
|-------|-------|
| Runtime | Python 3 |
| Root Directory | *(leave empty; `manage.py` is at the repo root)* |
| Build Command | `./build.sh` |
| Start Command | `gunicorn config.wsgi:application --workers 2 --timeout 60` |
| Instance type | Free (fine for learning) |

What `build.sh` does on every deploy:

```bash
pip install -r requirements.txt
python manage.py collectstatic --no-input   # gathers admin/Swagger CSS for WhiteNoise
python manage.py migrate --no-input         # applies new migrations to the database
```

Tell Render the Python version with an environment variable
`PYTHON_VERSION` (for example `3.13.5`). Use a version Render lists as
supported and that your dependencies publish wheels for; if the build fails
installing `psycopg2-binary`, an unsupported Python version is the usual cause.

### 3.2 Environment variables

Open the service, then **Environment**. Add these (names only; get the values
from your local `.env` or the provider dashboards):

| Variable | Value in production |
|----------|--------------------|
| `DEBUG` | `False` |
| `SECRET_KEY` | a **new** long random string (Render can generate one). Never reuse your laptop's |
| `SITE_URL` | your API address, e.g. `https://your-api.onrender.com` (no trailing slash) |
| `FRONTEND_URL` | your Vercel address, e.g. `https://your-app.vercel.app` (comma-separate several) |
| `DATABASE_URL` | the Postgres connection string (Supabase "connection pooling" string works well) |
| `CLOUDINARY_URL` | for image uploads (the server's disk is wiped on every deploy) |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | same Google OAuth client as local |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL` | real SMTP details (with `DEBUG=False` Django uses SMTP) |
| `MPESA_*` | only if you use payments; see section 5 |

Why `SITE_URL` matters: `settings.py` adds its host to `ALLOWED_HOSTS`, builds
absolute links in emails, and (together with `DEBUG=False`) turns on the HTTPS
settings:

```python
if not DEBUG and SITE_USES_HTTPS:
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    CSRF_TRUSTED_ORIGINS = [SITE_URL]
    SECURE_HSTS_SECONDS = ...   # starts at 3600 (one hour); raise it later
```

Render ends HTTPS at its own proxy and forwards plain HTTP to gunicorn.
`SECURE_PROXY_SSL_HEADER` tells Django the visitor really used HTTPS, so
Google sign-in builds `https://` callback addresses and CSRF checks pass on the
admin login.

### 3.3 First deploy and checks

Click **Deploy**. Watch the logs: you should see `collectstatic`, then
`Applying ...` (or "No migrations to apply" if your database is already
migrated), then gunicorn listening. Then visit:

| URL | Expect |
|-----|--------|
| `/api/docs/` | Swagger UI with styling (proves static files work) |
| `/api/redoc/` | ReDoc |
| `/api/articles/` | JSON list of stories |
| `/admin/` | the Django admin login |

Run the built-in audit from your laptop against the production settings:

```bash
DEBUG=False SITE_URL=https://your-api.onrender.com python manage.py check --deploy
```

### 3.4 Creating the first admin

The free tier has no shell. Two easy options:

- **Reuse your database.** If `DATABASE_URL` points at the Supabase database you
  already use, your existing superuser and roles are there already.
- **Create one from your laptop** against the production database:

  ```bash
  # .env on your laptop must contain the production DATABASE_URL, or:
  DATABASE_URL="<production url>" python manage.py createsuperuser
  ```

  Be careful: that command writes to the live database.

## 4. Part B - React on Vercel

### 4.1 Import the project

1. In Vercel choose **Add New > Project** and import the same repository.
2. Set **Root Directory** to `frontend`. This is the most missed step:
   the React app is in a sub-folder.
3. Framework Preset: **Vite** (detected automatically). Build command
   `npm run build`, output directory `dist`. `frontend/vercel.json` already
   states these.

### 4.2 Environment variables

Under **Settings > Environment Variables** add:

| Variable | Value |
|----------|-------|
| `VITE_API_URL` | `https://your-api.onrender.com` (no trailing slash) |
| `VITE_SITE_NAME` | the publication name, e.g. `Sauti` |
| `VITE_GOOGLE_CLIENT_ID` | the Google OAuth **client id** (same one as the backend) |
| `VITE_GOOGLE_MAPS_API_KEY` | Maps JavaScript key, restricted by HTTP referrer to your Vercel domain |

> **Everything starting with `VITE_` is baked into the JavaScript that every
> visitor downloads.** Never put a secret there: no `SECRET_KEY`, no
> `GOOGLE_CLIENT_SECRET`, no database URL, no M-Pesa keys. A client id is fine
> because it is meant to be public; a client *secret* is not.

Vite reads these at **build time**. After changing one you must **redeploy**
(Deployments > the three dots > Redeploy); editing a variable alone changes
nothing on the live site.

### 4.3 Why `vercel.json` has a rewrite

React Router handles URLs like `/stories` and `/profile` in the browser. If a
visitor refreshes on `/profile`, Vercel looks for a file called `profile`,
finds none, and answers 404. The rewrite sends every unknown path to
`index.html` so React Router can take over. Real files (JS, CSS, images) are
still served as files first.

```json
"rewrites": [{ "source": "/(.*)", "destination": "/index.html" }]
```

Deploy, then open your `https://your-app.vercel.app` address.

## 5. Part C - Connect the two halves

### 5.1 CORS

Back on Render, set `FRONTEND_URL` to the exact Vercel origin: scheme and host,
no path, no trailing slash. Then redeploy the API (environment changes restart
the service).

Preview deployments on Vercel get different addresses
(`your-app-git-branch-you.vercel.app`). Add extra origins to the same
variable, separated by commas, if you need to test them.

### 5.2 Google sign-in

In [Google Cloud Console](https://console.cloud.google.com/apis/credentials) open your OAuth client and add:

| Field | Add |
|-------|-----|
| Authorised JavaScript origins | `https://your-app.vercel.app` (React "Continue with Google") |
| Authorised redirect URIs | `https://your-api.onrender.com/accounts/google/login/callback/` (Django's own login pages) |

Google needs a few minutes to apply the change. Keep your `http://localhost`
entries so local development still works. An `Error 400: redirect_uri_mismatch`
means the address in the browser is not in one of those two lists, character
for character.

### 5.3 M-Pesa callback

Safaricom must be able to reach your server. In production the public address
is simply your Render URL; no tunnel is needed:

```text
MPESA_CALLBACK_URL=https://your-api.onrender.com/api/payments/callback/
```

Stay on `MPESA_ENVIRONMENT=sandbox` until Safaricom approves your go-live.

### 5.4 Email

Set the SMTP variables from section 3.2 and test with "Forgot password". If
no mail arrives, read the Render log for the SMTP error.

## 6. The final test

Work through this list on the live addresses:

- [ ] The Vercel home page loads with stories and cover images.
- [ ] Refreshing on `/stories` and `/profile` works (no 404).
- [ ] Register, sign in, sign out in the React app.
- [ ] "Continue with Google" works in the React app and lands on the home page.
- [ ] "My profile" opens the in-app profile page and saves a change.
- [ ] A viewer account sees no Edit / Delete buttons; an author sees them on their own story only.
- [ ] `/admin/` on the API host loads with styling and you can sign in.
- [ ] `/api/docs/` loads with styling.
- [ ] Browser console (F12) shows no red CORS errors.

## 7. Updating the live site

Both platforms redeploy automatically when you push to the connected branch:

```bash
git add -A
git commit -m "describe the change"
git push
```

Render re-runs `build.sh` (so new migrations apply automatically); Vercel
rebuilds the frontend. Watch each dashboard's deployment log.

## 8. Free-tier behaviour to expect

- **Render free services sleep** after about 15 minutes without traffic. The
  first request afterwards can take close to a minute while the service wakes
  up. The React app may look empty or show an error for that first load;
  refresh once. A paid instance removes the sleep.
- **No persistent disk.** Anything written to the server's file system is lost
  on every deploy, which is why uploads go to Cloudinary and data to Postgres.
  Never use SQLite in production.
- **Generated cover pictures** (`/covers/<id>.svg`) are rendered by Django on
  request, so they are the slowest part of a cold start.

## 9. Troubleshooting

| Symptom | Likely cause | Fix |
|---------|--------------|-----|
| Build fails on `psycopg2-binary` | Python version Render does not support | set `PYTHON_VERSION` to a supported one |
| `DisallowedHost` / HTTP 400 on every page | `SITE_URL` missing or wrong host | set `SITE_URL=https://<exact-host>` and redeploy |
| `/api/docs/` or admin has no styling | `collectstatic` did not run, or `DEBUG=True` | check `build.sh` ran; set `DEBUG=False` |
| `Server Error (500)` right away | missing `SECRET_KEY` or `DATABASE_URL` | read the Render log; add the variable |
| Browser: "blocked by CORS policy" | `FRONTEND_URL` differs from the Vercel origin | match scheme + host exactly; redeploy the API |
| React calls `http://localhost:8000` | `VITE_API_URL` not set at build time | add it in Vercel, then **redeploy** |
| 404 when refreshing `/stories` | `vercel.json` rewrite missing or Root Directory not `frontend` | check both |
| Admin login: "CSRF verification failed" | not on HTTPS settings, or `SITE_URL` is `http://` | `SITE_URL` must start with `https://` |
| Google `redirect_uri_mismatch` | origin or redirect URI not registered | section 5.2; wait a few minutes |
| Google button missing on React page | `VITE_GOOGLE_CLIENT_ID` empty at build | set it and redeploy |
| Images disappear after a deploy | uploads written to local disk | configure `CLOUDINARY_URL` |
| First load very slow, then fine | free instance waking up | expected (section 8) |

## 10. Checkpoint exercises

1. Change `VITE_SITE_NAME`, redeploy, and find where the new name appears. Why
   did the change not show up before the redeploy?
2. Set `FRONTEND_URL` to a wrong address, redeploy the API and open the browser
   console. Which error do you get? Fix it again.
3. Run `check --deploy` and fix one warning it reports.
4. Add a new field to a model, create the migration, push, and confirm Render
   applied it without you touching the database by hand.
5. Explain in your own words why a `VITE_` variable is the wrong place for
   `GOOGLE_CLIENT_SECRET`.

## Recap

- Render runs Django with gunicorn; `build.sh` installs, collects static files, migrates.
- Vercel serves the built React files; `vercel.json` keeps client-side URLs alive on refresh.
- `SITE_URL`, `FRONTEND_URL` and `VITE_API_URL` are the three addresses that must agree.
- `VITE_*` is public; secrets live only on the Render side.
- After changing a build-time variable, redeploy.
