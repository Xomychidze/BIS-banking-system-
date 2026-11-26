from django.urls import path

from . import views

urlpatterns = [
    path("demo/clock", views.ClockView.as_view()),
    path("demo/clock/advance", views.ClockAdvanceView.as_view()),
    path("demo/clock/reset", views.ClockResetView.as_view()),
]
