import base64
import json
from unittest import mock

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse

from . import mpesa
from .models import Payment

SETTINGS = dict(
    MPESA_CONSUMER_KEY='key', MPESA_CONSUMER_SECRET='secret', MPESA_SHORTCODE='174379',
    MPESA_PASSKEY='passkey', MPESA_CALLBACK_URL='https://example.ngrok.dev/api/payments/callback/',
    MPESA_CALLBACK_SECRET='s3cret', MPESA_BASE_URL='https://sandbox.safaricom.co.ke',
)


class PhoneTests(TestCase):
    def test_normalises_common_formats(self):
        for raw in ('0712345678', '712345678', '+254712345678', '254712345678', '0712 345-678'):
            self.assertEqual(mpesa.normalize_phone(raw), '254712345678')
        self.assertEqual(mpesa.normalize_phone('0112345678'), '254112345678')

    def test_rejects_bad_numbers(self):
        for raw in ('', '12345', '0612345678', '25471234567', 'abc'):
            with self.assertRaises(ValueError):
                mpesa.normalize_phone(raw)

    def test_password_is_base64_of_shortcode_passkey_timestamp(self):
        pw = mpesa.build_password('174379', 'pk', '20261217100000')
        self.assertEqual(base64.b64decode(pw).decode(), '174379pk20261217100000')


@override_settings(**SETTINGS)
class PaymentFlowTests(TestCase):
    def setUp(self):
        mpesa._token.update(value=None, expires=0)
        self.user = get_user_model().objects.create_user('amina', 'amina@example.com', 'pw-12345-xyz')
        self.client.force_login(self.user)

    def _callback_body(self, checkout_id, code=0, amount=50):
        cb = {'MerchantRequestID': 'm1', 'CheckoutRequestID': checkout_id, 'ResultCode': code,
              'ResultDesc': 'The service request is processed successfully.' if code == 0 else 'Request cancelled by user'}
        if code == 0:
            cb['CallbackMetadata'] = {'Item': [
                {'Name': 'Amount', 'Value': amount}, {'Name': 'MpesaReceiptNumber', 'Value': 'QGR7ABC123'},
                {'Name': 'TransactionDate', 'Value': 20261217103015}, {'Name': 'PhoneNumber', 'Value': 254712345678}]}
        return json.dumps({'Body': {'stkCallback': cb}})

    def _post_callback(self, body, token='s3cret'):
        return self.client.post(f"{reverse('mpesa_callback')}?token={token}", body, content_type='application/json')

    @mock.patch('payments.mpesa.requests')
    def test_pay_sends_stk_push_and_stores_checkout_id(self, requests):
        requests.RequestException = Exception
        requests.get.return_value.json.return_value = {'access_token': 'tok'}
        requests.post.return_value.status_code = 200
        requests.post.return_value.json.return_value = {
            'MerchantRequestID': 'm1', 'CheckoutRequestID': 'ws_CO_1', 'ResponseCode': '0'}

        response = self.client.post(reverse('payment_pay'), {'phone': '0712345678', 'amount': '50'})

        payment = Payment.objects.get()
        self.assertRedirects(response, reverse('payment_status', args=[payment.pk]))
        self.assertEqual((payment.phone, payment.amount, payment.checkout_request_id, payment.status),
                         ('254712345678', 50, 'ws_CO_1', 'pending'))
        payload = requests.post.call_args.kwargs['json']
        self.assertEqual(payload['PartyA'], '254712345678')
        self.assertEqual(payload['Amount'], 50)
        self.assertTrue(payload['CallBackURL'].endswith('?token=s3cret'))
        self.assertEqual(requests.post.call_args.kwargs['headers']['Authorization'], 'Bearer tok')

    @mock.patch('payments.views.mpesa.stk_push', side_effect=mpesa.MpesaError('Nope'))
    def test_failed_push_marks_payment_failed(self, _):
        response = self.client.post(reverse('payment_pay'), {'phone': '0712345678', 'amount': '50'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Payment.objects.get().status, 'failed')

    def test_invalid_phone_creates_nothing(self):
        self.client.post(reverse('payment_pay'), {'phone': '123', 'amount': '50'})
        self.assertFalse(Payment.objects.exists())

    def test_pay_requires_login(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse('payment_pay')).status_code, 302)

    def test_successful_callback_marks_paid_and_emails_receipt(self):
        Payment.objects.create(user=self.user, phone='254712345678', amount=50, checkout_request_id='ws_CO_1')
        self.assertEqual(self._post_callback(self._callback_body('ws_CO_1')).json()['ResultCode'], 0)
        payment = Payment.objects.get()
        self.assertEqual((payment.status, payment.mpesa_receipt), ('success', 'QGR7ABC123'))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('QGR7ABC123', mail.outbox[0].body)
        self.assertEqual(mail.outbox[0].to, ['amina@example.com'])

    def test_duplicate_callback_is_idempotent(self):
        Payment.objects.create(user=self.user, phone='254712345678', amount=50, checkout_request_id='ws_CO_1')
        for _ in range(2):
            self._post_callback(self._callback_body('ws_CO_1'))
        self.assertEqual(len(mail.outbox), 1)

    def test_cancelled_callback(self):
        Payment.objects.create(user=self.user, phone='254712345678', amount=50, checkout_request_id='ws_CO_1')
        self._post_callback(self._callback_body('ws_CO_1', code=1032))
        self.assertEqual(Payment.objects.get().status, 'cancelled')
        self.assertEqual(len(mail.outbox), 0)

    def test_amount_mismatch_is_not_marked_paid(self):
        Payment.objects.create(user=self.user, phone='254712345678', amount=500, checkout_request_id='ws_CO_1')
        self._post_callback(self._callback_body('ws_CO_1', amount=1))
        self.assertEqual(Payment.objects.get().status, 'failed')

    def test_callback_with_wrong_token_is_rejected(self):
        Payment.objects.create(user=self.user, phone='254712345678', amount=50, checkout_request_id='ws_CO_1')
        self.assertEqual(self._post_callback(self._callback_body('ws_CO_1'), token='nope').status_code, 404)
        self.assertEqual(Payment.objects.get().status, 'pending')

    def test_malformed_and_unknown_callbacks_are_acknowledged(self):
        self.assertEqual(self._post_callback('not json').status_code, 200)
        self.assertEqual(self._post_callback(self._callback_body('unknown')).status_code, 200)

    def test_status_api_is_private_to_owner(self):
        payment = Payment.objects.create(user=self.user, phone='254712345678', amount=50)
        other = get_user_model().objects.create_user('bob', 'bob@example.com', 'pw-12345-xyz')
        self.client.force_login(other)
        self.assertEqual(self.client.get(reverse('payment_status_api', args=[payment.pk])).status_code, 404)

    def test_status_api_reports_state(self):
        payment = Payment.objects.create(user=self.user, phone='254712345678', amount=50)
        data = self.client.get(reverse('payment_status_api', args=[payment.pk])).json()
        self.assertEqual((data['status'], data['final']), ('pending', False))


