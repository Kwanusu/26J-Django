from django.contrib.admin.apps import AdminConfig


class SuperuserAdminConfig(AdminConfig):
    """django.contrib.admin with SuperuserAdminSite as the default site.

    Kept out of accounts/apps.py: Django allows only one AppConfig per module.
    """

    default_site = 'accounts.admin_site.SuperuserAdminSite'
