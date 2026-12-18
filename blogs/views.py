from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.shortcuts import get_object_or_404, redirect, render
from config.emailing import send_templated_email
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.views.decorators.http import require_POST
from accounts.decorators import role_required
from accounts.models import Role
from accounts.permissions import user_has_role
from django.contrib.auth.views import redirect_to_login
from django.http import Http404, HttpResponse, HttpResponseBadRequest
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils import timezone
import datetime
from .covers import cover_svg
from .engagement import attach_user_state, with_engagement
from .models import Article, Author, Comment, Food, Like, Rating
from django.contrib import messages
from django.db.models import Q, Sum
from .forms import BlogForm, CommentForm
from rest_framework import viewsets, permissions
from rest_framework.views import APIView 
from rest_framework.response import Response
from .serializers import AuthorSerializer, ArticleSerializer
from drf_yasg.utils import swagger_auto_schema
from drf_spectacular.utils import extend_schema, extend_schema_view, OpenApiParameter, OpenApiResponse
from rest_framework import status, exceptions
from django.db import IntegrityError
from rest_framework.pagination import PageNumberPagination
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework import serializers
from rest_framework.permissions import AllowAny


# Create your views here.

STAR_VALUES = (1, 2, 3, 4, 5)


class StandardPagination(PageNumberPagination):
    """Allow clients to pass ?page_size= up to `max_page_size`"""
    page_size = 10
    page_size_query_param = "page_size"
    max_page_size = 50

def user_in_group(user, group_name):
    """"Helper function to check whether an authenticated user belongs to a django group"""
    return bool(
        user
        and user.is_authenticated
        and user.groups.filter(name=group_name).exists()
    )
    
class ArticlePermission(permissions.BasePermission):
    """
    Role-Based Access Control for Article endpoints:
    - Anonymous / anyone: read-only (GET, HEAD, OPTIONS) on public endpoints.
    - 'Editor' group or staff (is_staff): full read/write/delete access.
    - 'Author' group: can create articles; can edit/delete only their own articles.
    - 'Viewer' group (or other authenticated users): read-only access.
    """
    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True
        
        user = request.user
        if not user or not user.is_authenticated:   
            return False  
        
        if user.is_staff or user_in_group(user, "Editor"):
            return True
        
        if user_in_group(user, "Author"):
            return view.action in { "create", "update", "partial_update", "destroy"} 
        return False  
    
    def has_object_permission(self, request, view, obj):
        # Read-only requests on a specific object are allowed.
        if request.method in permissions.SAFE_METHODS:
            return True

        user = request.user
        if not user or not user.is_authenticated:
            return False

        # Staff/Admins and Editors can modify or delete any article.
        if user.is_staff or user_in_group(user, "Editor"):
            return True

        # Authors can modify/delete only articles they own.
        # Adjust this lookup if your Author model links to User differently (e.g. obj.author.user).
        if user_in_group(user, "Author"):
            author_user = getattr(obj.author, "user", None)
            return author_user == user

        return False


class StaffOrReadOnlyPermission(permissions.BasePermission):
    """Allow read-only access to anyone, but restrict writes to staff or Editors."""

    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and (user.is_staff or user_in_group(user, "Editor"))
        )    

def article_cover(request, pk):
    """Generated cover art (SVG) for an article. It depends only on the title, so it can be cached hard."""
    title = Article.objects.filter(pk=pk).values_list('title', flat=True).first()
    if title is None:
        raise Http404
    response = HttpResponse(cover_svg(f'{pk}:{title}'), content_type='image/svg+xml')
    response['Cache-Control'] = 'public, max-age=86400'
    return response


def home(request):
    """Homepage: proves the request -> URL -> View -> response cycle works.
    """
    articles = with_engagement(
        Article.objects.filter(is_published=True).select_related('author').order_by('-published_on', '-id')
    )
    context = {
        'articles': attach_user_state(articles, request.user),
        'star_values': STAR_VALUES,
        'next': request.get_full_path(),
    }
    return render(request, 'home.html', context)

def can_delete_comment(user, comment):
    """Authors of a comment and moderators (admin, editor) may delete it."""
    return user.is_authenticated and (
        comment.user_id == user.id or user_has_role(user, Role.ADMIN, Role.EDITOR)
    )


def article_detail(request, pk):
    """Full article with the same like/rating icons as the home cards.

    Drafts are only visible to people who may edit them (preview).
    """
    return _render_article(request, pk)


