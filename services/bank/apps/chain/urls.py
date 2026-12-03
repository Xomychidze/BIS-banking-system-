from django.urls import path

from . import views

urlpatterns = [
    path("chain", views.ChainView.as_view()),
    path("chain/verify", views.ChainVerifyView.as_view()),
    path("chain/proof/<uuid:transfer_id>", views.TransferProofView.as_view()),
    path("backoffice/chain/seal", views.ChainSealView.as_view()),
]
