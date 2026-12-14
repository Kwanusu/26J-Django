from django.conf import settings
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
    
    def __str__(self):
        return self.title    
    
    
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