from django.http import JsonResponse
from django.urls import include, path, re_path
from py_common.problem import not_found_view

from apps.users.internal import UserByEmailView, UserKycView

handler404 = "py_common.problem.django_not_found"
handler500 = "py_common.problem.django_server_error"


def health(_request):
    return JsonResponse({"status": "ok"})


urlpatterns = [
    path("health", health),
    path("api/v1/", include("apps.users.urls")),
    path("api/v1/", include("apps.kyc.urls")),
    path("internal/v1/users/by-email", UserByEmailView.as_view()),  # только для bank
    path("internal/v1/users/<uuid:user_id>/kyc", UserKycView.as_view()),  # только для bank, наружу не публиковать
    re_path(r"^.*$", not_found_view),  # всегда последним
]
