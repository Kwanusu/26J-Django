"""JSON API for M-Pesa payments (documented in Swagger UI and ReDoc).

    POST /api/payments/stk-push/     start a payment            (JWT)
    GET  /api/payments/<id>/         check a payment            (JWT, owner only)
    POST /api/payments/callback/     Safaricom reports a result (shared-secret token)
"""
import hmac
import json
import logging

from django.conf import settings
from django.http import Http404
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from . import mpesa, services
from .models import Payment
from .serializers import (CallbackAckSerializer, MpesaCallbackSerializer, PaymentRequestSerializer,
                          PaymentSerializer)

logger = logging.getLogger(__name__)

ACK = {'ResultCode': 0, 'ResultDesc': 'Accepted'}   # what Safaricom expects back


class StkPushView(generics.GenericAPIView):
    """Send an M-Pesa PIN prompt to the customer's phone."""

    serializer_class = PaymentRequestSerializer
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(
        tags=['Payments'],
        summary='Start an M-Pesa payment (STK Push)',
        description=(
            'Creates a `pending` payment and asks Safaricom to show an M-Pesa PIN prompt on `phone`. '
            'A `201` only means the **prompt was sent**. Poll `GET /api/payments/{id}/` until `status` is '
            '`success`, `failed` or `cancelled`.'
        ),
        request=PaymentRequestSerializer,
        responses={201: PaymentSerializer, 400: OpenApiResponse(description='Invalid phone number or amount.'),
                   401: OpenApiResponse(description='Missing or expired access token.'),
                   502: OpenApiResponse(description='M-Pesa (Daraja) rejected or could not be reached.')},
    )
    @swagger_auto_schema(
        tags=['Payments'], operation_summary='Start an M-Pesa payment (STK Push)',
        operation_description='Creates a pending payment and sends the PIN prompt. Poll GET /api/payments/{id}/ for the result.',
        request_body=PaymentRequestSerializer, responses={201: PaymentSerializer},
    )
    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            payment = services.start_payment(request.user, serializer.validated_data['phone'],
                                             serializer.validated_data['amount'])
        except mpesa.MpesaError as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_502_BAD_GATEWAY)
        return Response(PaymentSerializer(payment).data, status=status.HTTP_201_CREATED)


class PaymentDetailView(generics.RetrieveAPIView):
    """Current state of one of your payments."""

    serializer_class = PaymentSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):     # drf-yasg builds the schema without a user
            return Payment.objects.none()
        return Payment.objects.filter(user=self.request.user)     # you only ever see your own payments

    def get_object(self):
        return services.refresh_if_stale(super().get_object())    # ask Safaricom if no callback arrived

    @extend_schema(
        tags=['Payments'],
        summary='Check a payment',
        description='Returns `pending` until the customer answers the prompt. Only the payment owner can read it.',
        responses={200: PaymentSerializer, 404: OpenApiResponse(description='No such payment (or not yours).')},
    )
    @swagger_auto_schema(tags=['Payments'], operation_summary='Check a payment',
                         operation_description='Returns pending until the customer answers the prompt.')
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)


class MpesaCallbackView(APIView):
    """Called by Safaricom's servers, not by browsers or your own front end."""

    authentication_classes = []                    # Safaricom has no JWT/session: the token below proves it is them
    permission_classes = [permissions.AllowAny]
    serializer_class = MpesaCallbackSerializer     # documentation only, see serializers.py

    @extend_schema(
        tags=['Payments'],
        summary='M-Pesa payment result (Safaricom callback)',
        description=(
            'Server-to-server webhook. Safaricom POSTs the outcome of an STK Push here. '
            'The URL we register with Safaricom carries `?token=<MPESA_CALLBACK_SECRET>`; requests without the right '
            'token get a `404`. We always answer `{"ResultCode": 0, "ResultDesc": "Accepted"}` (even for malformed '
            'bodies) so Safaricom stops retrying. Processing is idempotent: a repeated callback changes nothing.'
        ),
        parameters=[OpenApiParameter('token', str, OpenApiParameter.QUERY, required=True,
                                     description='Shared secret (MPESA_CALLBACK_SECRET).')],
        request=MpesaCallbackSerializer,
        responses={200: CallbackAckSerializer, 404: OpenApiResponse(description='Wrong or missing token.')},
    )
    @swagger_auto_schema(
        tags=['Payments'], operation_summary='M-Pesa payment result (Safaricom callback)',
        operation_description='Webhook called by Safaricom. Requires ?token=<MPESA_CALLBACK_SECRET>. Always answers 200 Accepted.',
        manual_parameters=[openapi.Parameter('token', openapi.IN_QUERY, type=openapi.TYPE_STRING, required=True)],
        request_body=MpesaCallbackSerializer, responses={200: CallbackAckSerializer},
    )
    def post(self, request):
        expected = settings.MPESA_CALLBACK_SECRET
        if expected and not hmac.compare_digest(request.GET.get('token', ''), expected):
            raise Http404   # reveal nothing to scanners

        try:
            callback = json.loads(request.body)['Body']['stkCallback']
            checkout_id = callback['CheckoutRequestID']
            code = callback['ResultCode']
        except (ValueError, KeyError, TypeError):
            logger.warning('Malformed M-Pesa callback: %r', request.body[:500])
            return Response(ACK)    # still ACK so Safaricom doesn't keep retrying garbage

        payment = services.apply_result(
            checkout_id, code, callback.get('ResultDesc', ''),
            (callback.get('CallbackMetadata') or {}).get('Item'),
        )
        if payment is None:
            logger.warning('M-Pesa callback for unknown CheckoutRequestID %s', checkout_id)
        return Response(ACK)
