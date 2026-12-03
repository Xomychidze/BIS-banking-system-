from django.urls import path

from . import views
from .backoffice import AccountCloseView, AuditView, ClientAccountsView, IntegrityView, FraudCaseDecisionView, FraudCaseListView

urlpatterns = [
    path(
        "backoffice/clients/<uuid:user_id>/accounts",
        ClientAccountsView.as_view(),
    ),
    path("backoffice/accounts/<uuid:account_id>/close", AccountCloseView.as_view()),
    path("backoffice/integrity", IntegrityView.as_view()),
    path("audit", AuditView.as_view()),
    path("safe-mode/freeze-all", views.FreezeAllView.as_view()),
    path("backoffice/fraud/cases", FraudCaseListView.as_view()),
    path("backoffice/fraud/cases/<uuid:case_id>/release", FraudCaseDecisionView.as_view(), {"action": "release"}),
    path("backoffice/fraud/cases/<uuid:case_id>/reject", FraudCaseDecisionView.as_view(), {"action": "reject"}),
    path("accounts", views.AccountListCreateView.as_view()),
    path("accounts/<uuid:account_id>", views.AccountDetailView.as_view()),
    path("accounts/<uuid:account_id>/statement", views.StatementView.as_view()),
    path("accounts/<uuid:account_id>/topup", views.TopupView.as_view()),
    path("transfers", views.TransferCreateView.as_view()),
    path("transfers/<uuid:transfer_id>", views.TransferDetailView.as_view()),
    path("cards", views.CardListCreateView.as_view()),
    path("cards/<uuid:card_id>", views.CardDetailView.as_view()),
    path("cards/<uuid:card_id>/freeze", views.CardActionView.as_view(), {"action": "freeze"}),
    path("cards/<uuid:card_id>/unfreeze", views.CardActionView.as_view(), {"action": "unfreeze"}),
    path("cards/<uuid:card_id>/close", views.CardActionView.as_view(), {"action": "close"}),
]
