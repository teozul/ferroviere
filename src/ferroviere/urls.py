from django.urls import path

from .web.views import health, home, passenger

urlpatterns = [
    path("", home, name="home"),
    path("passenger/", passenger, name="passenger"),
    path("health/", health, name="health"),
]
