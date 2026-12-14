"""Likes and star ratings: query helpers shared by the views and the API."""
from django.db.models import Avg, Count

from .models import Like, Rating


def with_engagement(queryset):
    """Annotate articles with like_count, rating_count and average_rating."""
    return queryset.annotate(
        like_count=Count("likes", distinct=True),
        rating_count=Count("ratings", distinct=True),
        comment_count=Count("comments", distinct=True),
        average_rating=Avg("ratings__stars"),
    )


def attach_user_state(articles, user):
    """Set `liked` and `my_rating` on each article for this user (2 queries total)."""
    articles = list(articles)
    if user.is_authenticated and articles:
        ids = [a.pk for a in articles]
        liked = set(Like.objects.filter(user=user, article_id__in=ids).values_list("article_id", flat=True))
        rated = dict(Rating.objects.filter(user=user, article_id__in=ids).values_list("article_id", "stars"))
    else:
        liked, rated = set(), {}
    for article in articles:
        article.liked = article.pk in liked
        article.my_rating = rated.get(article.pk, 0)
        article.rounded_average = round(article.average_rating or 0)
    return articles
