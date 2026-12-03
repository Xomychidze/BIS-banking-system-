from django.urls import path

from . import loan_views, safe_views, views

urlpatterns = [
    path("deposits", views.DepositListCreateView.as_view()),
    path("deposits/<uuid:deposit_id>", views.DepositDetailView.as_view()),
    path("deposits/<uuid:deposit_id>/close", views.DepositCloseView.as_view()),
    path("loans/quote", loan_views.LoanQuoteView.as_view()),
    path("loans", loan_views.LoanListCreateView.as_view()),
    path("loans/<uuid:loan_id>", loan_views.LoanDetailView.as_view()),
    path("loans/<uuid:loan_id>/repay", loan_views.LoanRepayView.as_view()),
    path("safe-mode", safe_views.SafeModeView.as_view()),
    path("safe-mode/recipients", safe_views.TrustedRecipientsView.as_view()),
    path("safe-mode/recipients/<uuid:recipient_id>", safe_views.TrustedRecipientDetailView.as_view()),
]
