from django.urls import path

from . import views

urlpatterns = [
    path("casino/rules", views.RulesView.as_view()),
    path("casino/seed", views.SeedView.as_view()),
    path("casino/seed/rotate", views.SeedRotateView.as_view()),
    path("casino/bets", views.BetListCreateView.as_view()),
    path("casino/bets/<uuid:bet_id>/verify", views.BetVerifyView.as_view()),
]
