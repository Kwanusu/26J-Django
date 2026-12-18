"""JSON API behind the React admin dashboard. Every endpoint needs the `admin` role.

    GET    /api/console/stats/                     headline numbers, role split, revenue
    GET    /api/console/users/                     ?q= &role= &status=
    PATCH  /api/console/users/<id>/                {"role": ..., "is_active": ...}
    GET    /api/console/articles/                  ?q= &status=
    POST   /api/console/articles/<id>/toggle-publish/
    DELETE /api/console/articles/<id>/
    GET    /api/console/comments/                  ?q=
    DELETE /api/console/comments/<id>/
    GET    /api/console/subscribers/               ?q=
    GET    /api/console/subscribers/export/        CSV download
    DELETE /api/console/subscribers/<id>/
    GET    /api/console/payments/                  ?q= &status=   (read-only)
    GET    /api/console/activity/                  ?q= &event=
"""
import csv
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db.models import Avg, Count, Q, Sum
from django.http import HttpResponse
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import generics, permissions, serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import AuditLog, Profile, Role
from accounts.permissions import user_has_role
from blogs.engagement import with_engagement
from blogs.models import Article, Comment, Like, Rating, Subscriber
from payments.models import Payment

User = get_user_model()
TAG = ['Admin console']


class IsPlatformAdmin(permissions.BasePermission):
    """The `admin` role (or a superuser). Editors and authors get 403."""

    message = 'The admin role is required.'

    def has_permission(self, request, view):
        return user_has_role(request.user, Role.ADMIN)


class ConsoleView:
    permission_classes = [IsPlatformAdmin]


def q_param(name, description):
    return OpenApiParameter(name, str, description=description, required=False)


# --- Serializers -------------------------------------------------------------

class ConsoleUserSerializer(serializers.ModelSerializer):
    role = serializers.CharField(source='profile.role', read_only=True)
    two_factor_enabled = serializers.BooleanField(source='profile.two_factor_enabled', read_only=True)
    last_seen = serializers.DateTimeField(source='profile.last_seen', read_only=True)

    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'first_name', 'last_name', 'is_active', 'is_superuser',
                  'date_joined', 'role', 'two_factor_enabled', 'last_seen']


class ConsoleUserUpdateSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=Role.choices, required=False)
    is_active = serializers.BooleanField(required=False)


class ConsoleArticleSerializer(serializers.ModelSerializer):
    author_name = serializers.SerializerMethodField()
    like_count = serializers.IntegerField(read_only=True)
    comment_count = serializers.IntegerField(read_only=True)
    rating_count = serializers.IntegerField(read_only=True)
    average_rating = serializers.FloatField(read_only=True)

    class Meta:
        model = Article
        fields = ['id', 'title', 'author', 'author_name', 'is_published', 'published_on',
                  'like_count', 'comment_count', 'rating_count', 'average_rating']

    def get_author_name(self, obj) -> str:
        return f'{obj.author.first_name} {obj.author.last_name}'.strip()


class ConsoleCommentSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source='user.username', read_only=True)
    article_title = serializers.CharField(source='article.title', read_only=True)

    class Meta:
        model = Comment
        fields = ['id', 'body', 'username', 'article', 'article_title', 'created_at']


class ConsoleSubscriberSerializer(serializers.ModelSerializer):
    class Meta:
        model = Subscriber
        fields = ['id', 'email', 'created_at']


class ConsolePaymentSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source='user.username', read_only=True, default=None)

    class Meta:
        model = Payment
        fields = ['id', 'username', 'phone', 'amount', 'status', 'mpesa_receipt', 'result_desc',
                  'paid_at', 'created_at']


class ConsoleActivitySerializer(serializers.ModelSerializer):
    class Meta:
        model = AuditLog
        fields = ['id', 'event', 'username', 'ip_address', 'detail', 'created_at']


# --- Stats -------------------------------------------------------------------

