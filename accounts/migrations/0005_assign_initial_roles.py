from django.db import migrations


def assign_roles(apps, schema_editor):
    """Derive a sensible starting role for users created before RBAC existed."""
    Profile = apps.get_model("accounts", "Profile")
    for profile in Profile.objects.select_related("user"):
        user = profile.user
        groups = set(user.groups.values_list("name", flat=True))
        if user.is_superuser or user.is_staff:
            profile.role = "admin"
        elif "Editor" in groups:
            profile.role = "editor"
        elif "Author" in groups:
            profile.role = "author"
        else:
            profile.role = "viewer"
        profile.save(update_fields=["role"])


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0004_profile_role"),
    ]

    operations = [
        migrations.RunPython(assign_roles, migrations.RunPython.noop),
    ]
