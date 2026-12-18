from django.urls import path, include
from . import views
# from .views import BlogListCreateAPIView, BlogDetailAPIView, AuthorListAPIView
from .views import BlogViewSet, AuthorViewSet, LogoutView, OfficeLocationView
from rest_framework.routers import DefaultRouter
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from drf_yasg import openapi
from drf_yasg.views import get_schema_view
from rest_framework import permissions


# ReDoc is served by drf-yasg, which bundles its own copy of the ReDoc JavaScript.
# (drf-spectacular's ReDoc page loads redoc@latest from a CDN, which is now ReDoc 3 and
# rendered blank here.) Swagger UI and the raw schema stay on drf-spectacular.
redoc_schema_view = get_schema_view(
    openapi.Info(
        title='Blog API',
        default_version='v1',
        description='REST API for Articles and Authors with Role-Based Access Control',
    ),
    public=True,
    permission_classes=(permissions.AllowAny,),
)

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
    path('covers/<int:pk>.svg', views.article_cover, name='article_cover'),
    path('blogs/<int:pk>/', views.article_detail, name='article_detail'),
    path('blogs/<int:pk>/comments/', views.add_comment, name='add_comment'),
    path('comments/<int:pk>/delete/', views.delete_comment, name='delete_comment'),
    path('blogs/<int:pk>/like/', views.like_article, name='like_article'),
    path('blogs/<int:pk>/rate/', views.rate_article, name='rate_article'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('blogs/<int:pk>/edit/', views.edit_blog, name='edit_blog'),
    path('blogs/<int:pk>/delete/', views.delete_blog, name='delete_blog'),
    # API documentation
    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),                          # raw OpenAPI (drf-spectacular)
    path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),   # Swagger UI (drf-spectacular)
    path('api/redoc/', redoc_schema_view.with_ui('redoc', cache_timeout=0), name='redoc'),     # ReDoc (drf-yasg)
    # path('blogs/', BlogListCreateAPIView.as_view(), name='blog-list-create'),
    # path('blogs/<int:pk>/', BlogDetailAPIView.as_view(), name='blog-detail'),
    # path('authors/', AuthorListAPIView.as_view(), name='author-list'),
    # Named api_logout: the site's own logout (accounts/urls.py) already owns the name 'logout'.
    path('api/logout/', LogoutView.as_view(), name='api_logout'),
    path('api/location/', OfficeLocationView.as_view(), name='api_location'),
]