class StatsView(ConsoleView, APIView):
    @extend_schema(tags=TAG, summary='Headline numbers for the dashboard', responses=dict)
    def get(self, request):
        now = timezone.now()
        week_ago = now - timedelta(days=7)
        role_rows = {r['role']: r['n'] for r in Profile.objects.values('role').annotate(n=Count('id'))}
        ratings = Rating.objects.aggregate(avg=Avg('stars'))
        paid = Payment.objects.filter(status=Payment.Status.SUCCESS)
        top = with_engagement(Article.objects.filter(is_published=True).select_related('author')) \
            .order_by('-like_count', '-average_rating', '-id')[:5]
        return Response({
            'users': {
                'total': User.objects.count(),
                'active': User.objects.filter(is_active=True).count(),
                'new_this_week': User.objects.filter(date_joined__gte=week_ago).count(),
                'two_factor': Profile.objects.filter(two_factor_enabled=True).count(),
                'by_role': [{'role': v, 'label': l, 'count': role_rows.get(v, 0)} for v, l in Role.choices],
            },
            'content': {
                'published': Article.objects.filter(is_published=True).count(),
                'drafts': Article.objects.filter(is_published=False).count(),
                'comments': Comment.objects.count(),
                'likes': Like.objects.count(),
                'average_rating': round(ratings['avg'], 2) if ratings['avg'] else None,
                'top_articles': ConsoleArticleSerializer(top, many=True).data,
            },
            'audience': {
                'subscribers': Subscriber.objects.count(),
                'new_subscribers_this_week': Subscriber.objects.filter(created_at__gte=week_ago).count(),
            },
            'payments': {
                'successful': paid.count(),
                'pending': Payment.objects.filter(status=Payment.Status.PENDING).count(),
                'failed': Payment.objects.filter(status__in=[Payment.Status.FAILED, Payment.Status.CANCELLED]).count(),
                'total_kes': paid.aggregate(total=Sum('amount'))['total'] or 0,
                'last_30_days_kes': paid.filter(paid_at__gte=now - timedelta(days=30))
                                        .aggregate(total=Sum('amount'))['total'] or 0,
            },
            'security': {
                'failed_logins_24h': AuditLog.objects.filter(
                    event=AuditLog.Event.LOGIN_FAILED, created_at__gte=now - timedelta(hours=24)).count(),
            },
            'recent_activity': ConsoleActivitySerializer(AuditLog.objects.all()[:8], many=True).data,
        })


# --- Users -------------------------------------------------------------------

@extend_schema_view(get=extend_schema(tags=TAG, summary='List users', parameters=[
    q_param('q', 'Match username, email or name'), q_param('role', 'admin, editor, author or viewer'),
    q_param('status', 'active or inactive')]))
class UserListView(ConsoleView, generics.ListAPIView):
    serializer_class = ConsoleUserSerializer

    def get_queryset(self):
        qs = User.objects.select_related('profile').order_by('username')
        p = self.request.query_params
        if q := p.get('q', '').strip():
            qs = qs.filter(Q(username__icontains=q) | Q(email__icontains=q)
                           | Q(first_name__icontains=q) | Q(last_name__icontains=q))
        if p.get('role') in Role.values:
            qs = qs.filter(profile__role=p['role'])
        if p.get('status') == 'active':
            qs = qs.filter(is_active=True)
        elif p.get('status') == 'inactive':
            qs = qs.filter(is_active=False)
        return qs


class UserUpdateView(ConsoleView, generics.GenericAPIView):
    serializer_class = ConsoleUserUpdateSerializer
    queryset = User.objects.select_related('profile')

    @extend_schema(tags=TAG, summary="Change a user's role or activate/deactivate them",
                   responses=ConsoleUserSerializer)
    def patch(self, request, pk):
        target = self.get_object()
        data = self.get_serializer(data=request.data)
        data.is_valid(raise_exception=True)
        changes = data.validated_data
        if target.is_superuser:
            return Response({'detail': 'Superuser accounts can only be changed in the Django admin.'},
                            status=status.HTTP_403_FORBIDDEN)
        if target == request.user:
            return Response({'detail': 'You cannot change your own role or status here.'},
                            status=status.HTTP_403_FORBIDDEN)

        if 'role' in changes:
            profile, _ = Profile.objects.get_or_create(user=target)
            if profile.role != changes['role']:
                profile.role = changes['role']
                profile.save()    # the signal syncs groups and writes the audit entry
        if 'is_active' in changes and target.is_active != changes['is_active']:
            target.is_active = changes['is_active']
            target.save(update_fields=['is_active'])
            AuditLog.objects.create(
                event=AuditLog.Event.ACCOUNT_STATUS, user=target, username=target.username,
                detail=f"{'activated' if target.is_active else 'deactivated'} by {request.user.username}")
        target = User.objects.select_related('profile').get(pk=target.pk)
        return Response(ConsoleUserSerializer(target).data)


# --- Articles ----------------------------------------------------------------

@extend_schema_view(get=extend_schema(tags=TAG, summary='List all articles, drafts included', parameters=[
    q_param('q', 'Match title or author'), q_param('status', 'published or draft')]))