def _render_article(request, pk, comment_form=None, status=200):
    article = get_object_or_404(with_engagement(Article.objects.select_related('author')), pk=pk)
    is_preview = not article.is_published
    if is_preview and not (request.user.is_authenticated and can_edit_article(request.user, article)):
        raise Http404
    article = attach_user_state([article], request.user)[0]
    comments = list(article.comments.select_related('user__profile'))
    for comment in comments:
        comment.can_delete = can_delete_comment(request.user, comment)
    more = Article.objects.filter(is_published=True).exclude(pk=pk).select_related('author').order_by('-published_on', '-id')[:3]
    return render(request, 'article_detail.html', {
        'article': article,
        'is_preview': is_preview,
        'can_edit': request.user.is_authenticated and can_edit_article(request.user, article),
        'reading_minutes': max(1, round(len(article.body.split()) / 200)),
        'more_articles': more,
        'star_values': STAR_VALUES,
        'next': reverse('article_detail', args=[pk]),
        'comments': comments,
        'comment_form': comment_form or CommentForm(),
    }, status=status)


@require_POST
def add_comment(request, pk):
    if not request.user.is_authenticated:
        return redirect_to_login(reverse('article_detail', args=[pk]) + '#comments')
    article = get_object_or_404(Article, pk=pk, is_published=True)
    form = CommentForm(request.POST)
    if not form.is_valid():
        return _render_article(request, pk, comment_form=form, status=400)
    Comment.objects.create(article=article, user=request.user, body=form.cleaned_data['body'])
    messages.success(request, 'Your comment was posted.')
    return redirect(reverse('article_detail', args=[pk]) + '#comments')


@require_POST
def delete_comment(request, pk):
    if not request.user.is_authenticated:
        return redirect_to_login(reverse('home'))
    comment = get_object_or_404(Comment.objects.select_related('article'), pk=pk)
    if not can_delete_comment(request.user, comment):
        raise PermissionDenied
    article_pk = comment.article_id
    comment.delete()
    messages.success(request, 'Comment deleted.')
    return redirect(reverse('article_detail', args=[article_pk]) + '#comments')


def _is_valid_email(value):
    try:
        validate_email(value)
    except ValidationError:
        return False
    return True


def about(request):
    return render(request, 'about.html')

def contact(request):
    
    submitted_name = None
    
    if request.method == 'POST':
        submitted_name = request.POST.get('name', '').strip()
        email = request.POST.get('email', '').strip()
        message = request.POST.get('message', '').strip()
        
        if not (submitted_name and email and message):
            confirmation = "Please fill in your name, email and message before submitting."
        elif not _is_valid_email(email):
            confirmation = "Please enter a valid email address."
        else:
            # 1) deliver the message to the site owner (Reply goes straight to the visitor)
            context_email = {'name': submitted_name, 'email': email, 'message': message}
            delivered = send_templated_email(
                f'Contact form: {submitted_name}', 'contact_message',
                settings.CONTACT_RECIPIENT, context_email, reply_to=[email])
            # 2) acknowledge to the visitor
            if delivered:
                send_templated_email('We received your message', 'contact_ack', email, context_email)
                confirmation = f"Thank you, {submitted_name}. Your message has been sent and we emailed you a copy."
            else:
                confirmation = "Sorry, we couldn't send your message right now. Please try again later."
    else: 
        confirmation = None           
    context = {
        'Message':"Welcome to our blogs app. Need assistance? Please reach us on +254725439354",
        'fruits': ['avocados', 'peach', 'pears', 'pineapple'],
        'confirmation': confirmation,
        'submitted_name': submitted_name,
        'date_of_birth': datetime.date(2026, 10, 25),
        'today_date': timezone.now(),
        # Google Maps: the template draws the map from these values.
        'maps_api_key': settings.GOOGLE_MAPS_API_KEY,
        'office': {
            'name': settings.OFFICE_NAME,
            'address': settings.OFFICE_ADDRESS,
            'lat': settings.OFFICE_LAT,
            'lng': settings.OFFICE_LNG,
        },
        }
    
    
    
    
    return render (request, 'contact.html', context)

