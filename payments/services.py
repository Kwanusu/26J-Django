"""Business logic that turns Daraja results into Payment rows (shared by the callback and the status check)."""
from django.db import transaction
from django.utils import timezone
from datetime import datetime

from config.emailing import send_templated_email
from .models import Payment

# ResultCode 0 = paid. 1032 = customer cancelled. Everything else is a failure
# (1 insufficient funds, 1037 phone unreachable/timeout, 2001 wrong PIN, ...).
CANCELLED_CODES = {1032}


def _metadata(item_list):
    """Callback metadata arrives as [{"Name": "Amount", "Value": 1}, ...]; make it a dict."""
    return {item.get('Name'): item.get('Value') for item in item_list or []}


def apply_result(checkout_request_id, result_code, result_desc, metadata_items=None):
    """Record Safaricom's verdict on a Payment. Safe to call more than once (idempotent).

    Returns the Payment, or None if the id is unknown.
    """
    with transaction.atomic():
        payment = Payment.objects.select_for_update().filter(checkout_request_id=checkout_request_id).first()
        if payment is None:
            return None
        if payment.is_final:      # Safaricom retries callbacks; never process one twice
            return payment

        payment.result_code = int(result_code)
        payment.result_desc = (result_desc or '')[:255]
        notify = False

        if payment.result_code == 0:
            meta = _metadata(metadata_items)
            # Defence in depth: the amount we were paid must be the amount we asked for.
            if meta.get('Amount') is not None and int(float(meta['Amount'])) != payment.amount:
                payment.status = Payment.Status.FAILED
                payment.result_desc = f'Amount mismatch: expected {payment.amount}, got {meta["Amount"]}'
            else:
                payment.status = Payment.Status.SUCCESS
                payment.mpesa_receipt = str(meta.get('MpesaReceiptNumber', ''))[:20]
                payment.paid_at = _parse_date(meta.get('TransactionDate')) or timezone.now()
                notify = True
        elif payment.result_code in CANCELLED_CODES:
            payment.status = Payment.Status.CANCELLED
        else:
            payment.status = Payment.Status.FAILED
        payment.save()

    if notify:
        _email_receipt(payment)
    return payment


def _parse_date(value):
    """TransactionDate looks like 20261217103015 (EAT)."""
    try:
        naive = datetime.strptime(str(value), '%Y%m%d%H%M%S')
    except (TypeError, ValueError):
        return None
    return timezone.make_aware(naive)


def _email_receipt(payment):
    if payment.user and payment.user.email:
        send_templated_email(
            'Payment receipt', 'payment_receipt', payment.user.email,
            {'payment': payment, 'name': payment.user.get_short_name() or payment.user.get_username()},
        )
