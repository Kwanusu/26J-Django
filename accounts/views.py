from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from . import twofactor
from .decorators import role_required
from .forms import LoginForm, OTPForm, ProfileForm, RegisterForm, RoleForm
from .models import Profile, Role

User = get_user_model()


# (icon path, title, text) for the brand panel on the split sign-in / sign-up pages.
PANEL_FEATURES = [
    ('M4 5.5A2.5 2.5 0 0 1 6.5 3H20v15H6.5A2.5 2.5 0 0 0 4 20.5v-15ZM4 20.5A2.5 2.5 0 0 0 6.5 23H20v-5', 'Unhurried reading',
     'Long-form pieces from East Africa\u2019s developers and storytellers.'),
    ('M4 20l4-1 11-11a2.1 2.1 0 0 0-3-3L5 16l-1 4Z', 'Publish from your browser',
     'Draft, revise and publish with a clean, distraction-free editor.'),
    ('M7 2.5h10a2.5 2.5 0 0 1 2.5 2.5v14A2.5 2.5 0 0 1 17 21.5H7A2.5 2.5 0 0 1 4.5 19V5A2.5 2.5 0 0 1 7 2.5ZM11 18.5h2', 'Back writers with M-Pesa',
     'Send a contribution straight from your phone in seconds.'),
]


def panel_context():
    """Brand-panel data: the feature list and real numbers from the database."""
    from blogs.models import Article, Author
    return {
        'panel_features': PANEL_FEATURES,
        'story_count': Article.objects.filter(is_published=True).count(),
        'writer_count': Author.objects.count(),
    }


def register(request):
    """Create an account and log the new user straight in."""
    if request.user.is_authenticated:
        return redirect('home')

    if request.method == 'POST':
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user, backend='accounts.backends.EmailOrUsernameBackend')
            messages.success(request, f'Welcome, {user.username}! Your account has been created.')
            return redirect('home')
    else:
        form = RegisterForm()
    return render(request, 'registration/register.html', {'form': form, **panel_context()})


@login_required
def profile(request):
    """View and edit the logged-in user's profile."""
    profile_obj, _ = Profile.objects.get_or_create(user=request.user)
    if request.method == 'POST':
        form = ProfileForm(request.POST, request.FILES, instance=profile_obj)
        if form.is_valid():
            form.save()
            messages.success(request, 'Profile updated.')
            return redirect('profile')
    else:
        form = ProfileForm(instance=profile_obj)
    return render(request, 'accounts/profile.html', {'form': form})


# --- Two-factor authentication (TOTP) --------------------------------------

SESSION_PENDING_USER = '2fa_user_id'
SESSION_PENDING_BACKEND = '2fa_backend'
SESSION_PENDING_NEXT = '2fa_next'
SESSION_PENDING_TRIES = '2fa_tries'
SESSION_SETUP_SECRET = '2fa_setup_secret'
MAX_OTP_TRIES = 5


class LoginView(auth_views.LoginView):
    """Password login that pauses for a TOTP code when 2FA is switched on."""

    authentication_form = LoginForm

    def get_context_data(self, **kwargs):
        return super().get_context_data(**kwargs, **panel_context())

    def form_valid(self, form):
        user = form.get_user()
        profile_obj = Profile.objects.filter(user=user).first()
        if profile_obj and profile_obj.two_factor_enabled:
            # Do not log in yet: remember who passed the password step.
            self.request.session[SESSION_PENDING_USER] = user.pk
            self.request.session[SESSION_PENDING_BACKEND] = user.backend
            self.request.session[SESSION_PENDING_NEXT] = self.get_success_url()
            self.request.session[SESSION_PENDING_TRIES] = 0
            return redirect('two_factor_verify')
        response = super().form_valid(form)
        if not self.request.POST.get('remember_me'):
            self.request.session.set_expiry(0)      # "Keep me signed in" unticked: the session ends with the browser
        return response