def counter(request):
    """
    Display today's food items, total calories and create food items
    """
    today = timezone.localdate()
    
    if request.method == "POST":
        action = request.POST.get("action", "add")
        if action == "reset":
            Food.objects.filter(consumed_on=today).delete()
        elif action == "remove":
            Food.objects.filter(pk=request.POST.get("food_id") or 0, consumed_on=today).delete()
        else:
            name = request.POST.get("name", "").strip()
            calories_count = request.POST.get("calories", "").strip()

            try:
                calories = int(calories_count)
            except ValueError:
                calories = 0

            if name and calories > 0:
                Food.objects.create(
                    name=name,
                    calories=calories,
                    consumed_on=today,
                )
        return redirect('counter')
    items = Food.objects.filter(consumed_on=today)
    total_calories = items.aggregate(total=Sum('calories'))["total"] or 0
    
    context = {
        "items": items,
        "total_calories": total_calories,
        "today": today
    } 
            
    return render(request, 'calories.html', context)  

from .models import Subscriber

def subscribe(request):
    if request.method == 'POST':
        email = request.POST.get('email', '').strip().lower()   # .get(): a missing field is not a crash
        if not email or not _is_valid_email(email):
            messages.error(request, 'Please enter a valid email address.')
        else:
            # get_or_create is atomic on the unique column, so two simultaneous
            # sign-ups cannot both pass an "exists?" check and then crash on save.
            _, created = Subscriber.objects.get_or_create(email=email)
            if not created:
                messages.error(request, 'You are already subscribed.')
            else:
                send_templated_email('Welcome aboard', 'welcome', email)
                messages.success(request, 'Thank you for subscribing!')
                return redirect('subscribe')
    return render(request, 'subscribe.html')    



def author_profile_for(user):
    """The Author row for a user, created on first use."""
    author = Author.objects.filter(user=user).first()
    if author is None:
        author = Author.objects.create(
            user=user,
            first_name=user.first_name or user.username,
            last_name=user.last_name,
            email=user.email or f"{user.username}@users.invalid",
        )
    return author


def can_edit_article(user, article):
    """Admins/editors may edit anything; authors only their own articles."""
    if user_has_role(user, Role.ADMIN, Role.EDITOR):
        return True
    return user_has_role(user, Role.AUTHOR) and article.author.user_id == user.id


@role_required(Role.ADMIN, Role.EDITOR, Role.AUTHOR)
def add_blog(request):
    if request.method == 'POST':
        form = BlogForm(request.POST, request.FILES, user=request.user)
        if form.is_valid():
            blog = form.save(commit=False)
            if form.restrict_to_user:
                blog.author = author_profile_for(request.user)
            blog.save()
            return redirect('dashboard')
    else:
        form = BlogForm(user=request.user)
    return render(request, 'add_blog.html', {'form': form})


@login_required
def dashboard(request):
    """Role-aware article list: staff see everything, authors their own, viewers the published ones."""
    user = request.user
    articles = Article.objects.select_related('author').order_by('-published_on', '-id')
    if user_has_role(user, Role.ADMIN, Role.EDITOR):
        scope = "All articles"
    elif user_has_role(user, Role.AUTHOR):
        articles = articles.filter(author__user=user)
        scope = "My articles"
    else:
        articles = articles.filter(is_published=True)
        scope = "Published articles"
    rows = [(article, can_edit_article(user, article)) for article in articles]
    return render(request, 'dashboard.html', {'rows': rows, 'scope': scope})


@role_required(Role.ADMIN, Role.EDITOR, Role.AUTHOR)
def edit_blog(request, pk):
    article = get_object_or_404(Article.objects.select_related('author'), pk=pk)
    if not can_edit_article(request.user, article):
        raise PermissionDenied
    form = BlogForm(request.POST or None, request.FILES or None, instance=article, user=request.user)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Article updated.')
        return redirect('dashboard')
    return render(request, 'add_blog.html', {'form': form, 'heading': 'Edit Blog'})


@role_required(Role.ADMIN, Role.EDITOR, Role.AUTHOR)
@require_POST
def delete_blog(request, pk):
    article = get_object_or_404(Article.objects.select_related('author'), pk=pk)
    if not can_edit_article(request.user, article):
        raise PermissionDenied
    article.delete()
    messages.success(request, 'Article deleted.')
    return redirect('dashboard')


