# backend_django/api/models.py
from django.db import models
from django.contrib.auth.models import User

class Novel(models.Model):
    title = models.CharField(max_length=255, db_index=True)
    author = models.CharField(max_length=255, blank=True, db_index=True)
    category = models.CharField(max_length=64, blank=True, db_index=True)
    intro = models.TextField(blank=True)
    cover_url = models.URLField(max_length=500, blank=True)
    detail_url = models.URLField(max_length=500, unique=True)

    created_at = models.DateTimeField(auto_now_add=True)

class Like(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    novel = models.ForeignKey(Novel, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("user", "novel")