from django.urls import path

from . import views

urlpatterns = [
    path('api/v1/conversations/', views.ConversationListCreateView.as_view(), name='conversation-list'),
    path('api/v1/conversations/<uuid:pk>/messages/', views.MessageListCreateView.as_view(), name='message-list'),
]