from django.urls import path, re_path
from django.contrib.staticfiles.urls import staticfiles_urlpatterns

from . import views

urlpatterns = [
    path('', views.home, name='gateway-home'),
    path('health/', views.health, name='gateway-health'),
]
urlpatterns += staticfiles_urlpatterns()
urlpatterns += [
    re_path(r'^(?P<prefix>[a-z-]+)(?:/(?P<upstream_path>.*))?$', views.proxy, name='gateway-proxy'),
]
