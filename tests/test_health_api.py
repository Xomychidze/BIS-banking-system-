
import importlib.util
from pathlib import Path

import pytest
from django.conf import settings
from django.test import RequestFactory

ROOT = Path(__file__).resolve().parents[1]

if not settings.configured:
    settings.configure(
        DEFAULT_CHARSET="utf-8",
    )


@pytest.mark.parametrize("service", ["bank", "identity"])
def test_health_endpoint(service):
    urls_file = ROOT / "services" / service / "config" / "urls.py"

    spec = importlib.util.spec_from_file_location(
        f"{service}_health_urls", urls_file
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    request = RequestFactory().get("/health")
    response = module.health(request)

    assert response.status_code == 200
    assert response["Content-Type"].startswith("application/json")
    assert response.content == b'{"status": "ok"}'

    assert any(
        str(pattern.pattern) == "health"
        for pattern in module.urlpatterns
    )
