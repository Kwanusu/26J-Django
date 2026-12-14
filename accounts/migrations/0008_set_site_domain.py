from django.conf import settings
from django.db import migrations


def set_site(apps, schema_editor):
    """Point the sites framework at SITE_URL/SITE_NAME so emailed links are correct.

    Without this, password-reset emails would link to the default example.com.
    """
    Site = apps.get_model("sites", "Site")
    Site.objects.update_or_create(
        pk=settings.SITE_ID,
        defaults={"domain": settings.SITE_DOMAIN, "name": settings.SITE_NAME},
    )


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0007_profile_last_seen"),
        ("sites", "0002_alter_domain_unique"),
    ]

    operations = [
        migrations.RunPython(set_site, migrations.RunPython.noop),
    ]
