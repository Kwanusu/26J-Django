"""Business logic that turns Daraja results into Payment rows (shared by the callback and the status check)."""
from datetime import datetime, timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from config.emailing import send_templated_email
from . import mpesa
from .models import Payment

QUERY_AFTER = timedelta(seconds=20)   # ask Daraja directly if no callback by then

# ResultCode 0 = paid. 1032 = customer cancelled. Everything else is a failure
# (1 insufficient funds, 1037 phone unreachable/timeout, 2001 wrong PIN, ...).
CANCELLED_CODES = {1032}


def start_payment(user, phone, amount):
    """Create a Payment and trigger the STK Push. Shared by the web form and the JSON API.

    `phone` must already be normalised (2547XXXXXXXX). Returns the Payment; on a
    Daraja failure the Payment is saved as FAILED and mpesa.MpesaError is re-raised.
    """
    payment = Payment.objects.create(
        user=user, phone=phone, amount=amount,
        account_reference=settings.SITE_NAME[:12], description='Support',
    )
    try:
        data = mpesa.stk_push(payment.phone, payment.amount, payment.account_reference, payment.description)
    except mpesa.MpesaError as exc:
        payment.status = Payment.Status.FAILED
        payment.result_desc = str(exc)[:255]
        payment.save(update_fields=['status', 'result_desc', 'updated_at'])
        raise
    payment.merchant_request_id = data['MerchantRequestID']
    payment.checkout_request_id = data['CheckoutRequestID']
    payment.save(update_fields=['merchant_request_id', 'checkout_request_id', 'updated_at'])
    return payment


def refresh_if_stale(payment):
    """If no callback arrived after QUERY_AFTER, ask Safaricom directly. Returns the fresh Payment."""
    if payment.is_final or not payment.checkout_request_id or timezone.now() - payment.created_at <= QUERY_AFTER:
        return payment
    try:
        result = mpesa.stk_query(payment.checkout_request_id)
    except mpesa.MpesaError:
        return payment      # still processing; the next poll tries again
    apply_result(payment.checkout_request_id, result['ResultCode'], result.get('ResultDesc', ''))
    payment.refresh_from_db()
    return payment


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
