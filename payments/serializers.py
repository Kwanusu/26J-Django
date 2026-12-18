from rest_framework import serializers

from .forms import PaymentForm
from .models import Payment
from .mpesa import normalize_phone


class PaymentRequestSerializer(serializers.Serializer):
    """Body of POST /api/payments/stk-push/."""

    phone = serializers.CharField(max_length=20, help_text='Safaricom number: 0712345678, +254712345678 or 254712345678.')
    amount = serializers.IntegerField(min_value=1, max_value=150000, help_text='Whole Kenya shillings (KES).')

    def validate_phone(self, value):
        try:
            return normalize_phone(value)
        except ValueError as exc:
            raise serializers.ValidationError(str(exc))


class PaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Payment
        fields = ['id', 'phone', 'amount', 'status', 'result_desc', 'mpesa_receipt', 'paid_at', 'created_at']
        read_only_fields = fields


# The serializers below only describe what *Safaricom sends us* so the callback
# shows up in the API docs. They are not used to validate: the callback view must
# acknowledge even malformed bodies, otherwise Safaricom keeps retrying.

class CallbackItemSerializer(serializers.Serializer):
    Name = serializers.CharField(help_text='Amount, MpesaReceiptNumber, TransactionDate or PhoneNumber.')
    Value = serializers.JSONField(required=False)


class CallbackMetadataSerializer(serializers.Serializer):
    Item = CallbackItemSerializer(many=True)


class StkCallbackSerializer(serializers.Serializer):
    MerchantRequestID = serializers.CharField()
    CheckoutRequestID = serializers.CharField(help_text='Matches Payment.checkout_request_id.')
    ResultCode = serializers.IntegerField(help_text='0 = paid, 1032 = cancelled by the customer, anything else = failed.')
    ResultDesc = serializers.CharField()
    CallbackMetadata = CallbackMetadataSerializer(required=False, help_text='Only present when ResultCode is 0.')


class CallbackBodySerializer(serializers.Serializer):
    stkCallback = StkCallbackSerializer()


class MpesaCallbackSerializer(serializers.Serializer):
    Body = CallbackBodySerializer()


class CallbackAckSerializer(serializers.Serializer):
    ResultCode = serializers.IntegerField()
    ResultDesc = serializers.CharField()
