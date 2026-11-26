import os
import subprocess
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("service", ["bank", "identity"])
def test_health_endpoint(service):
    command = [
        sys.executable,
        "manage.py",
        "shell",
        "-c",
        """
from django.test import RequestFactory
from django.urls import resolve

match = resolve("/health")
request = RequestFactory().get("/health")
response = match.func(request)

assert response.status_code == 200
assert response["Content-Type"].startswith("application/json")
assert response.content == b'{"status": "ok"}'
assert match.route == "health"
""",
    ]

    result = subprocess.run(
        command,
        cwd=ROOT / "services" / service,
        env=os.environ.copy(),
        capture_output=True,
        text=True,
        timeout=30,
    )

    assert result.returncode == 0, (
        result.stdout + result.stderr
    )
