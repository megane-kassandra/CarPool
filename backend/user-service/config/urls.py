from django.contrib import admin
from django.urls import include, path
from profiles.pages import home, moderation

urlpatterns = [
    path('', home, name='home'),
    path('admin-console/', moderation, name='moderation-page'),
    path('admin/', admin.site.urls),
    path('', include('profiles.urls')),
]
