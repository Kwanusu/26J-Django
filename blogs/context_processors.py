from django.conf import settings


def site(request):
    """Expose the .env-configured site identity to every template."""
    return {"site_name": settings.SITE_NAME, "site_url": settings.SITE_URL, "debug": settings.DEBUG}
