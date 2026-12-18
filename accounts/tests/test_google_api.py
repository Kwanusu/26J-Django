from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

User = get_user_model()
CLIENT_ID = 'my-app.apps.googleusercontent.com'


def tokeninfo(**overrides):
    claims = {'aud': CLIENT_ID, 'iss': 'https://accounts.google.com', 'email': 'Ada@Example.com',
              'email_verified': 'true', 'given_name': 'Ada', 'family_name': 'Lovelace'}
    claims.update(overrides)
    response = mock.Mock(status_code=200)
    response.json.return_value = claims
    return response


@override_settings(GOOGLE_CLIENT_ID=CLIENT_ID)
class GoogleApiLoginTests(TestCase):
    def _login(self, token='abc'):
        return self.client.post(reverse('api_google_login'), {'id_token': token}, content_type='application/json')

    @mock.patch('accounts.api.requests.get')
    def test_new_user_is_created_and_gets_jwts(self, get):
        get.return_value = tokeninfo()
        response = self._login()
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertIn('access', body)
        self.assertIn('refresh', body)
        user = User.objects.get(email='ada@example.com')
        self.assertFalse(user.has_usable_password())
        self.assertEqual(user.profile.role, 'viewer')
        self.assertEqual(body['user']['username'], 'ada')
        # the access token really works against a protected endpoint
        me = self.client.get(reverse('blogs-list'), HTTP_AUTHORIZATION=f"Bearer {body['access']}")
        self.assertEqual(me.status_code, 200)

    @mock.patch('accounts.api.requests.get')
    def test_existing_user_is_matched_by_email(self, get):
        get.return_value = tokeninfo()
        existing = User.objects.create_user('ada_l', 'ada@example.com', 'pw-12345-xyz')
        self.assertEqual(self._login().json()['user']['id'], existing.pk)
        self.assertEqual(User.objects.count(), 1)

    @mock.patch('accounts.api.requests.get')
    def test_token_for_another_app_is_refused(self, get):
        get.return_value = tokeninfo(aud='someone-elses-app')
        self.assertEqual(self._login().status_code, 401)
        self.assertFalse(User.objects.exists())

    @mock.patch('accounts.api.requests.get')
    def test_unverified_email_and_bad_issuer_are_refused(self, get):
        for bad in ({'email_verified': 'false'}, {'iss': 'https://evil.example'}):
            get.return_value = tokeninfo(**bad)
            self.assertEqual(self._login().status_code, 401)

    @mock.patch('accounts.api.requests.get')
    def test_google_rejecting_the_token_is_401(self, get):
        get.return_value = mock.Mock(status_code=400)
        self.assertEqual(self._login().status_code, 401)

    @mock.patch('accounts.api.requests.get')
    def test_two_factor_accounts_cannot_skip_the_code(self, get):
        get.return_value = tokeninfo()
        user = User.objects.create_user('ada', 'ada@example.com', 'pw-12345-xyz')
        user.profile.two_factor_enabled = True
        user.profile.totp_secret = 'JBSWY3DPEHPK3PXP'
        user.profile.save()
        self.assertEqual(self._login().status_code, 403)

    def test_missing_token_is_400_and_unconfigured_is_503(self):
        self.assertEqual(self.client.post(reverse('api_google_login'), {}, content_type='application/json').status_code, 400)
        with override_settings(GOOGLE_CLIENT_ID=''):
            self.assertEqual(self._login().status_code, 503)


class LocationApiTests(TestCase):
    @override_settings(OFFICE_NAME='HQ', OFFICE_ADDRESS='1 Kenyatta Ave', OFFICE_LAT=-1.28, OFFICE_LNG=36.82)
    def test_public_location(self):
        data = self.client.get(reverse('api_location')).json()
        self.assertEqual((data['name'], data['lat'], data['lng']), ('HQ', -1.28, 36.82))
        self.assertIn('destination=-1.28,36.82', data['directions_url'])
        self.assertNotIn('key', ' '.join(data).lower())     # never leak the Maps API key
