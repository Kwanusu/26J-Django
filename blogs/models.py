from django.conf import settings
from cloudinary.models import CloudinaryField
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

# Create your models here.

    
class Author(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="author_profile",
    )
    first_name = models.CharField(max_length=255)
    last_name = models.CharField(max_length=255)
    email = models.EmailField(unique=True)
    
    def __str__(self):             
        return f"{self.first_name} {self.last_name}"
        
class Article(models.Model):
    title = models.CharField(max_length=200)
    body = models.TextField()
    author = models.ForeignKey(Author, on_delete=models.CASCADE)
    published_on = models.DateField(auto_now_add=True)
    is_published = models.BooleanField(default=False)
    image = CloudinaryField("image", folder="blogs/articles", null=True, blank=True)

    def __str__(self):
        return self.title

    def _has_image(self):
        # An un-saved upload (UploadedFile) has no Cloudinary URL yet.
        return hasattr(self.image, "build_url")

    @property
    def image_url(self):
        """Cover image cropped to 16:9 (served from Cloudinary), or None."""
        return self.image.build_url(width=800, height=450, crop="fill", gravity="auto",
                                    fetch_format="auto", quality="auto") if self._has_image() else None

    @property
    def cover_url(self):
        """The uploaded photo, or generated cover art, so every story has a picture."""
        from django.urls import reverse
        return self.image_url or reverse('article_cover', args=[self.pk])

    @property
    def thumb_url(self):
        return self.image.build_url(width=96, height=64, crop="fill", gravity="auto",
                                    fetch_format="auto", quality="auto") if self._has_image() else None
    
    
class Like(models.Model):
    """A user's like on an article (one per user per article)."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="article_likes")
    article = models.ForeignKey(Article, on_delete=models.CASCADE, related_name="likes")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "article"], name="unique_like_per_user_article"),
        ]

    def __str__(self):
        return f"{self.user} likes {self.article}"


class Rating(models.Model):
    """A user's 1-5 star rating of an article (one per user per article)."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="article_ratings")
    article = models.ForeignKey(Article, on_delete=models.CASCADE, related_name="ratings")
    stars = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "article"], name="unique_rating_per_user_article"),
            models.CheckConstraint(condition=models.Q(stars__gte=1, stars__lte=5), name="rating_stars_between_1_and_5"),
        ]

    def __str__(self):
        return f"{self.user} rated {self.article} {self.stars}/5"


class Comment(models.Model):
    """A reader's comment on a published article."""

    MAX_LENGTH = 1000

    article = models.ForeignKey(Article, on_delete=models.CASCADE, related_name="comments")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="article_comments")
    body = models.TextField(max_length=MAX_LENGTH)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.user} on {self.article}: {self.body[:40]}"


class Food(models.Model):
    name = models.CharField(max_length=255)
    calories = models.PositiveIntegerField()
    consumed_on = models.DateField(default=timezone.localdate, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)  
    
    class Meta:
        ordering = ["-created_at"]
        
    def __str__(self):
        return f"{self.name} ({self.calories} kcal)"   
    
    
class Subscriber(models.Model):
  email = models.EmailField(unique=True)
  created_at = models.DateTimeField(auto_now_add=True)

  def __str__(self):
    return self.email       