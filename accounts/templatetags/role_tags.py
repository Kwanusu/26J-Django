from django import template

from accounts.permissions import user_has_role

register = template.Library()


@register.filter
def has_role(user, roles):
    """{% if user|has_role:"admin,editor" %} ... {% endif %}"""
    return user_has_role(user, *[r.strip() for r in roles.split(",")])
