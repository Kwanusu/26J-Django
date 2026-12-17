from django.contrib import admin

from .models import Payment


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'user', 'phone', 'amount', 'status', 'mpesa_receipt')
    list_filter = ('status',)
    search_fields = ('phone', 'mpesa_receipt', 'checkout_request_id')
    readonly_fields = [f.name for f in Payment._meta.fields]