class ArticleListView(ConsoleView, generics.ListAPIView):
    serializer_class = ConsoleArticleSerializer

    def get_queryset(self):
        qs = with_engagement(Article.objects.select_related('author')).order_by('-published_on', '-id')
        p = self.request.query_params
        if q := p.get('q', '').strip():
            qs = qs.filter(Q(title__icontains=q) | Q(author__first_name__icontains=q)
                           | Q(author__last_name__icontains=q))
        if p.get('status') == 'published':
            qs = qs.filter(is_published=True)
        elif p.get('status') == 'draft':
            qs = qs.filter(is_published=False)
        return qs


class ArticleTogglePublishView(ConsoleView, generics.GenericAPIView):
    serializer_class = ConsoleArticleSerializer
    queryset = Article.objects.all()

    @extend_schema(tags=TAG, summary='Publish or unpublish an article', request=None)
    def post(self, request, pk):
        article = self.get_object()
        article.is_published = not article.is_published
        article.save()          # through the model, so the publish-notification signal fires
        article = with_engagement(Article.objects.select_related('author')).get(pk=pk)
        return Response(ConsoleArticleSerializer(article).data)


@extend_schema_view(delete=extend_schema(tags=TAG, summary='Delete an article'))
class ArticleDeleteView(ConsoleView, generics.DestroyAPIView):
    queryset = Article.objects.all()
    serializer_class = ConsoleArticleSerializer


# --- Comments, subscribers, payments, activity -------------------------------

@extend_schema_view(get=extend_schema(tags=TAG, summary='List comments', parameters=[
    q_param('q', 'Match text, username or article title')]))
class CommentListView(ConsoleView, generics.ListAPIView):
    serializer_class = ConsoleCommentSerializer

    def get_queryset(self):
        qs = Comment.objects.select_related('user', 'article').order_by('-created_at')
        if q := self.request.query_params.get('q', '').strip():
            qs = qs.filter(Q(body__icontains=q) | Q(user__username__icontains=q) | Q(article__title__icontains=q))
        return qs


@extend_schema_view(delete=extend_schema(tags=TAG, summary='Delete a comment'))
class CommentDeleteView(ConsoleView, generics.DestroyAPIView):
    queryset = Comment.objects.all()
    serializer_class = ConsoleCommentSerializer


@extend_schema_view(get=extend_schema(tags=TAG, summary='List newsletter subscribers',
                                      parameters=[q_param('q', 'Match email')]))
class SubscriberListView(ConsoleView, generics.ListAPIView):
    serializer_class = ConsoleSubscriberSerializer

    def get_queryset(self):
        qs = Subscriber.objects.order_by('-created_at')
        if q := self.request.query_params.get('q', '').strip():
            qs = qs.filter(email__icontains=q)
        return qs


@extend_schema_view(delete=extend_schema(tags=TAG, summary='Remove a subscriber'))
class SubscriberDeleteView(ConsoleView, generics.DestroyAPIView):
    queryset = Subscriber.objects.all()
    serializer_class = ConsoleSubscriberSerializer


class SubscriberExportView(ConsoleView, APIView):
    @extend_schema(tags=TAG, summary='Download all subscribers as CSV', responses={(200, 'text/csv'): bytes})
    def get(self, request):
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = 'attachment; filename="subscribers.csv"'
        writer = csv.writer(response)
        writer.writerow(['email', 'subscribed_at'])
        for email, created in Subscriber.objects.order_by('created_at').values_list('email', 'created_at'):
            writer.writerow([email, created.isoformat()])
        return response


@extend_schema_view(get=extend_schema(tags=TAG, summary='List M-Pesa payments', parameters=[
    q_param('q', 'Match phone, receipt or username'), q_param('status', 'pending, success, failed or cancelled')]))
class PaymentListView(ConsoleView, generics.ListAPIView):
    serializer_class = ConsolePaymentSerializer

    def get_queryset(self):
        qs = Payment.objects.select_related('user')
        p = self.request.query_params
        if q := p.get('q', '').strip():
            qs = qs.filter(Q(phone__icontains=q) | Q(mpesa_receipt__icontains=q) | Q(user__username__icontains=q))
        if p.get('status') in Payment.Status.values:
            qs = qs.filter(status=p['status'])
        return qs


@extend_schema_view(get=extend_schema(tags=TAG, summary='Security and account activity log', parameters=[
    q_param('q', 'Match username or IP address'), q_param('event', 'login, logout, login_failed, role_changed, account_status')]))
class ActivityListView(ConsoleView, generics.ListAPIView):
    serializer_class = ConsoleActivitySerializer

    def get_queryset(self):
        qs = AuditLog.objects.all()
        p = self.request.query_params
        if p.get('event') in AuditLog.Event.values:
            qs = qs.filter(event=p['event'])
        if q := p.get('q', '').strip():
            qs = qs.filter(Q(username__icontains=q) | Q(ip_address__icontains=q))
        return qs
