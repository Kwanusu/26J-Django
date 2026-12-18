import pyotp
from django.contrib.auth import get_user_model
from django.conf import settings
from django.core import mail
from django.test import TestCase
from django.urls import reverse

User = get_user_model()
PASSWORD = "S3cure-pass-phrase!"


def make_user(username="amina", email="amina@example.com", **extra):
    return User.objects.create_user(username=username, email=email, password=PASSWORD, **extra)


class RegistrationTests(TestCase):
    def test_register_creates_user_profile_and_logs_in(self):
        response = self.client.post(reverse("register"), {
            "username": "newbie", "email": "New@Example.com",
            "password1": PASSWORD, "password2": PASSWORD,
        })
        self.assertRedirects(response, reverse("home"))
        user = User.objects.get(username="newbie")
        self.assertEqual(user.email, "new@example.com")
        self.assertTrue(hasattr(user, "profile"))
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)

    def test_duplicate_email_rejected(self):
        make_user()
        response = self.client.post(reverse("register"), {
            "username": "other", "email": "AMINA@example.com",
            "password1": PASSWORD, "password2": PASSWORD,
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username="other").exists())


class LoginLogoutTests(TestCase):
    def setUp(self):
        self.user = make_user()

    def test_login_with_username_and_with_email(self):
        for identifier in ("amina", "AMINA@example.com"):
            self.client.logout()
            response = self.client.post(reverse("login"), {"username": identifier, "password": PASSWORD})
            self.assertRedirects(response, reverse("home"), msg_prefix=identifier)

    def test_wrong_password_fails(self):
        response = self.client.post(reverse("login"), {"username": "amina", "password": "nope"})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_logout_requires_post(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse("logout")).status_code, 405)
        self.client.post(reverse("logout"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_login_required_redirects_with_next(self):
        response = self.client.get(reverse("add_blog"))
        self.assertRedirects(response, f"{reverse('login')}?next={reverse('add_blog')}")


class PasswordResetTests(TestCase):
    def test_reset_email_sent_and_password_changed(self):
        user = make_user()
        self.client.post(reverse("password_reset"), {"email": user.email})
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn(f"{settings.SITE_URL}/accounts/reset/", mail.outbox[0].body)
        link = [w for w in mail.outbox[0].body.split() if "/reset/" in w][0]
        path = "/" + link.split("/", 3)[3]
        response = self.client.get(path, follow=True)          # token -> set-password URL
        response = self.client.post(response.request["PATH_INFO"], {
            "new_password1": "An0ther-long-pass!", "new_password2": "An0ther-long-pass!",
        })
        self.assertRedirects(response, reverse("password_reset_complete"))
        user.refresh_from_db()
        self.assertTrue(user.check_password("An0ther-long-pass!"))


class PasswordResetTemplateTests(TestCase):
    def test_email_is_multipart_with_html_button_and_subject(self):
        user = make_user()
        self.client.post(reverse("password_reset"), {"email": user.email})
        message = mail.outbox[0]
        self.assertIn("password", message.subject.lower())
        html, mimetype = message.alternatives[0]
        self.assertEqual(mimetype, "text/html")
        self.assertIn("Choose a new password", html)
        self.assertIn("/accounts/reset/", html)
        self.assertIn("24 hours", message.body)

    def test_pages_render_and_invalid_link_explains_itself(self):
        for name in ("password_reset", "password_reset_done", "password_reset_complete"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)
        response = self.client.get("/accounts/reset/abc/set-password/", follow=True)
        self.assertContains(response, "Link no longer valid")
        self.assertContains(self.client.get(reverse("login")), "Forgot password?")


class ProfileTests(TestCase):
    def test_profile_update(self):
        user = make_user()
        self.client.force_login(user)
        response = self.client.post(reverse("profile"), {
            "first_name": "Amina", "last_name": "K", "email": "amina@example.com",
            "bio": "Writer", "phone": "0700",
        })
        self.assertRedirects(response, reverse("profile"))
        user.refresh_from_db()
        self.assertEqual(user.first_name, "Amina")
        self.assertEqual(user.profile.bio, "Writer")


class TwoFactorTests(TestCase):
    def setUp(self):
        self.user = make_user()

    def enable_2fa(self):
        secret = pyotp.random_base32()
        self.user.profile.totp_secret = secret
        self.user.profile.two_factor_enabled = True
        self.user.profile.save()
        return secret

    def test_setup_enables_with_valid_code(self):
        self.client.force_login(self.user)
        self.client.get(reverse("two_factor_setup"))
        secret = self.client.session["2fa_setup_secret"]
        bad = self.client.post(reverse("two_factor_setup"), {"code": "000000"})
        self.assertEqual(bad.status_code, 200)
        self.client.post(reverse("two_factor_setup"), {"code": pyotp.TOTP(secret).now()})
        self.user.profile.refresh_from_db()
        self.assertTrue(self.user.profile.two_factor_enabled)

    def test_login_requires_code_when_enabled(self):
        secret = self.enable_2fa()
        response = self.client.post(reverse("login"), {"username": "amina", "password": PASSWORD})
        self.assertRedirects(response, reverse("two_factor_verify"))
        self.assertNotIn("_auth_user_id", self.client.session)

        wrong = self.client.post(reverse("two_factor_verify"), {"code": "000000"})
        self.assertEqual(wrong.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

        ok = self.client.post(reverse("two_factor_verify"), {"code": pyotp.TOTP(secret).now()})
        self.assertRedirects(ok, reverse("home"))
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.user.pk)

    def test_verify_without_password_step_redirects_to_login(self):
        self.enable_2fa()
        self.assertRedirects(self.client.get(reverse("two_factor_verify")), reverse("login"))

    def test_lockout_after_too_many_attempts(self):
        self.enable_2fa()
        self.client.post(reverse("login"), {"username": "amina", "password": PASSWORD})
        for _ in range(6):
            response = self.client.post(reverse("two_factor_verify"), {"code": "000000"})
        self.assertRedirects(response, reverse("login"))

    def test_disable_requires_code(self):
        secret = self.enable_2fa()
        self.client.force_login(self.user)
        self.client.post(reverse("two_factor_disable"), {"code": "000000"})
        self.user.profile.refresh_from_db()
        self.assertTrue(self.user.profile.two_factor_enabled)
        self.client.post(reverse("two_factor_disable"), {"code": pyotp.TOTP(secret).now()})
        self.user.profile.refresh_from_db()
        self.assertFalse(self.user.profile.two_factor_enabled)


class GoogleLoginTwoFactorTests(TestCase):
    """allauth logs users in itself; the adapter must still demand the 2FA code."""

    def _request(self):
        from django.contrib.sessions.backends.db import SessionStore
        from django.test import RequestFactory
        request = RequestFactory().get("/")
        request.session = SessionStore()
        from django.contrib.auth.models import AnonymousUser
        request.user = AnonymousUser()
        return request

    def test_user_with_2fa_is_sent_to_the_code_page_not_logged_in(self):
        from allauth.core.exceptions import ImmediateHttpResponse
        from accounts.adapters import AccountAdapter
        user = make_user()
        user.profile.two_factor_enabled = True
        user.profile.totp_secret = "JBSWY3DPEHPK3PXP"
        user.profile.save()
        request = self._request()
        with self.assertRaises(ImmediateHttpResponse) as caught:
            AccountAdapter().login(request, user)
        self.assertEqual(caught.exception.response.url, reverse("two_factor_verify"))
        self.assertEqual(request.session["2fa_user_id"], user.pk)
        self.assertNotIn("_auth_user_id", request.session)

    def test_user_without_2fa_is_logged_in_normally(self):
        from accounts.adapters import AccountAdapter
        user = make_user()
        request = self._request()
        AccountAdapter().login(request, user)
        self.assertEqual(request.session["_auth_user_id"], str(user.pk))


class SplitAuthPageTests(TestCase):
    PASSWORD = "a-long-unusual-pass-42"

    def test_pages_render_the_new_layout_with_real_numbers(self):
        for name in ("login", "register"):
            response = self.client.get(reverse(name))
            self.assertContains(response, "Stories")
            self.assertContains(response, "data-toggle-password")
            self.assertEqual(response.context["story_count"], 0)
        self.assertContains(self.client.get(reverse("login")), "Keep me signed in")

    def test_register_errors_appear_next_to_the_field(self):
        response = self.client.post(reverse("register"), {
            "username": "wambui", "email": "w@example.com", "password1": "12345678", "password2": "12345678"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "role=\"alert\"")

    def test_keep_me_signed_in_controls_session_length(self):
        user = User.objects.create_user("amina", "amina@example.com", self.PASSWORD)
        self.client.post(reverse("login"), {"username": "amina", "password": self.PASSWORD})
        self.assertTrue(self.client.session.get_expire_at_browser_close())
        self.client.logout()
        self.client.post(reverse("login"), {"username": "amina", "password": self.PASSWORD, "remember_me": "on"})
        self.assertFalse(self.client.session.get_expire_at_browser_close())