def _engagement_response(request, article_pk):
    """Answer a like/rate request: the refreshed widget for fetch(), a redirect otherwise."""
    article = attach_user_state(
        with_engagement(Article.objects.filter(pk=article_pk)), request.user
    )[0]
    next_url = request.POST.get('next') or reverse('home')
    if request.headers.get('x-requested-with') == 'XMLHttpRequest':
        return render(request, 'includes/engagement.html', {
            'article': article, 'next': next_url, 'star_values': STAR_VALUES,
        })
    if not url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        next_url = reverse('home')
    return redirect(next_url)


def _login_needed(request):
    """Anonymous like/rate attempts: 401 for fetch(), login redirect otherwise."""
    if request.headers.get('x-requested-with') == 'XMLHttpRequest':
        return HttpResponse(status=401)
    return redirect_to_login(request.POST.get('next') or reverse('home'))


@require_POST
def like_article(request, pk):
    """Toggle the current user's like on a published article."""
    if not request.user.is_authenticated:
        return _login_needed(request)
    article = get_object_or_404(Article, pk=pk, is_published=True)
    like, created = Like.objects.get_or_create(user=request.user, article=article)
    if not created:
        like.delete()
    return _engagement_response(request, article.pk)


@require_POST
def rate_article(request, pk):
    """Set the user's 1-5 star rating; clicking their current rating again removes it."""
    if not request.user.is_authenticated:
        return _login_needed(request)
    article = get_object_or_404(Article, pk=pk, is_published=True)
    try:
        stars = int(request.POST.get('stars', ''))
    except ValueError:
        return HttpResponseBadRequest('stars must be a number from 1 to 5')
    if stars not in STAR_VALUES:
        return HttpResponseBadRequest('stars must be a number from 1 to 5')
    existing = Rating.objects.filter(user=request.user, article=article).first()
    if existing and existing.stars == stars:
        existing.delete()
    else:
        Rating.objects.update_or_create(user=request.user, article=article, defaults={'stars': stars})
    return _engagement_response(request, article.pk)


# class BlogListCreateAPIView(APIView):
#     def get(self, request):
#         blogs = Article.objects.select_related('author').all()
#         serializers = ArticleSerializer(blogs, many=True)
#         return Response(serializers.data)
#     def post(self, request):
#         serializer = ArticleSerializer(data=request.data)
#         if serializer.is_valid():
#             try:
#                 serializer.save()
#                 return Response(serializer.data, status=status.HTTP_201_CREATED)
#             except IntegrityError:
#                 return Response({"detail": "Invalid data."}, status=status.HTTP_409_CONFLICT)
#         return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

# class BlogDetailAPIView(APIView):
#     def get_object(self, pk):
#         try:
#             return Article.objects.get(pk=pk)
#         except Article.DoesNotExist:
#             raise exceptions.NotFound(f"Blog with ID {pk} not found.")

#     def get(self, request, pk):
#         blog = self.get_object(pk)
#         serializer = ArticleSerializer(blog)
#         return Response(serializer.data)

#     def put(self, request, pk):
#         blog = self.get_object(pk)
#         serializer = ArticleSerializer(blog, data=request.data)
#         if serializer.is_valid():
#             try:
#                 serializer.save()
#                 return Response(serializer.data)
#             except IntegrityError:
#                 return Response({"detail": "Invalid data."}, status=status.HTTP_409_CONFLICT)
#         return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

#     def delete(self, request, pk):
#         blog = self.get_object(pk)
#         blog.delete()
#         return Response(status=status.HTTP_204_NO_CONTENT)

# class AuthorListAPIView(APIView):
#     def get(self, request):
#         authors = Author.objects.all()
#         serializer = AuthorSerializer(authors, many=True)
#         return Response(serializer.data)

PAGINATION_PARAMS = [
    OpenApiParameter("page", int, description="Page number."),
    OpenApiParameter("page_size", int, description="Items per page (default 10, max 50)."),
]