def two_factor_verify(request):
    """Second login step: check the authenticator code, then log in."""
    user_id = request.session.get(SESSION_PENDING_USER)
    user = User.objects.filter(pk=user_id).first() if user_id else None
    if user is None:
        return redirect('login')

    form = OTPForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        tries = request.session.get(SESSION_PENDING_TRIES, 0) + 1
        request.session[SESSION_PENDING_TRIES] = tries
        if tries > MAX_OTP_TRIES:
            _clear_pending(request)
            messages.error(request, 'Too many incorrect codes. Please log in again.')
            return redirect('login')
        if twofactor.verify_code(user.profile.totp_secret, form.cleaned_data['code']):
            backend = request.session[SESSION_PENDING_BACKEND]
            next_url = request.session.get(SESSION_PENDING_NEXT) or settings.LOGIN_REDIRECT_URL
            _clear_pending(request)
            login(request, user, backend=backend)
            return redirect(next_url)
        form.add_error('code', 'That code is not valid. Try again.')
    return render(request, 'accounts/two_factor_verify.html', {'form': form})


def _clear_pending(request):
    for key in (SESSION_PENDING_USER, SESSION_PENDING_BACKEND,
                SESSION_PENDING_NEXT, SESSION_PENDING_TRIES):
        request.session.pop(key, None)


@login_required
def two_factor_setup(request):
    """Show a QR code, then enable 2FA once the user proves their app works."""
    profile_obj, _ = Profile.objects.get_or_create(user=request.user)
    if profile_obj.two_factor_enabled:
        return render(request, 'accounts/two_factor_setup.html', {'enabled': True})

    secret = request.session.get(SESSION_SETUP_SECRET)
    if not secret:
        secret = request.session[SESSION_SETUP_SECRET] = twofactor.new_secret()

    form = OTPForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        if twofactor.verify_code(secret, form.cleaned_data['code']):
            profile_obj.totp_secret = secret
            profile_obj.two_factor_enabled = True
            profile_obj.save(update_fields=['totp_secret', 'two_factor_enabled'])
            request.session.pop(SESSION_SETUP_SECRET, None)
            messages.success(request, 'Two-factor authentication is now enabled.')
            return redirect('profile')
        form.add_error('code', 'That code is not valid. Try again.')

    uri = twofactor.provisioning_uri(secret, request.user.get_username())
    return render(request, 'accounts/two_factor_setup.html', {
        'enabled': False,
        'form': form,
        'secret': secret,
        'qr_svg': twofactor.qr_svg(uri),
    })


@login_required
def two_factor_disable(request):
    """Turn 2FA off; requires a current code so a stolen session cannot do it."""
    profile_obj = request.user.profile
    if not profile_obj.two_factor_enabled:
        return redirect('two_factor_setup')

    form = OTPForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        if twofactor.verify_code(profile_obj.totp_secret, form.cleaned_data['code']):
            profile_obj.totp_secret = ''
            profile_obj.two_factor_enabled = False
            profile_obj.save(update_fields=['totp_secret', 'two_factor_enabled'])
            messages.success(request, 'Two-factor authentication has been disabled.')
            return redirect('profile')
        form.add_error('code', 'That code is not valid. Try again.')
    return render(request, 'accounts/two_factor_disable.html', {'form': form})


# --- Role management (admins only) -----------------------------------------

@role_required(Role.ADMIN)
def user_list(request):
    """Role management now lives in the admin dashboard."""
    return redirect('console_users')


@role_required(Role.ADMIN)
@require_POST
def user_role_update(request, pk):
    target = get_object_or_404(Profile.objects.select_related('user'), user_id=pk)
    next_url = request.POST.get('next', '')
    if not url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        next_url = reverse('console_users')
    if target.user_id == request.user.id:
        messages.error(request, "You can't change your own role, so you can't lock yourself out.")
        return redirect(next_url)
    form = RoleForm(request.POST, instance=target)
    if form.is_valid():
        form.save()
        messages.success(request, f"{target.user.username} is now {target.get_role_display()}.")
    else:
        messages.error(request, 'Choose a valid role.')
    return redirect(next_url)
