import hmac
import json
import logging
from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from . import mpesa, services
from .forms import PaymentForm
from .models import Payment

logger = logging.getLogger(__name__)

ACK = {'ResultCode': 0, 'ResultDesc': 'Accepted'}   # what Safaricom expects back
QUERY_AFTER = timedelta(seconds=20)                 # ask Daraja directly if no callback by then


@login_required
def pay(request):
    """Step 1: show the form; on submit, trigger the STK Push and go to the waiting page."""
    form = PaymentForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        payment = Payment.objects.create(
            user=request.user,
            phone=form.cleaned_data['phone'],
            amount=form.cleaned_data['amount'],
            account_reference=settings.SITE_NAME[:12],
            description='Support',
        )
        try:
            data = mpesa.stk_push(payment.phone, payment.amount, payment.account_reference, payment.description)
        except mpesa.MpesaError as exc:
            payment.status = Payment.Status.FAILED
            payment.result_desc = str(exc)[:255]
            payment.save(update_fields=['status', 'result_desc', 'updated_at'])
            messages.error(request, str(exc))
        else:
            payment.merchant_request_id = data['MerchantRequestID']
            payment.checkout_request_id = data['CheckoutRequestID']
            payment.save(update_fields=['merchant_request_id', 'checkout_request_id', 'updated_at'])
            return redirect('payment_status', pk=payment.pk)
    return render(request, 'payments/pay.html', {'form': form})


@login_required
def status_page(request, pk):
    """Step 2: a page that polls payment_status_api until the payment is settled."""
    payment = get_object_or_404(Payment, pk=pk, user=request.user)
    return render(request, 'payments/status.html', {'payment': payment})


@login_required
def status_api(request, pk):
    """JSON the waiting page polls every 3 seconds."""
    payment = get_object_or_404(Payment, pk=pk, user=request.user)
    # The callback normally settles the payment. If it hasn't arrived (e.g. no public
    # URL while developing), ask Safaricom directly instead of waiting forever.
    if not payment.is_final and payment.checkout_request_id and timezone.now() - payment.created_at > QUERY_AFTER:
        try:
            result = mpesa.stk_query(payment.checkout_request_id)
        except mpesa.MpesaError:
            pass   # still processing; try again on the next poll
        else:
            services.apply_result(payment.checkout_request_id, result['ResultCode'], result.get('ResultDesc', ''))
            payment.refresh_from_db()
    return JsonResponse({
        'status': payment.status,
        'final': payment.is_final,
        'message': payment.result_desc,
        'receipt': payment.mpesa_receipt,
    })


@csrf_exempt          # Safaricom's server has no CSRF cookie; we authenticate with the secret token instead
@require_POST
def mpesa_callback(request):
    """Step 3: Safaricom reports the outcome here (server to server)."""
    expected = settings.MPESA_CALLBACK_SECRET
    if expected and not hmac.compare_digest(request.GET.get('token', ''), expected):
        raise Http404   # reveal nothing to scanners

    try:
        callback = json.loads(request.body)['Body']['stkCallback']
        checkout_id = callback['CheckoutRequestID']
        code = callback['ResultCode']
    except (ValueError, KeyError, TypeError):
        logger.warning('Malformed M-Pesa callback: %r', request.body[:500])
        return JsonResponse(ACK)    # still ACK so Safaricom doesn't keep retrying garbage

    payment = services.apply_result(
        checkout_id, code, callback.get('ResultDesc', ''),
        (callback.get('CallbackMetadata') or {}).get('Item'),
    )
    if payment is None:
        logger.warning('M-Pesa callback for unknown CheckoutRequestID %s', checkout_id)
    return JsonResponse(ACK)
