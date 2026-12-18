from rest_framework import serializers
from .models import Author, Article

class AuthorSerializer(serializers.ModelSerializer):
    class Meta:
        model = Author
        fields = '__all__'
        
class ArticleSerializer(serializers.ModelSerializer):
    like_count = serializers.IntegerField(read_only=True)
    rating_count = serializers.IntegerField(read_only=True)
    average_rating = serializers.FloatField(read_only=True)
    image_url = serializers.CharField(read_only=True)
    comment_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Article
        fields = ['id', 'title', 'body', 'author', 'is_published', 'published_on',
                  'image_url', 'comment_count', 'like_count', 'rating_count', 'average_rating']
        # Authors are always saved as themselves (BlogViewSet.perform_create), so
        # they need not send an author id. Editors and staff still can.
        extra_kwargs = {'author': {'required': False}}        