"""JSON API for "Sign in with Google" (documented in Swagger UI and ReDoc).

    POST /api/auth/google/    exchange a Google ID token for this site's JWTs

The website itself uses the browser redirect flow from django-allauth
(/accounts/google/login/). This endpoint is for a separate front end (a React/Vue
app, a mobile app) that signs the user in with Google's own button/SDK, receives an
*ID token* from Google, and sends it here.
"""
import logging

import requests
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from drf_spectacular.utils import OpenApiResponse, extend_schema
from drf_yasg.utils import swagger_auto_schema
from rest_framework import exceptions, permissions, serializers, status
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView as BaseTokenObtainPairView

from .models import Profile, Role

logger = logging.getLogger(__name__)
User = get_user_model()

TOKENINFO_URL = 'https://oauth2.googleapis.com/tokeninfo'
GOOGLE_ISSUERS = {'accounts.google.com', 'https://accounts.google.com'}


class GoogleLoginRequestSerializer(serializers.Serializer):
    id_token = serializers.CharField(help_text='The `credential` / ID token Google gives your front end after sign-in.')


class UserSummarySerializer(serializers.Serializer):
    id = serializers.IntegerField()
    username = serializers.CharField()
    email = serializers.EmailField()


class TokenPairResponseSerializer(serializers.Serializer):
    access = serializers.CharField(help_text='Send as `Authorization: Bearer <access>` (valid 15 minutes).')
    refresh = serializers.CharField(help_text='Exchange at /api/token/refresh/ for a new access token (valid 7 days).')
    user = UserSummarySerializer()


def verify_google_id_token(raw_token):
    """Ask Google to validate the token, then check it was issued for *our* app. Returns its claims or None."""
    try:
        response = requests.get(TOKENINFO_URL, params={'id_token': raw_token}, timeout=10)
    except requests.RequestException:
        logger.exception('Google tokeninfo request failed')
        raise
    if response.status_code != 200:
        return None
    claims = response.json()
    if claims.get('aud') != settings.GOOGLE_CLIENT_ID:       # a token minted for a different app must be refused
        return None
    if claims.get('iss') not in GOOGLE_ISSUERS:
        return None
    if str(claims.get('email_verified')).lower() != 'true' or not claims.get('email'):
        return None
    return claims


def _unique_username(email):
    base = email.split('@')[0][:140] or 'user'
    username, n = base, 1
    while User.objects.filter(username__iexact=username).exists():
        n += 1
        username = f'{base}{n}'
    return username


