
from pathlib import Path

import yaml
from openapi_spec_validator import validate


ROOT = Path(__file__).resolve().parents[1]


def test_openapi_specification_is_valid():
    spec_path = ROOT / "openapi.yaml"

    with spec_path.open(encoding="utf-8") as file:
        specification = yaml.safe_load(file)

    validate(specification)


def test_required_api_endpoints_are_defined():
    spec_path = ROOT / "openapi.yaml"

    with spec_path.open(encoding="utf-8") as file:
        specification = yaml.safe_load(file)

    paths = specification["paths"]

    required_endpoints = {
        "/auth/register": "post",
        "/auth/login": "post",
        "/auth/me": "get",
        "/accounts": "get",
        "/transfers": "post",
    }

    for endpoint, method in required_endpoints.items():
        assert endpoint in paths
        assert method in paths[endpoint]
