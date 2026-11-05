
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("service", ["bank", "identity"])
def test_service_health_over_django_client(service):
    service_dir = ROOT / "services" / service

    command = [
        sys.executable,
        "manage.py",
        "shell",
        "-c",
        (
            "from django.conf import settings; "
            "from django.test import Client; "
            "settings.ALLOWED_HOSTS = [*settings.ALLOWED_HOSTS, 'testserver']; "
            "response = Client().get('/health'); "
            "assert response.status_code == 200; "
            "assert response.json() == {'status': 'ok'}"
        ),
    ]

    result = subprocess.run(
        command,
        cwd=service_dir,
        env=os.environ.copy(),
        capture_output=True,
        text=True,
        timeout=30,
    )

    assert result.returncode == 0, (
        f"{service} HTTP test failed:\n"
        f"STDOUT:\n{result.stdout}\n"
        f"STDERR:\n{result.stderr}"
    )
