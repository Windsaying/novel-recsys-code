from django.urls import path
from . import views

urlpatterns = [
    path("csrf", views.csrf),

    path("novels", views.novels),
    path("categories", views.categories),
    path("recommend", views.recommend),

    path("auth/login", views.auth_login),
    path("auth/logout", views.auth_logout),
    path("auth/register", views.auth_register),
    path("auth/change_password", views.auth_change_password),

    path("likes", views.likes_list),
    path("likes/toggle", views.likes_toggle),
]