@override_settings(**SETTINGS)
class PaymentApiTests(TestCase):
    """The JSON API used by a separate front end (JWT instead of the session)."""

    def setUp(self):
        from rest_framework_simplejwt.tokens import RefreshToken
        self.user = get_user_model().objects.create_user('amina', 'amina@example.com', 'pw-12345-xyz')
        self.auth = {'HTTP_AUTHORIZATION': f'Bearer {RefreshToken.for_user(self.user).access_token}'}

    def _post(self, data, **extra):
        return self.client.post(reverse('api_payment_create'), data, content_type='application/json', **extra)

    def test_requires_a_token(self):
        self.assertEqual(self._post({'phone': '0712345678', 'amount': 50}).status_code, 401)

    @mock.patch('payments.services.mpesa.stk_push', return_value={'MerchantRequestID': 'm1', 'CheckoutRequestID': 'ws_CO_9'})
    def test_start_then_check_payment(self, push):
        response = self._post({'phone': '0712 345 678', 'amount': 75}, **self.auth)
        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertEqual((body['phone'], body['amount'], body['status']), ('254712345678', 75, 'pending'))
        push.assert_called_once()
        detail = self.client.get(reverse('api_payment_detail', args=[body['id']]), **self.auth)
        self.assertEqual(detail.json()['status'], 'pending')

    def test_validation_errors(self):
        self.assertEqual(self._post({'phone': '123', 'amount': 50}, **self.auth).status_code, 400)
        self.assertEqual(self._post({'phone': '0712345678', 'amount': 0}, **self.auth).status_code, 400)
        self.assertFalse(Payment.objects.exists())

    @mock.patch('payments.services.mpesa.stk_push', side_effect=mpesa.MpesaError('Daraja is down'))
    def test_daraja_failure_is_a_502_and_recorded(self, _):
        response = self._post({'phone': '0712345678', 'amount': 50}, **self.auth)
        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.json()['detail'], 'Daraja is down')
        self.assertEqual(Payment.objects.get().status, 'failed')

    def test_payments_are_private_to_their_owner(self):
        from rest_framework_simplejwt.tokens import RefreshToken
        payment = Payment.objects.create(user=self.user, phone='254712345678', amount=50)
        other = get_user_model().objects.create_user('bob', 'bob@example.com', 'pw-12345-xyz')
        bob = {'HTTP_AUTHORIZATION': f'Bearer {RefreshToken.for_user(other).access_token}'}
        self.assertEqual(self.client.get(reverse('api_payment_detail', args=[payment.pk]), **bob).status_code, 404)
        self.assertEqual(self.client.get(reverse('api_payment_detail', args=[payment.pk])).status_code, 401)


class PaymentAndGoogleDocsTests(TestCase):
    """The new endpoints must appear in BOTH documentation generators."""

    PATHS = ['/api/payments/stk-push/', '/api/payments/callback/', '/api/payments/{id}/', '/api/auth/google/', '/api/location/']

    def test_in_swagger_schema(self):
        paths = self.client.get(reverse('schema'), {'format': 'json'}).json()['paths']
        for path in self.PATHS:
            self.assertIn(path, paths, path)

    def test_in_redoc_schema(self):
        paths = self.client.get(reverse('redoc'), {'format': 'openapi'}).json()['paths']
        for path in self.PATHS:
            self.assertIn(path, paths, path)
