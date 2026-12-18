from rest_framework import serializers
from .models import Author, Article

class AuthorSerializer(serializers.ModelSerializer):
    class Meta:
        model = Author
        fields = '__all__'

    def to_representation(self, instance):
        """The authors list is public, so author email addresses are shown to staff and Editors only."""
        data = super().to_representation(instance)
        request = self.context.get('request')
        user = getattr(request, 'user', None)
        privileged = bool(user and user.is_authenticated
                          and (user.is_staff or user.groups.filter(name='Editor').exists()))
        if not privileged:
            data.pop('email', None)
        return data
        
class ArticleSerializer(serializers.ModelSerializer):
    like_count = serializers.IntegerField(read_only=True)
    rating_count = serializers.IntegerField(read_only=True)
    average_rating = serializers.FloatField(read_only=True)
    image_url = serializers.CharField(read_only=True)
    cover_url = serializers.SerializerMethodField(help_text='The photo if there is one, otherwise generated cover art (SVG). Never null.')
    comment_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Article
        fields = ['id', 'title', 'body', 'author', 'is_published', 'published_on',
                  'image_url', 'cover_url', 'comment_count', 'like_count', 'rating_count', 'average_rating']
        # Authors are always saved as themselves (BlogViewSet.perform_create), so
        # they need not send an author id. Editors and staff still can.
        extra_kwargs = {'author': {'required': False}}

    def get_cover_url(self, article) -> str:
        url = article.cover_url
        request = self.context.get('request')
        return request.build_absolute_uri(url) if request and url.startswith('/') else url
