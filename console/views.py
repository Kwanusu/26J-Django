"""Custom admin dashboard for the `admin` role (the Django admin is superuser-only)."""
import csv
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.core.paginator import Paginator
from django.db.models import Avg, Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from accounts.decorators import role_required
from accounts.models import AuditLog, Profile, Role
from blogs.engagement import with_engagement
from blogs.models import Article, Comment, Like, Rating, Subscriber

User = get_user_model()
admin_only = role_required(Role.ADMIN)

ROLE_COLORS = {
    Role.ADMIN: "bg-rose-500",
    Role.EDITOR: "bg-amber-500",
    Role.AUTHOR: "bg-indigo-500",
    Role.VIEWER: "bg-slate-400",
}


def _paginate(request, queryset, per_page=20):
    page = Paginator(queryset, per_page).get_page(request.GET.get("page"))
    params = request.GET.copy()
    params.pop("page", None)
    return page, params.urlencode()


def _back(request, fallback):
    """Redirect target after an action: the page the form came from, if it is ours."""
    target = request.POST.get("next", "")
    if not url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}):
        target = reverse(fallback)
    return redirect(target)


@admin_only
def home(request):
    now = timezone.now()
    week_ago = now - timedelta(days=7)

    role_rows = {r["role"]: r["n"] for r in Profile.objects.values("role").annotate(n=Count("id"))}
    total_users = sum(role_rows.values())
    roles = [
        {
            "label": label, "count": role_rows.get(value, 0), "color": ROLE_COLORS[value],
            "percent": round(100 * role_rows.get(value, 0) / total_users) if total_users else 0,
        }
        for value, label in Role.choices
    ]

    rating_stats = Rating.objects.aggregate(n=Count("id"), avg=Avg("stars"))
    context = {
        "stats": {
            "users": User.objects.count(),
            "active_users": User.objects.filter(is_active=True).count(),
            "new_users": User.objects.filter(date_joined__gte=week_ago).count(),
            "two_factor": Profile.objects.filter(two_factor_enabled=True).count(),
            "published": Article.objects.filter(is_published=True).count(),
            "drafts": Article.objects.filter(is_published=False).count(),
            "subscribers": Subscriber.objects.count(),
            "new_subscribers": Subscriber.objects.filter(created_at__gte=week_ago).count(),
            "likes": Like.objects.count(),
            "comments": Comment.objects.count(),
            "ratings": rating_stats["n"],
            "average_rating": rating_stats["avg"],
        },
        "roles": roles,
        "recent_users": User.objects.select_related("profile").order_by("-date_joined")[:5],
        "recent_activity": AuditLog.objects.select_related("user")[:8],
        "top_articles": with_engagement(
            Article.objects.filter(is_published=True).select_related("author")
        ).order_by("-like_count", "-average_rating", "-id")[:5],
        "failed_logins_24h": AuditLog.objects.filter(
            event=AuditLog.Event.LOGIN_FAILED, created_at__gte=now - timedelta(hours=24)
        ).count(),
    }
    return render(request, "console/home.html", context)


# --- Users -------------------------------------------------------------------

@admin_only
def users(request):
    queryset = User.objects.select_related("profile").order_by("username")
    q = request.GET.get("q", "").strip()
    role = request.GET.get("role", "")
    status = request.GET.get("status", "")
    if q:
        queryset = queryset.filter(
            Q(username__icontains=q) | Q(email__icontains=q)
            | Q(first_name__icontains=q) | Q(last_name__icontains=q)
        )
    if role in Role.values:
        queryset = queryset.filter(profile__role=role)
    if status == "active":
        queryset = queryset.filter(is_active=True)
    elif status == "inactive":
        queryset = queryset.filter(is_active=False)
    page, qs = _paginate(request, queryset)
    return render(request, "console/users.html", {
        "page": page, "qs": qs, "q": q, "role": role, "status": status, "roles": Role.choices,
    })


