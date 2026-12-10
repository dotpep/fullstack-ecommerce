from django.urls import path

from . import views

app_name = "assistant"
urlpatterns = [
    path("messages/", views.messages, name="messages"),
    path("clear/", views.clear, name="clear"),
]
