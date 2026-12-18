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
from drf_spectacular.utils import OpenApiResponse, extend_schema
from drf_yasg.utils import swagger_auto_schema
from rest_framework import permissions, serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from .models import Profile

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
