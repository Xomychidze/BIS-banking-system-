from django.http import JsonResponse
from django.urls import include, path, re_path
from py_common.problem import not_found_view

handler404 = "py_common.problem.django_not_found"
handler500 = "py_common.problem.django_server_error"


def health(_request):
    return JsonResponse({"status": "ok"})


urlpatterns = [
    path("health", health),
    path("api/v1/", include("apps.fx.urls")),
    path("api/v1/", include("apps.core.urls")),
    path("api/v1/", include("apps.common.urls")),
    path("api/v1/", include("apps.lending.urls")),
    path("api/v1/", include("apps.savings.urls")),
    path("api/v1/", include("apps.chain.urls")),
    path("api/v1/", include("apps.casino.urls")),
    re_path(r"^.*$", not_found_view),  # всегда последним
]
