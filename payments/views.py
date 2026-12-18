import logging
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render

from . import mpesa, services
from .forms import PaymentForm
from .models import Payment

logger = logging.getLogger(__name__)


@login_required
def pay(request):
    """Step 1: show the form; on submit, trigger the STK Push and go to the waiting page."""
    form = PaymentForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        try:
            payment = services.start_payment(request.user, form.cleaned_data['phone'], form.cleaned_data['amount'])
        except mpesa.MpesaError as exc:
            messages.error(request, str(exc))
        else:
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
    payment = services.refresh_if_stale(payment)
    return JsonResponse({
        'status': payment.status,
        'final': payment.is_final,
        'message': payment.result_desc,
        'receipt': payment.mpesa_receipt,
    })
