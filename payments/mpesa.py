"""Thin client for Safaricom's Daraja API (Lipa na M-Pesa Online / STK Push).

The whole integration is three HTTP calls, all JSON over HTTPS:

1. GET  /oauth/v1/generate        -> short-lived access token (Basic auth with key:secret)
2. POST /mpesa/stkpush/v1/processrequest -> pops the PIN prompt on the customer's phone
3. POST /mpesa/stkpushquery/v1/query     -> asks Safaricom "what happened to that request?"

The *result* of step 2 arrives later, asynchronously, as a POST to our callback URL
(see payments.views.mpesa_callback).
"""
import base64
import logging
import re
import time

import requests
from django.conf import settings
from django.utils import timezone

logger = logging.getLogger(__name__)

TIMEOUT = 30   # seconds; never call an external API without a timeout


class MpesaError(Exception):
    """Raised for any failure talking to Daraja; the message is safe to show a user."""


def normalize_phone(raw):
    """Return the phone in Daraja's format 2547XXXXXXXX (or 2541XXXXXXXX), else raise ValueError.

    Accepts 0712345678, 712345678, +254712345678 and 254712345678, with spaces/dashes.
    """
    digits = re.sub(r'[\s\-()]', '', str(raw))
    if digits.startswith('+'):
        digits = digits[1:]
    if digits.startswith('0'):
        digits = '254' + digits[1:]
    elif digits[:1] in ('7', '1') and len(digits) == 9:
        digits = '254' + digits
    if not re.fullmatch(r'254[17]\d{8}', digits):
        raise ValueError('Enter a valid Safaricom number such as 0712345678.')
    return digits


def build_password(shortcode, passkey, timestamp):
    """Password = base64(Shortcode + Passkey + Timestamp). Safaricom recomputes it to verify us."""
    return base64.b64encode(f'{shortcode}{passkey}{timestamp}'.encode()).decode()


def callback_url():
    """Our public callback URL with the shared secret attached as ?token=..."""
    url = settings.MPESA_CALLBACK_URL
    if not url:
        raise MpesaError('MPESA_CALLBACK_URL is not configured.')
    sep = '&' if '?' in url else '?'
    return f'{url}{sep}token={settings.MPESA_CALLBACK_SECRET}' if settings.MPESA_CALLBACK_SECRET else url


_token = {'value': None, 'expires': 0.0}


def get_access_token():
    """Fetch (and cache for ~55 min) the OAuth token. Daraja tokens last one hour."""
    if _token['value'] and time.time() < _token['expires']:
        return _token['value']
    if not (settings.MPESA_CONSUMER_KEY and settings.MPESA_CONSUMER_SECRET):
        raise MpesaError('M-Pesa consumer key/secret are not configured.')
    try:
        response = requests.get(
            f'{settings.MPESA_BASE_URL}/oauth/v1/generate',
            params={'grant_type': 'client_credentials'},
            auth=(settings.MPESA_CONSUMER_KEY, settings.MPESA_CONSUMER_SECRET),
            timeout=TIMEOUT,
        )
        response.raise_for_status()
        token = response.json()['access_token']
    except (requests.RequestException, KeyError, ValueError) as exc:
        logger.exception('Daraja token request failed')
        raise MpesaError('Could not authenticate with M-Pesa. Please try again.') from exc
    _token.update(value=token, expires=time.time() + 55 * 60)
    return token


def _post(path, payload):
    try:
        response = requests.post(
            f'{settings.MPESA_BASE_URL}{path}',
            json=payload,
            headers={'Authorization': f'Bearer {get_access_token()}'},
            timeout=TIMEOUT,
        )
        data = response.json()
    except (requests.RequestException, ValueError) as exc:
        logger.exception('Daraja request to %s failed', path)
        raise MpesaError('Could not reach M-Pesa. Please try again.') from exc
    if response.status_code == 401:
        _token['value'] = None   # token expired early; next call fetches a fresh one
    return response, data


def _timestamp():
    return timezone.localtime().strftime('%Y%m%d%H%M%S')


def stk_push(phone, amount, account_reference, description):
    """Ask Safaricom to prompt `phone` for `amount` KES. Returns the response dict.

    A ResponseCode of "0" only means the *prompt was sent*. Whether the customer
    paid is reported later to the callback URL.
    """
    timestamp = _timestamp()
    response, data = _post('/mpesa/stkpush/v1/processrequest', {
        'BusinessShortCode': settings.MPESA_SHORTCODE,
        'Password': build_password(settings.MPESA_SHORTCODE, settings.MPESA_PASSKEY, timestamp),
        'Timestamp': timestamp,
        'TransactionType': 'CustomerPayBillOnline',
        'Amount': int(amount),
        'PartyA': phone,                      # who pays
        'PartyB': settings.MPESA_SHORTCODE,   # who receives
        'PhoneNumber': phone,                 # which phone gets the prompt
        'CallBackURL': callback_url(),
        'AccountReference': account_reference[:12],
        'TransactionDesc': description[:13],
    })
    if data.get('ResponseCode') != '0':
        logger.warning('STK push rejected: %s', data)
        raise MpesaError(data.get('errorMessage') or data.get('ResponseDescription') or 'M-Pesa rejected the request.')
    return data


def stk_query(checkout_request_id):
    """Ask Safaricom for the outcome of an earlier push. Returns the response dict.

    Useful when the callback never arrives (e.g. your laptop isn't reachable from the internet).
    Raises MpesaError while Safaricom is still processing the request.
    """
    timestamp = _timestamp()
    response, data = _post('/mpesa/stkpushquery/v1/query', {
        'BusinessShortCode': settings.MPESA_SHORTCODE,
        'Password': build_password(settings.MPESA_SHORTCODE, settings.MPESA_PASSKEY, timestamp),
        'Timestamp': timestamp,
        'CheckoutRequestID': checkout_request_id,
    })
    if 'ResultCode' not in data:    # e.g. "The transaction is being processed"
        raise MpesaError(data.get('errorMessage') or 'Transaction is still being processed.')
    return data
