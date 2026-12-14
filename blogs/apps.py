from django.apps import AppConfig


class BlogsConfig(AppConfig):
    name = 'blogs'

    def ready(self):
        from . import signals  # noqa: F401  (registers the receivers)
