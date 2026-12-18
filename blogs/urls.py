from django.urls import path, include
from . import views
# from .views import BlogListCreateAPIView, BlogDetailAPIView, AuthorListAPIView
from .views import BlogViewSet, AuthorViewSet, LogoutView
from rest_framework.routers import DefaultRouter
from drf_spectacular.views import SpectacularAPIView, SpectacularRedocView, SpectacularSwaggerView


router = DefaultRouter()
router.register(r'blogs', BlogViewSet, basename='blogs')
router.register(r'authors', AuthorViewSet, basename='authors')


urlpatterns = [
    path('v1/', include(router.urls)),
    path("", views.home, name="home"),
    path('about/', views.about, name='about'),
    path('contact/', views.contact, name='contact'),
    path('counter/', views.counter, name='counter'),
    path('subscribe/', views.subscribe, name='subscribe'),
    path('blogs/add/', views.add_blog, name='add_blog'),
    path('blogs/<int:pk>/', views.article_detail, name='article_detail'),
    path('blogs/<int:pk>/comments/', views.add_comment, name='add_comment'),
    path('comments/<int:pk>/delete/', views.delete_comment, name='delete_comment'),
    path('blogs/<int:pk>/like/', views.like_article, name='like_article'),
    path('blogs/<int:pk>/rate/', views.rate_article, name='rate_article'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('blogs/<int:pk>/edit/', views.edit_blog, name='edit_blog'),
    path('blogs/<int:pk>/delete/', views.delete_blog, name='delete_blog'),
    # API documentation (drf-spectacular): one OpenAPI schema, two ways to read it.
    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),                                # raw OpenAPI (YAML/JSON)
    path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),         # Swagger UI: try requests
    path('api/redoc/', SpectacularRedocView.as_view(url_name='schema'), name='redoc'),               # ReDoc: clean reference
    # path('blogs/', BlogListCreateAPIView.as_view(), name='blog-list-create'),
    # path('blogs/<int:pk>/', BlogDetailAPIView.as_view(), name='blog-detail'),
    # path('authors/', AuthorListAPIView.as_view(), name='author-list'),
    # Named api_logout: the site's own logout (accounts/urls.py) already owns the name 'logout'.
    path('api/logout/', LogoutView.as_view(), name='api_logout'),
]
