from django.urls import path

from . import views

urlpatterns = [
    path('', views.home, name='console_home'),
    path('users/', views.users, name='console_users'),
    path('users/<int:pk>/active/', views.user_toggle_active, name='console_user_toggle_active'),
    path('articles/', views.articles, name='console_articles'),
    path('articles/<int:pk>/publish/', views.article_toggle_publish, name='console_article_toggle_publish'),
    path('articles/<int:pk>/delete/', views.article_delete, name='console_article_delete'),
    path('comments/', views.comments, name='console_comments'),
    path('comments/<int:pk>/delete/', views.comment_delete, name='console_comment_delete'),
    path('subscribers/', views.subscribers, name='console_subscribers'),
    path('subscribers/export/', views.subscribers_export, name='console_subscribers_export'),
    path('subscribers/<int:pk>/delete/', views.subscriber_delete, name='console_subscriber_delete'),
    path('activity/', views.activity, name='console_activity'),
]
