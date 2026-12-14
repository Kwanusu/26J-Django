from django.contrib.admin import AdminSite


class SuperuserAdminSite(AdminSite):
    """The Django admin is reserved for superusers.

    Day-to-day management (users, roles, articles, subscribers) happens in the
    custom dashboard at /manage/ for the `admin` role; staff status alone no
    longer grants access to /admin/.
    """

    def has_permission(self, request):
        return bool(request.user.is_active and request.user.is_superuser)
