# Integrating third-party services: Email, M-Pesa and Google Maps

**The big idea:** a web app rarely does everything itself. It *talks to other
services over the network*. Every integration in this lesson follows the same
five steps:

1. **Get credentials** from the provider (key, secret, password).
2. **Keep them in `.env`**, never in code or git, and read them in `settings.py`.
3. **Wrap the provider in one small module** (`emailing.py`, `mpesa.py`) so the rest of the app never sees HTTP/SMTP details.
4. **Call it from a view** and handle failure: networks fail, so never let a provider outage crash your page.
5. **Test with the provider mocked**, so tests are fast, free and offline.

| Service | Direction | Protocol | Code |
|---------|-----------|----------|------|
| Email (SMTP) | we send out | SMTP | `config/emailing.py` |
| M-Pesa (Daraja) | we call them **and they call us back** | HTTPS + JSON | `payments/` |
| Google Maps | the **visitor's browser** calls Google | JavaScript API | `blogs/templates/contact.html` |

---

## 0. Configuration: `.env` → `settings.py`

`python-decouple` reads `.env`; `settings.py` turns it into Python values.

```python
EMAIL_HOST = config('EMAIL_HOST', default='localhost')
EMAIL_PORT = config('EMAIL_PORT', default=587, cast=int)     # .env values are strings: cast!
MPESA_BASE_URL = 'https://api.safaricom.co.ke' if MPESA_ENVIRONMENT == 'production' \
                 else 'https://sandbox.safaricom.co.ke'
```

Rules to teach:

* `.env` is in `.gitignore`. If a secret is ever pasted in a chat, screenshot or commit, **rotate it** (generate a new one).
* `default=` makes a variable optional so the app still starts without it (the Maps feature simply shows a hint).
* Restart `runserver` after editing `.env`; it is only read at startup.

All variables used here:

| Variable | Used for |
|----------|----------|
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USE_TLS`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` | SMTP login |
| `DEFAULT_FROM_EMAIL`, `SERVER_EMAIL` | the "From" address |
| `CONTACT_RECIPIENT` *(optional)* | who receives contact-form messages (defaults to `EMAIL_HOST_USER`) |
| `GOOGLE_MAPS_API_KEY` | the map |
| `OFFICE_NAME`, `OFFICE_ADDRESS`, `OFFICE_LAT`, `OFFICE_LNG` *(optional)* | the map pin (defaults: Nairobi) |
| `MPESA_ENVIRONMENT` | `sandbox` or `production` |
| `MPESA_CONSUMER_KEY`, `MPESA_CONSUMER_SECRET` | Daraja app credentials |
| `MPESA_SHORTCODE`, `MPESA_PASSKEY` | the paybill/till and its STK passkey |
| `MPESA_CALLBACK_URL` | public URL Safaricom posts the result to |
| `MPESA_CALLBACK_SECRET` | shared secret that proves the callback is genuine |

> `DARAJA_CALLBACK_URL` in `.env` is an unused placeholder; the code reads `MPESA_CALLBACK_URL`.

---

## 1. Sending email

### How email works (30-second version)