@extend_schema_view(
    list=extend_schema(
        summary="List blogs",
        description="Paginated list of articles. Public: no authentication required.",
        parameters=PAGINATION_PARAMS,
    ),
    retrieve=extend_schema(summary="Retrieve a blog", description="Get a single article by ID. Public."),
    create=extend_schema(
        summary="Create a blog",
        description="Requires an authenticated user in the **Author** or **Editor** group, or staff. "
                    "If the user has an Author profile, it is set as the article's author.",
    ),
    update=extend_schema(
        summary="Replace a blog",
        description="Editors/staff can update any article; Authors only their own.",
    ),
    partial_update=extend_schema(
        summary="Partially update a blog",
        description="Editors/staff can update any article; Authors only their own.",
    ),
    destroy=extend_schema(
        summary="Delete a blog",
        description="Editors/staff can delete any article; Authors only their own.",
    ),
)
@extend_schema(tags=["Blogs"])
class BlogViewSet(viewsets.ModelViewSet):
    """
    A viewset that automatically provides `list`, `create`, `retrieve`,
    `update` and `destroy` actions for Blogs.
    """
    queryset = with_engagement(Article.objects.select_related('author').all())
    serializer_class = ArticleSerializer
    permission_classes = [ArticlePermission]
    pagination_class = StandardPagination

    def get_queryset(self):
        """Drafts are private: the public sees published articles only.

        Staff and Editors see everything; an Author also sees their own drafts.
        """
        queryset = super().get_queryset()
        user = self.request.user
        if user.is_authenticated and (user.is_staff or user_in_group(user, "Editor")):
            return queryset
        visible = Q(is_published=True)
        if user.is_authenticated:
            visible |= Q(author__user=user)
        return queryset.filter(visible)

    def perform_create(self, serializer):
        author_profile = Author.objects.filter(user=self.request.user).first()
        if author_profile:
            serializer.save(author=author_profile)    # authors always write as themselves
        elif 'author' in serializer.validated_data:
            serializer.save()                         # editors/staff may name the author
        else:
            raise serializers.ValidationError({'author': 'This field is required.'})


@extend_schema_view(
    list=extend_schema(
        summary="List authors",
        description="Paginated list of authors. Public.",
        parameters=PAGINATION_PARAMS,
    ),
    retrieve=extend_schema(summary="Retrieve an author", description="Get a single author by ID. Public."),
    create=extend_schema(summary="Create an author", description="Staff or **Editor** group only."),
    update=extend_schema(summary="Replace an author", description="Staff or **Editor** group only."),
    partial_update=extend_schema(summary="Partially update an author", description="Staff or **Editor** group only."),
    destroy=extend_schema(summary="Delete an author", description="Staff or **Editor** group only."),
)
@extend_schema(tags=["Authors"])
class AuthorViewSet(viewsets.ModelViewSet):
    queryset = Author.objects.all()    
    serializer_class = AuthorSerializer
    permission_classes = [StaffOrReadOnlyPermission]
    pagination_class = StandardPagination


class OfficeLocationSerializer(serializers.Serializer):
    name = serializers.CharField()
    address = serializers.CharField()
    lat = serializers.FloatField()
    lng = serializers.FloatField()
    directions_url = serializers.URLField(help_text='Opens Google Maps directions to the office (needs no API key).')


class OfficeLocationView(APIView):
    permission_classes = [AllowAny]
    serializer_class = OfficeLocationSerializer

    @extend_schema(
        tags=["Maps"],
        summary="Office location (Google Maps)",
        description="The coordinates behind the contact-page map. A separate front end can feed `lat`/`lng` to its own "
                    "Google Map. The Maps API key is not returned: configure it in the front end, restricted by referrer.",
        responses=OfficeLocationSerializer,
    )
    @swagger_auto_schema(tags=["Maps"], operation_summary="Office location (Google Maps)",
                         operation_description="Coordinates behind the contact-page map.",
                         responses={200: OfficeLocationSerializer})
    def get(self, request):
        return Response({
            'name': settings.OFFICE_NAME,
            'address': settings.OFFICE_ADDRESS,
            'lat': settings.OFFICE_LAT,
            'lng': settings.OFFICE_LNG,
            'directions_url': f'https://www.google.com/maps/dir/?api=1&destination={settings.OFFICE_LAT},{settings.OFFICE_LNG}',
        })


class LogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField()


class LogoutView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        tags=["Auth"],
        summary="Log out (blacklist a refresh token)",
        description="Send the refresh token to invalidate it. The access token simply expires (15 minutes).",
        request=LogoutSerializer,
        responses={205: None, 400: OpenApiResponse(description="Invalid or expired refresh token.")},
    )
    def post(self, request):
        serializer = LogoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        refresh_token = serializer.validated_data["refresh"]

        try:
            token = RefreshToken(refresh_token)
            token.blacklist()

            return Response(
                {"detail": "Successfully logged out."},
                status=status.HTTP_205_RESET_CONTENT
            )

        except TokenError:
            return Response(
                {"detail": "Invalid or expired refresh token."},
                status=status.HTTP_400_BAD_REQUEST
            )