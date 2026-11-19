from django.urls import path

from . import views

urlpatterns = [
    path("kyc/applications", views.ApplicationsView.as_view()),
    path("kyc/applications/mine", views.MineView.as_view()),
    path("kyc/applications/<uuid:application_id>/decision", views.DecisionView.as_view()),
]
