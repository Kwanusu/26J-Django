from django.contrib import admin
from .models import Article, Author, Subscriber

# Register your models here.
admin.site.register(Article)
admin.site.register(Author)
admin.site.register(Subscriber)