@admin_only
@require_POST
def user_toggle_active(request, pk):
    target = get_object_or_404(User, pk=pk)
    if target == request.user:
        messages.error(request, "You can't deactivate your own account.")
    elif target.is_superuser:
        messages.error(request, "Superuser accounts can only be changed in the Django admin.")
    else:
        target.is_active = not target.is_active
        target.save(update_fields=["is_active"])
        verb = "activated" if target.is_active else "deactivated"
        AuditLog.objects.create(
            event=AuditLog.Event.ACCOUNT_STATUS, user=target, username=target.username,
            detail=f"{verb} by {request.user.username}",
        )
        messages.success(request, f"{target.username} was {verb}.")
    return _back(request, "console_users")


# --- Articles ----------------------------------------------------------------

@admin_only
def articles(request):
    queryset = with_engagement(Article.objects.select_related("author")).order_by("-published_on", "-id")
    q = request.GET.get("q", "").strip()
    status = request.GET.get("status", "")
    if q:
        queryset = queryset.filter(Q(title__icontains=q) | Q(author__first_name__icontains=q)
                                   | Q(author__last_name__icontains=q))
    if status == "published":
        queryset = queryset.filter(is_published=True)
    elif status == "draft":
        queryset = queryset.filter(is_published=False)
    page, qs = _paginate(request, queryset)
    return render(request, "console/articles.html", {"page": page, "qs": qs, "q": q, "status": status})


@admin_only
@require_POST
def article_toggle_publish(request, pk):
    article = get_object_or_404(Article, pk=pk)
    article.is_published = not article.is_published
    article.save()   # goes through the model so the publish-notification signal fires
    messages.success(request, f'"{article.title}" is now {"published" if article.is_published else "a draft"}.')
    return _back(request, "console_articles")


@admin_only
@require_POST
def article_delete(request, pk):
    article = get_object_or_404(Article, pk=pk)
    title = article.title
    article.delete()
    messages.success(request, f'Deleted "{title}".')
    return _back(request, "console_articles")


# --- Comments ----------------------------------------------------------------

@admin_only
def comments(request):
    queryset = Comment.objects.select_related("user", "article").order_by("-created_at")
    q = request.GET.get("q", "").strip()
    if q:
        queryset = queryset.filter(Q(body__icontains=q) | Q(user__username__icontains=q)
                                   | Q(article__title__icontains=q))
    page, qs = _paginate(request, queryset)
    return render(request, "console/comments.html", {"page": page, "qs": qs, "q": q})


@admin_only
@require_POST
def comment_delete(request, pk):
    comment = get_object_or_404(Comment, pk=pk)
    comment.delete()
    messages.success(request, "Comment deleted.")
    return _back(request, "console_comments")


# --- Subscribers -------------------------------------------------------------

@admin_only
def subscribers(request):
    queryset = Subscriber.objects.order_by("-created_at")
    q = request.GET.get("q", "").strip()
    if q:
        queryset = queryset.filter(email__icontains=q)
    page, qs = _paginate(request, queryset)
    return render(request, "console/subscribers.html", {"page": page, "qs": qs, "q": q})


@admin_only
def subscribers_export(request):
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="subscribers.csv"'
    writer = csv.writer(response)
    writer.writerow(["email", "subscribed_at"])
    for email, created in Subscriber.objects.order_by("created_at").values_list("email", "created_at"):
        writer.writerow([email, created.isoformat()])
    return response


@admin_only
@require_POST
def subscriber_delete(request, pk):
    subscriber = get_object_or_404(Subscriber, pk=pk)
    subscriber.delete()
    messages.success(request, f"Removed {subscriber.email}.")
    return _back(request, "console_subscribers")


# --- Activity ----------------------------------------------------------------

@admin_only
def activity(request):
    queryset = AuditLog.objects.select_related("user")
    event = request.GET.get("event", "")
    q = request.GET.get("q", "").strip()
    if event in AuditLog.Event.values:
        queryset = queryset.filter(event=event)
    if q:
        queryset = queryset.filter(Q(username__icontains=q) | Q(ip_address__icontains=q))
    page, qs = _paginate(request, queryset, per_page=30)
    return render(request, "console/activity.html", {
        "page": page, "qs": qs, "q": q, "event": event, "events": AuditLog.Event.choices,
    })