Django doesn't deliver mail itself. It hands the message to an **SMTP server**
(here Gmail's `smtp.gmail.com:587`), which delivers it. Port 587 + TLS means the
connection is encrypted before the password is sent.

```
view ──send()──▶ Django EmailBackend ──SMTP/TLS──▶ smtp.gmail.com ──▶ recipient's inbox
```

### Gmail setup

Gmail will **not** accept your normal password. Turn on 2-Step Verification, then
create an **App Password** (Google Account → Security → App passwords) and put
that 16-character value in `EMAIL_HOST_PASSWORD`.

### Development vs production backend

`settings.py` chooses the backend from `DEBUG`:

* `DEBUG=True` → `console.EmailBackend`: the email is **printed in the terminal**, nothing is sent. Safe for practice.
* `DEBUG=False` → `smtp.EmailBackend`: really sends.
* To send real mail while developing, add `EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend` to `.env`.

### The helper: `config/emailing.py`

```python
send_templated_email('Welcome aboard', 'welcome', 'reader@example.com')
```

It renders **two templates** (`emails/welcome.txt` and `emails/welcome.html`) and
sends them as one *multipart* message: mail clients show the HTML, and fall back
to the text. Key points for students:

* `EmailMultiAlternatives` = text body + `attach_alternative(html, 'text/html')`.
* HTML emails use **inline styles and tables**; mail clients ignore most CSS.
* Django auto-escapes template variables, so a visitor can't inject HTML into our email.
* `try/except` around `send()`: if Gmail is down the user still sees a success page for their *sign-up*; the failure is logged.
* A `\n` in a header (e.g. the subject) is rejected: this blocks **header injection** (a visitor adding `Bcc:` lines). There is a test for it.

### Where it is used

| Trigger | Template | Code |
|---------|----------|------|
| Visitor subscribes to the newsletter | `emails/welcome.*` | `blogs/views.py: subscribe` |
| Visitor submits the contact form | `emails/contact_message.*` (to owner, with `Reply-To` = visitor) and `emails/contact_ack.*` (to visitor) | `blogs/views.py: contact` |
| M-Pesa payment succeeds | `emails/payment_receipt.*` | `payments/services.py` |
| New article published (already existed) | plain text | `blogs/signals.py` |

### Try it

1. Run the server and open `/subscribe/`; submit an address.
2. With `DEBUG=True` read the email in the terminal. Switch to the SMTP backend to receive it for real.

---

## 2. M-Pesa payments (Daraja STK Push)

### What is STK Push?

The customer never types a paybill number. Our server asks Safaricom to pop a
**PIN prompt on the customer's phone**. The customer enters their PIN; Safaricom
moves the money and tells us the result.

### The key concept: it is asynchronous

Our request to Safaricom returns in about a second saying only *"prompt sent"*.
The customer might take 30 seconds to enter a PIN, or never. So the **real
result arrives later as a separate HTTP request that Safaricom makes to us**: the *callback*.

```
 Browser            Our Django server                 Safaricom (Daraja)           Customer's phone
    │  POST /payments/pay/  │                                │                           │
    │──────────────────────▶│  1. GET  /oauth/v1/generate    │                           │
    │                       │───────────────────────────────▶│  (access token)           │
    │                       │  2. POST /stkpush/…/processrequest                         │
    │                       │───────────────────────────────▶│  "Enter PIN" prompt ─────▶│
    │                       │◀─ CheckoutRequestID, Code "0" ─│                           │
    │  redirect to status   │  (save Payment: PENDING)       │                           │
    │◀──────────────────────│                                │                           │
    │  poll /status/ every 3s                                │      customer enters PIN  │
    │──────────────────────▶│                                │◀──────────────────────────│
    │   {"status":"pending"}│  3. POST /api/payments/callback/ (result)                  │
    │◀──────────────────────│◀───────────────────────────────│                           │
    │                       │  Payment → SUCCESS, email receipt                          │
    │  poll → "success" ✔   │                                                            │
```

### Step 1: Daraja setup (one-time)

1. Create an account at <https://developer.safaricom.co.ke> and create an **app** with the *Lipa na M-Pesa Sandbox* product.
2. Copy its **Consumer Key** and **Consumer Secret** → `.env`.
3. Sandbox test credentials: shortcode **174379** and the public sandbox passkey shown in Daraja's *Lipa na M-Pesa Online simulator* page → `MPESA_PASSKEY`.
4. Going live later: change `MPESA_ENVIRONMENT=production` and use your own shortcode, passkey and live app keys.

### Step 2: a public callback URL

Safaricom's servers must reach your callback, and `localhost` is invisible from
the internet. Use **ngrok** during development:

```
ngrok http 8000
```

Copy the `https://….ngrok-free.dev` address and set

```
MPESA_CALLBACK_URL=https://<your-subdomain>.ngrok-free.dev/api/payments/callback/
```

`settings.py` automatically adds the hosts of `SITE_URL` and `MPESA_CALLBACK_URL` to `ALLOWED_HOSTS`; without that Django answers the callback with 400 (*DisallowedHost*).
*(No ngrok? The status page falls back to asking Safaricom directly after 20 s; see "Status query" below.)*

### Step 3: the code, file by file

| File | Responsibility |
|------|----------------|
| `payments/models.py` | `Payment` table: who, how much, status, receipt, Safaricom ids |
| `payments/mpesa.py` | **only** place that talks HTTP to Daraja: token, STK push, status query, phone formatting |
| `payments/services.py` | `apply_result()`: turns a result into a Payment update (used by callback *and* status query) |
| `payments/views.py` | `pay` (form), `status_page`, `status_api` (JSON), `mpesa_callback` |
| `payments/templates/payments/status.html` | JavaScript that polls the status endpoint |

#### a) Access token (`mpesa.get_access_token`)

`GET /oauth/v1/generate?grant_type=client_credentials` with **HTTP Basic auth**
(`consumer_key:consumer_secret`). The response contains an `access_token`, valid
one hour; we cache it so we don't fetch one per payment. Every later call sends
`Authorization: Bearer <token>`.

#### b) Phone number (`mpesa.normalize_phone`)

Daraja wants `2547XXXXXXXX`: no `+`, no leading `0`. Users type `0712 345 678`,
so we normalise and validate **on the server**.

#### c) The STK push (`mpesa.stk_push`)

| Field | Meaning |
|-------|---------|
| `BusinessShortCode` / `PartyB` | who receives the money |
| `Password` | `base64(Shortcode + Passkey + Timestamp)`; Safaricom recomputes it to check we hold the passkey |
| `Timestamp` | `YYYYMMDDHHmmss`, must match the one inside the password |
| `TransactionType` | `CustomerPayBillOnline` (paybill). Tills use `CustomerBuyGoodsOnline` |
| `Amount` | whole shillings only |
| `PartyA` / `PhoneNumber` | the payer, the phone that gets the prompt |
| `CallBackURL` | where the result goes |
| `AccountReference`, `TransactionDesc` | shown on the prompt/statement (max 12 / 13 characters) |

The reply contains `CheckoutRequestID`, **the id that ties everything together**.
We save it on the `Payment` row. `ResponseCode "0"` means only *"prompt sent"*, **not** "paid".

#### d) The callback (`views.mpesa_callback`)

Safaricom POSTs JSON like:

```json
{"Body": {"stkCallback": {
  "MerchantRequestID": "…", "CheckoutRequestID": "ws_CO_…",
  "ResultCode": 0, "ResultDesc": "The service request is processed successfully.",
  "CallbackMetadata": {"Item": [
     {"Name": "Amount", "Value": 50},
     {"Name": "MpesaReceiptNumber", "Value": "QGR7ABC123"},
     {"Name": "TransactionDate", "Value": 20261217103015},
     {"Name": "PhoneNumber", "Value": 254712345678}]}}}}
```

| `ResultCode` | Meaning | Our status |
|--------------|---------|-----------|
| `0` | paid | `success` |
| `1032` | customer cancelled | `cancelled` |
| `1` | insufficient funds | `failed` |
| `2001` | wrong PIN | `failed` |
| `1037` | phone unreachable / prompt timed out | `failed` |

Things the callback view does that students should copy:

* **`@csrf_exempt`**: Safaricom has no CSRF cookie. Because CSRF protection is off here, we need a different proof of identity, so:
* **Secret token**: we send `…/callback/?token=<MPESA_CALLBACK_SECRET>` to Safaricom and reject callbacks without it (`hmac.compare_digest` = constant-time comparison). Anyone who guesses the URL otherwise could fake "payment received".
* **Always answer `{"ResultCode": 0, "ResultDesc": "Accepted"}`** (even for junk), or Safaricom keeps retrying.
* **Idempotent**: `apply_result` ignores a payment that is already final, and locks the row (`select_for_update`) so two simultaneous retries can't both send a receipt.
* **Verify the amount** matches what we asked for.
* **Never trust the browser**: the status page only *reads* what the callback wrote. The user can't mark themselves as paid.

#### e) Status polling (`status_page` + `status_api`)

The waiting page runs `fetch('/payments/<id>/status/')` every 3 seconds until
`final` is true. The endpoint is restricted to the payment's owner
(`get_object_or_404(..., user=request.user)`).

**Status query:** if 20 s pass with no callback, `status_api` calls Daraja's
`/stkpushquery/v1/query` itself, and feeds the answer to the same `apply_result`.
That makes the flow robust to lost callbacks.

### Try it (sandbox)

1. Fill `.env` (key, secret, passkey, callback URL), run `ngrok http 8000`, restart the server.
2. Log in → **Support** in the navbar → enter a number and amount.
3. In the sandbox the prompt does not reach a real phone: finish it in Daraja's **Simulator** (*Test credentials → STK push*), or rely on the sandbox auto-callback.
4. Watch: terminal logs, the status page flipping to ✔, the receipt email, and the row in `/admin/` → Payments.

### Common problems

| Symptom | Cause |
|---------|-------|
| "Could not authenticate with M-Pesa" | wrong consumer key/secret, or key/secret from a different app |
| Prompt never arrives, callback never fires | `MPESA_CALLBACK_URL` not public/HTTPS, or ngrok restarted (new URL!) |
| Callback returns 400 | host not in `ALLOWED_HOSTS` (restart the server after changing `.env`) |
| Callback returns 404 | `?token=` missing or `MPESA_CALLBACK_SECRET` mismatch |
| "Bad Request - Invalid PhoneNumber" | number not in `2547XXXXXXXX` form |
| Works in sandbox, fails in production | still using sandbox shortcode/passkey/keys |

---

## 3. Google Maps

### What is different here

Email and M-Pesa are **server → provider**. Maps is **browser → Google**: our
page loads Google's JavaScript, which draws the map in the visitor's browser.
Django's job is only to supply the key and the location.

```
Django view ──(key, lat, lng)──▶ contact.html ──▶ visitor's browser ──loads──▶ maps.googleapis.com
```

### Setup

1. [Google Cloud Console](https://console.cloud.google.com) → create a project and **enable billing** (Maps has a generous free tier but requires it).
2. *APIs & Services → Library* → enable **Maps JavaScript API**.
3. *Credentials → Create credentials → API key* → put it in `GOOGLE_MAPS_API_KEY`.
4. **Restrict the key** (*Application restrictions → Websites*): add `http://localhost:8000/*` and your real domain. The key is visible in page source by design, so restriction is what stops others using your quota.

### The code

* `blogs/views.py: contact` passes `maps_api_key` and `office` (`name`, `address`, `lat`, `lng`, all from `.env`/settings) to the template.
* `contact.html`:
  1. `{{ office|json_script:"office-data" }}` hands the Python dict to JavaScript safely. **Never** paste Python values straight into a `<script>`.
  2. Google's *bootstrap loader* defines `google.maps.importLibrary`, which loads libraries lazily (`maps`, `marker`).
  3. `new Map(element, {center, zoom, mapId})` draws the map in `<div id="map">`.
  4. `AdvancedMarkerElement` drops the pin (needs a `mapId`; `DEMO_MAP_ID` works for learning).
  5. A **Get directions** link uses the URL API (`/maps/dir/?api=1&destination=lat,lng`), which needs no key at all.
* No key set → the page shows a hint instead of a broken grey box.

### Finding your coordinates

Right-click your place in Google Maps and click the numbers at the top of the menu (e.g. `-1.2921, 36.8219`) → `OFFICE_LAT` / `OFFICE_LNG`.

### Common problems

| Symptom | Cause |
|---------|-------|
| Grey map with "For development purposes only" | billing not enabled |
| `ApiNotActivatedMapError` (browser console) | Maps JavaScript API not enabled |
| `RefererNotAllowedMapError` | the key's website restriction doesn't include the URL you are on |
| Map shows but no pin | no `mapId` (required by `AdvancedMarkerElement`) |

---

## Testing

```
python manage.py test payments blogs.test_email_maps
```

* Django swaps the email backend for an in-memory **outbox** in tests: assert on `mail.outbox`, nothing is sent.
* `mock.patch('payments.mpesa.requests')` replaces the network, so we test the payload we *would* send and feed in sample callbacks.
* We test the unhappy paths too: cancelled payment, wrong amount, forged callback, duplicate callback, header injection.

## Exercises

1. Add a "Support this author" button on the article page: pass `article` to the payment and show it on the receipt.
2. Send the owner an email when a payment fails.
3. Show a map marker per author (geocode addresses with the Geocoding API from the **server**, with a separate unrestricted-by-referrer key).
4. Add a "My payments" page listing the user's `Payment` rows.
