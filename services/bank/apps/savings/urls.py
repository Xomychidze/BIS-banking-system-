from django.urls import path

from . import views

urlpatterns = [
    path("goals", views.GoalListCreateView.as_view()),
    path("goals/<uuid:goal_id>", views.GoalDetailView.as_view()),
    path("goals/<uuid:goal_id>/deposit", views.GoalDepositView.as_view()),
    path("goals/<uuid:goal_id>/withdraw", views.GoalWithdrawView.as_view()),
]
