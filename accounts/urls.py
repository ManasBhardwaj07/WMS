"""
URL configuration for accounts app.
"""
from django.urls import path
from .views import RegisterView, RoleLoginView, ProfileView

app_name = 'accounts'

urlpatterns = [
    path('register/', RegisterView.as_view(), name='register'),
    path('login/', RoleLoginView.as_view(), name='login'),
    path('profile/', ProfileView.as_view(), name='profile'),
]
