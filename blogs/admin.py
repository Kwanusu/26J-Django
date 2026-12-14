from django.contrib import admin
from .models import Article, Author, Comment, Like, Rating, Subscriber

# Register your models here.
admin.site.register(Article)
admin.site.register(Author)
admin.site.register(Subscriber)

admin.site.register(Comment)
admin.site.register(Like)
admin.site.register(Rating)
