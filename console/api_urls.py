from django.urls import path

from . import api

urlpatterns = [
    path('stats/', api.StatsView.as_view(), name='console_api_stats'),
    path('users/', api.UserListView.as_view(), name='console_api_users'),
    path('users/<int:pk>/', api.UserUpdateView.as_view(), name='console_api_user'),
    path('articles/', api.ArticleListView.as_view(), name='console_api_articles'),
    path('articles/<int:pk>/', api.ArticleDeleteView.as_view(), name='console_api_article'),
    path('articles/<int:pk>/toggle-publish/', api.ArticleTogglePublishView.as_view(), name='console_api_article_toggle'),
    path('comments/', api.CommentListView.as_view(), name='console_api_comments'),
    path('comments/<int:pk>/', api.CommentDeleteView.as_view(), name='console_api_comment'),
    path('subscribers/', api.SubscriberListView.as_view(), name='console_api_subscribers'),
    path('subscribers/export/', api.SubscriberExportView.as_view(), name='console_api_subscribers_export'),
    path('subscribers/<int:pk>/', api.SubscriberDeleteView.as_view(), name='console_api_subscriber'),
    path('payments/', api.PaymentListView.as_view(), name='console_api_payments'),
    path('activity/', api.ActivityListView.as_view(), name='console_api_activity'),
]
