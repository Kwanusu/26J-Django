"""One helper for every email the site sends.

Each email is rendered from two templates that share a name:

    templates/emails/<name>.txt    plain-text part (always sent)
    templates/emails/<name>.html   HTML part (shown by modern mail clients)

Sending both (a "multipart/alternative" message) is the standard practice: clients
that can't show HTML fall back to the text, and spam filters trust it more.
"""
import logging

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string

logger = logging.getLogger(__name__)


def send_templated_email(subject, template, to, context=None, reply_to=None):
    """Render `emails/<template>.txt|html` and send it. Returns True if it was sent.

    Failures are logged, never raised: a mail-server hiccup must not turn a
    successful sign-up or payment into a 500 page.
    """
    if isinstance(to, str):
        to = [to]
    context = {
        'site_name': settings.SITE_NAME,
        'site_url': settings.SITE_URL,
        **(context or {}),
    }
    message = EmailMultiAlternatives(
        subject=f'[{settings.SITE_NAME}] {subject}',
        body=render_to_string(f'emails/{template}.txt', context),
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=to,
        reply_to=reply_to,
    )
    message.attach_alternative(render_to_string(f'emails/{template}.html', context), 'text/html')
    try:
        return message.send() > 0
    except Exception:   # SMTP down, bad credentials, DNS failure...
        logger.exception('Could not send %r email to %s', template, to)
        return False
