from django.urls import path

from . import views

urlpatterns = [
    path("deposits", views.DepositListCreateView.as_view()),
    path("deposits/<uuid:deposit_id>", views.DepositDetailView.as_view()),
    path("deposits/<uuid:deposit_id>/close", views.DepositCloseView.as_view()),
]
