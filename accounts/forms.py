from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from config.images import ImageUploadFormMixin, image_form_field

from .models import Profile

User = get_user_model()


class LoginForm(AuthenticationForm):
    """Login form that accepts a username or an email address."""

    username = forms.CharField(
        label="Username or email",
        widget=forms.TextInput(attrs={"autofocus": True}),
    )


class RegisterForm(UserCreationForm):
    """Built-in UserCreationForm plus a required, unique email address."""

    email = forms.EmailField(required=True)

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "email")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['password2'].label = 'Confirm password'

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data["email"]
        if commit:
            user.save()
        return user


class ProfileForm(ImageUploadFormMixin, forms.ModelForm):
    """Lets a user edit their own name, email and profile details."""

    first_name = forms.CharField(max_length=150, required=False)
    last_name = forms.CharField(max_length=150, required=False)
    email = forms.EmailField()
    avatar = image_form_field("Profile photo")
    image_fields = ("avatar",)

    class Meta:
        model = Profile
        fields = ("avatar", "bio", "phone")
        widgets = {"bio": forms.Textarea(attrs={"rows": 4})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        user = self.instance.user
        self.fields["first_name"].initial = user.first_name
        self.fields["last_name"].initial = user.last_name
        self.fields["email"].initial = user.email
        self.order_fields(["avatar", "remove_avatar", "first_name", "last_name", "email", "bio", "phone"])

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        clash = User.objects.filter(email__iexact=email).exclude(pk=self.instance.user_id)
        if clash.exists():
            raise forms.ValidationError("Another account already uses this email.")
        return email

    def save(self, commit=True):
        profile = super().save(commit=commit)
        user = profile.user
        user.first_name = self.cleaned_data["first_name"]
        user.last_name = self.cleaned_data["last_name"]
        user.email = self.cleaned_data["email"]
        if commit:
            user.save()
        return profile


class OTPForm(forms.Form):
    """Six-digit code from the authenticator app."""

    code = forms.CharField(
        label="Authentication code",
        max_length=8,
        widget=forms.TextInput(attrs={
            "autofocus": True,
            "autocomplete": "one-time-code",
            "inputmode": "numeric",
            "placeholder": "123456",
        }),
    )


class RoleForm(forms.ModelForm):
    """Used by admins to change a user's role."""

    class Meta:
        model = Profile
        fields = ("role",)
