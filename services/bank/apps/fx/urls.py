from django.urls import path

from . import views

urlpatterns = [
    path("fx/rates", views.rates),
    path("fx/convert", views.convert_view),
]