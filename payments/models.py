from django.conf import settings
from django.db import models


class Payment(models.Model):
    """One M-Pesa STK Push request, from the moment we ask until Safaricom answers."""

    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'      # prompt sent, customer hasn't answered (yet)
        SUCCESS = 'success', 'Successful'
        FAILED = 'failed', 'Failed'         # insufficient funds, wrong PIN, timeout...
        CANCELLED = 'cancelled', 'Cancelled'  # customer dismissed the prompt

    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                             on_delete=models.SET_NULL, related_name='payments')
    phone = models.CharField(max_length=12)                    # 2547XXXXXXXX
    amount = models.PositiveIntegerField()                     # whole KES (STK Push rejects cents)
    account_reference = models.CharField(max_length=12, default='DevBlogs')
    description = models.CharField(max_length=13, default='Support')
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True)

    # Ids Safaricom returns when we start the request. The callback carries
    # checkout_request_id back, which is how we find the right Payment row.
    merchant_request_id = models.CharField(max_length=64, blank=True)
    checkout_request_id = models.CharField(max_length=64, blank=True, db_index=True)

    # Filled in from the callback / status query.
    result_code = models.IntegerField(null=True, blank=True)
    result_desc = models.CharField(max_length=255, blank=True)
    mpesa_receipt = models.CharField(max_length=20, blank=True)   # e.g. QGR7XXXXXX
    paid_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.phone} KES {self.amount} ({self.status})'

    @property
    def is_final(self):
        return self.status != self.Status.PENDING