class GoogleLoginView(APIView):
    authentication_classes = []
    permission_classes = [permissions.AllowAny]
    serializer_class = GoogleLoginRequestSerializer     # for the docs generators

    @extend_schema(
        tags=['Auth'],
        summary='Sign in with Google (ID token to JWT)',
        description=(
            'Send the Google **ID token** your front end received. We ask Google to validate it, check that it was '
            'issued for this site (`GOOGLE_CLIENT_ID`) and that the email is verified, then find or create the user '
            'and return a normal JWT pair. Accounts with two-factor authentication enabled must sign in on the '
            'website (`403`), so 2FA cannot be bypassed through this endpoint.'
        ),
        request=GoogleLoginRequestSerializer,
        responses={
            200: TokenPairResponseSerializer,
            400: OpenApiResponse(description='Missing id_token.'),
            401: OpenApiResponse(description='Google rejected the token, or it is for another app / unverified email.'),
            403: OpenApiResponse(description='Account disabled, or two-factor authentication is enabled.'),
            503: OpenApiResponse(description='Google sign-in is not configured, or Google could not be reached.'),
        },
    )
    @swagger_auto_schema(
        tags=['Auth'], operation_summary='Sign in with Google (ID token to JWT)',
        operation_description='Exchange a Google ID token for access and refresh JWTs. 2FA accounts must use the website.',
        request_body=GoogleLoginRequestSerializer, responses={200: TokenPairResponseSerializer},
    )
    def post(self, request):
        serializer = GoogleLoginRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if not settings.GOOGLE_CLIENT_ID:
            return Response({'detail': 'Google sign-in is not configured.'}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        try:
            claims = verify_google_id_token(serializer.validated_data['id_token'])
        except requests.RequestException:
            return Response({'detail': 'Could not reach Google. Please try again.'}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        if claims is None:
            return Response({'detail': 'Invalid Google token.'}, status=status.HTTP_401_UNAUTHORIZED)

        email = claims['email'].lower()
        user = User.objects.filter(email__iexact=email).first()
        if user is None:
            user = User(username=_unique_username(email), email=email,
                        first_name=claims.get('given_name', '')[:150], last_name=claims.get('family_name', '')[:150])
            user.set_unusable_password()      # Google users have no site password until they set one
            user.save()                       # the post_save signal creates their Profile
        if not user.is_active:
            return Response({'detail': 'This account is disabled.'}, status=status.HTTP_403_FORBIDDEN)
        profile = Profile.objects.filter(user=user).first()
        if profile and profile.two_factor_enabled:
            return Response({'detail': 'Two-factor authentication is enabled for this account. Please sign in on the website.'},
                            status=status.HTTP_403_FORBIDDEN)

        refresh = RefreshToken.for_user(user)
        return Response({'access': str(refresh.access_token), 'refresh': str(refresh),
                         'user': {'id': user.pk, 'username': user.get_username(), 'email': user.email}})


class TwoFactorAwareTokenObtainPairSerializer(TokenObtainPairSerializer):
    """Password login that cannot be used to skip two-factor authentication.

    simplejwt only checks the password. Without this, an account with 2FA enabled
    could obtain tokens (and so use the whole API) with its password alone.
    """

    def validate(self, attrs):
        data = super().validate(attrs)       # raises 401 for a wrong password
        profile = Profile.objects.filter(user=self.user).first()
        if profile and profile.two_factor_enabled:
            raise exceptions.PermissionDenied(
                'Two-factor authentication is enabled for this account. Please sign in on the website.')
        return data


class TokenObtainPairView(BaseTokenObtainPairView):
    """POST /api/token/: username (or email) and password for an access + refresh token pair."""
    serializer_class = TwoFactorAwareTokenObtainPairSerializer


class MeView(APIView):
    """GET /api/me/: who the token belongs to, and their role (the React app shows admin links from this)."""

    @extend_schema(tags=['Auth'], summary='The signed-in user and their role', responses=dict)
    def get(self, request):
        user = request.user
        profile = Profile.objects.filter(user=user).first()
        role = 'admin' if user.is_superuser else (profile.role if profile else Role.VIEWER)
        return Response({
            'id': user.id, 'username': user.username, 'first_name': user.first_name,
            'last_name': user.last_name, 'role': role, 'is_admin': role == Role.ADMIN,
            'is_staff': user.is_staff,
        })


class ProfileSerializer(serializers.Serializer):
    """The signed-in user's own details. Role, username and 2FA status are shown but cannot be changed here."""

    username = serializers.CharField(read_only=True)
    role = serializers.CharField(read_only=True)
    two_factor_enabled = serializers.BooleanField(read_only=True)
    avatar_url = serializers.CharField(read_only=True, allow_null=True)
    date_joined = serializers.DateTimeField(read_only=True)
    first_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    last_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    email = serializers.EmailField(required=False)
    bio = serializers.CharField(required=False, allow_blank=True, max_length=5000)
    phone = serializers.CharField(required=False, allow_blank=True, max_length=20)

    def validate_email(self, value):
        value = value.strip().lower()
        if User.objects.filter(email__iexact=value).exclude(pk=self.context['user'].pk).exists():
            raise serializers.ValidationError('Another account already uses this email.')
        return value


def profile_payload(user):
    profile, _ = Profile.objects.get_or_create(user=user)
    role = 'admin' if user.is_superuser else profile.role
    return {
        'username': user.get_username(), 'first_name': user.first_name, 'last_name': user.last_name,
        'email': user.email, 'bio': profile.bio, 'phone': profile.phone, 'role': role,
        'two_factor_enabled': profile.two_factor_enabled, 'avatar_url': profile.avatar_url,
        'date_joined': user.date_joined,
    }


class ProfileView(APIView):
    """GET/PATCH /api/profile/: the signed-in user's own profile (the React app's "My profile" page)."""

    @extend_schema(tags=['Auth'], summary='Your profile', responses=ProfileSerializer)
    @swagger_auto_schema(tags=['Auth'], operation_summary='Your profile', responses={200: ProfileSerializer})
    def get(self, request):
        return Response(ProfileSerializer(profile_payload(request.user)).data)

    @extend_schema(
        tags=['Auth'], summary='Update your profile',
        description='Send only the fields to change: `first_name`, `last_name`, `email`, `bio`, `phone`. '
                    'Role, username and two-factor status cannot be changed here.',
        request=ProfileSerializer, responses={200: ProfileSerializer, 400: OpenApiResponse(description='Validation errors, per field.')},
    )
    @swagger_auto_schema(tags=['Auth'], operation_summary='Update your profile',
                         request_body=ProfileSerializer, responses={200: ProfileSerializer})
    def patch(self, request):
        serializer = ProfileSerializer(data=request.data, partial=True, context={'user': request.user})
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        user = request.user
        profile, _ = Profile.objects.get_or_create(user=user)
        user_fields = [f for f in ('first_name', 'last_name', 'email') if f in data]
        for field in user_fields:
            setattr(user, field, data[field])
        profile_fields = [f for f in ('bio', 'phone') if f in data]
        for field in profile_fields:
            setattr(profile, field, data[field])
        if user_fields:
            user.save(update_fields=user_fields)
        if profile_fields:
            profile.save(update_fields=profile_fields)
        return Response(ProfileSerializer(profile_payload(user)).data)


class RegisterSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, style={'input_type': 'password'})

    def validate_username(self, value):
        value = value.strip()
        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError('That username is taken.')
        return value

    def validate_email(self, value):
        value = value.strip().lower()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError('An account with this email already exists.')
        return value

    def validate(self, attrs):
        candidate = User(username=attrs['username'], email=attrs['email'])
        try:
            validate_password(attrs['password'], candidate)     # the same rules as the website's sign-up form
        except DjangoValidationError as error:
            raise serializers.ValidationError({'password': list(error.messages)})
        return attrs


class RegisterView(APIView):
    """POST /api/auth/register/: create a reader account and sign it in."""

    authentication_classes = []
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'register'
    serializer_class = RegisterSerializer

    @extend_schema(
        tags=['Auth'], summary='Create an account (returns JWTs)',
        description='Creates a user with the `viewer` role and returns a JWT pair, so the client is signed in at once. '
                    'The password must pass the same validators as the website. Limited per IP address (`429`).',
        request=RegisterSerializer,
        responses={201: TokenPairResponseSerializer, 400: OpenApiResponse(description='Validation errors, per field.'),
                   429: OpenApiResponse(description='Too many sign-ups from this address.')},
    )
    @swagger_auto_schema(tags=['Auth'], operation_summary='Create an account (returns JWTs)',
                         request_body=RegisterSerializer, responses={201: TokenPairResponseSerializer})
    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        user = User.objects.create_user(data['username'], data['email'], data['password'])   # signal creates the Profile
        refresh = RefreshToken.for_user(user)
        return Response({'access': str(refresh.access_token), 'refresh': str(refresh),
                         'user': {'id': user.pk, 'username': user.get_username(), 'email': user.email}},
                        status=status.HTTP_201_CREATED)
