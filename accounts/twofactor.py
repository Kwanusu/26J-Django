"""Helpers for time-based one-time passwords (TOTP, RFC 6238).

Works with any authenticator app (Google Authenticator, Authy, 1Password...).
"""
import io

import pyotp
from django.conf import settings
import qrcode
import qrcode.image.svg



def new_secret():
    return pyotp.random_base32()


def provisioning_uri(secret, username):
    return pyotp.TOTP(secret).provisioning_uri(name=username, issuer_name=settings.SITE_NAME)


def qr_svg(uri):
    """Return the otpauth URI as an inline SVG QR code (no Pillow needed)."""
    image = qrcode.make(uri, image_factory=qrcode.image.svg.SvgPathImage, box_size=8)
    buffer = io.BytesIO()
    image.save(buffer)
    return buffer.getvalue().decode()


def verify_code(secret, code):
    """Accept the current code plus/minus one 30s step to tolerate clock drift."""
    code = (code or "").strip().replace(" ", "")
    return bool(secret) and code.isdigit() and pyotp.TOTP(secret).verify(code, valid_window=1)
