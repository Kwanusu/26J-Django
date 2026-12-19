from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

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


class TokenLoginTwoFactorTests(TestCase):
    """POST /api/token/ must not let a password alone bypass 2FA."""

    def _token(self, username='ada', password='pw-12345-xyz'):
        return self.client.post(reverse('token_obtain_pair'), {'username': username, 'password': password},
                                content_type='application/json')

    def test_normal_login_and_email_login_work(self):
        User.objects.create_user('ada', 'ada@example.com', 'pw-12345-xyz')
        self.assertIn('access', self._token().json())
        self.assertIn('access', self._token('ada@example.com').json())    # EmailOrUsernameBackend

    def test_wrong_password_is_401(self):
        User.objects.create_user('ada', 'ada@example.com', 'pw-12345-xyz')
        self.assertEqual(self._token(password='nope').status_code, 401)

    def test_two_factor_accounts_are_refused_with_403(self):
        user = User.objects.create_user('ada', 'ada@example.com', 'pw-12345-xyz')
        user.profile.two_factor_enabled = True
        user.profile.totp_secret = 'JBSWY3DPEHPK3PXP'
        user.profile.save()
        response = self._token()
        self.assertEqual(response.status_code, 403)
        self.assertNotIn('access', response.json())


class RegisterApiTests(TestCase):
    URL = '/api/auth/register/'

    def post(self, **overrides):
        body = {'username': 'wambui', 'email': 'Wambui@Example.com', 'password': 'a-long-unusual-pass-42'}
        body.update(overrides)
        return self.client.post(self.URL, body, content_type='application/json')

    def test_creates_a_viewer_and_returns_working_tokens(self):
        response = self.post()
        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertEqual(body['user']['email'], 'wambui@example.com')
        user = User.objects.get(username='wambui')
        self.assertEqual(user.profile.role, 'viewer')
        me = self.client.get('/api/me/', HTTP_AUTHORIZATION=f"Bearer {body['access']}")
        self.assertEqual(me.json()['username'], 'wambui')

    def test_password_is_validated_and_never_echoed(self):
        response = self.post(password='12345678')
        self.assertEqual(response.status_code, 400)
        self.assertIn('password', response.json())
        self.assertNotIn('12345678', response.content.decode())
        self.assertFalse(User.objects.filter(username='wambui').exists())

    def test_duplicate_username_and_email_are_rejected_case_insensitively(self):
        self.assertEqual(self.post().status_code, 201)
        self.assertIn('username', self.post(username='WAMBUI', email='other@example.com').json())
        self.assertIn('email', self.post(username='other', email='WAMBUI@example.com').json())

    def test_registration_is_rate_limited(self):
        from django.core.cache import cache
        cache.clear()
        from rest_framework.throttling import ScopedRateThrottle
        with mock.patch.object(ScopedRateThrottle, 'THROTTLE_RATES', {'register': '2/hour'}):
            codes = [self.post(username=f'user{i}', email=f'u{i}@example.com').status_code for i in range(3)]
        self.assertEqual(codes, [201, 201, 429])
        cache.clear()

    def test_is_documented(self):
        paths = self.client.get(reverse('schema'), {'format': 'json'}).json()['paths']
        self.assertIn('/api/auth/register/', paths)


class ProfileApiTests(TestCase):
    """GET/PATCH /api/profile/: the React app's "My profile" page."""

    def setUp(self):
        self.user = User.objects.create_user('pia', 'pia@example.com', 'x-long-passw0rd', first_name='Pia')
        self.other = User.objects.create_user('omar', 'omar@example.com', 'x-long-passw0rd')
        self.client = APIClient()
        self.url = reverse('api_profile')

    def test_requires_sign_in(self):
        self.assertEqual(self.client.get(self.url).status_code, 401)
        self.assertEqual(self.client.patch(self.url, {}, format='json').status_code, 401)

    def test_returns_own_details(self):
        self.client.force_authenticate(self.user)
        body = self.client.get(self.url).json()
        self.assertEqual((body['username'], body['first_name'], body['email'], body['role']), ('pia', 'Pia', 'pia@example.com', 'viewer'))

    def test_updates_user_and_profile_fields(self):
        self.client.force_authenticate(self.user)
        response = self.client.patch(self.url, {'last_name': 'Lopez', 'bio': 'Writes about Django.', 'phone': '0712345678'}, format='json')
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.last_name, 'Lopez')
        self.assertEqual(self.user.profile.bio, 'Writes about Django.')
        self.assertEqual(self.user.first_name, 'Pia')   # untouched fields stay

    def test_role_and_username_cannot_be_changed_here(self):
        self.client.force_authenticate(self.user)
        self.client.patch(self.url, {'role': 'admin', 'username': 'root', 'two_factor_enabled': True}, format='json')
        self.user.refresh_from_db()
        self.assertEqual((self.user.username, self.user.profile.role, self.user.profile.two_factor_enabled), ('pia', 'viewer', False))

    def test_email_must_be_valid_and_unique(self):
        self.client.force_authenticate(self.user)
        self.assertEqual(self.client.patch(self.url, {'email': 'not-an-email'}, format='json').status_code, 400)
        clash = self.client.patch(self.url, {'email': 'OMAR@example.com'}, format='json')
        self.assertEqual(clash.status_code, 400)
        self.assertIn('email', clash.json())
        ok = self.client.patch(self.url, {'email': 'Pia.New@Example.com'}, format='json')
        self.assertEqual(ok.json()['email'], 'pia.new@example.com')

    def test_keeping_your_own_email_is_fine(self):
        self.client.force_authenticate(self.user)
        self.assertEqual(self.client.patch(self.url, {'email': 'pia@example.com'}, format='json').status_code, 200)

    def test_documented(self):
        self.assertIn('/api/profile/', self.client.get(reverse('schema'), {'format': 'json'}).json()['paths'])
