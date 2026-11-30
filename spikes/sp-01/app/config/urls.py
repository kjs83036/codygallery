from django.urls import path
from . import views
urlpatterns = [path("healthz/", views.health), path("readyz/", views.ready), path("probe/", views.probe)]
