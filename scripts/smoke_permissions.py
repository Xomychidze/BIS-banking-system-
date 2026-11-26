"""Матрица прав API.

Запуск: python scripts/smoke_permissions.py
Только для локальной тестовой среды.
"""

import json
import os
import subprocess
import sys
import uuid
import urllib.request
import urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

ID = "http://127.0.0.1:8002/api/v1"
BANK = "http://127.0.0.1:8001/api/v1"

results = []
tokens = {}


def call(url, method="GET", body=None, token=None):
    headers = {"Content-Type": "application/json"}

    if token:
        headers["Authorization"] = "Bearer " + token

    request = urllib.request.Request(
        url,
        method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers=headers,
    )

    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            status = response.status
            raw = response.read()

    except urllib.error.HTTPError as error:
        status = error.code
        raw = error.read()

    except (OSError, TimeoutError):
        return 0, None

    try:
        return status, json.loads(raw)
    except ValueError:
        return status, None


def require(status, expected, name):
    if status != expected:
        raise RuntimeError(
            f"{name}: expected {expected}, got {status}"
        )


def login(email, password):
    status, data = call(
        ID + "/auth/login",
        "POST",
        {"email": email, "password": password},
    )
    require(status, 200, "Login")
    return data["access_token"]


def matrix(name, base, path, expected, method="GET",
           body=None, order=None):

    responses = {}

    for role in order or ["anonymous", "client", "operator"]:

        status, data = call(
            base + path,
            method,
            body,
            tokens.get(role),
        )

        wanted = expected[role]
        passed = status == wanted

        results.append(passed)
        responses[role] = (status, data)

        print(
            f"{'PASS' if passed else 'FAIL':4} "
            f"{role:10} "
            f"{name:42} "
            f"expected={wanted} actual={status}"
        )

    return responses


def expected(client, operator, anonymous=401):
    return {
        "anonymous": anonymous,
        "client": client,
        "operator": operator,
    }


def summary():
    passed = sum(results)
    total = len(results)

    print("\n" + "=" * 70)
    print(f"PASS: {passed}")
    print(f"FAIL: {total - passed}")
    print(f"TOTAL: {passed}/{total}")
    print("=" * 70)


def main():

    marker = uuid.uuid4().hex[:8]
    email = f"permissions-{marker}@example.com"
    password = "correct-horse-battery"

    print("Preparing isolated test users...\n")

    status, _ = call(
        ID + "/auth/register",
        "POST",
        {
            "email": email,
            "password": password,
            "full_name": "Permission Test Client",
        },
    )

    require(status, 201, "Register client")

    operator_email = f"permissions-op-{marker}@example.com"
    operator_password = "operator-password-123"

    subprocess.run(
        [
            sys.executable,
            "manage.py",
            "create_staff",
            "--email", operator_email,
            "--role", "operator",
        ],
        cwd=ROOT / "services/identity",
        env={
            **os.environ,
            "STAFF_PASSWORD": operator_password,
        },
        check=True,
        capture_output=True,
    )

    tokens["client"] = login(email, password)

    tokens["operator"] = login(
        operator_email, operator_password
    )

    # 01. Current user
    me = matrix(
        "GET /auth/me",
        ID, "/auth/me",
        expected(200, 200),
    )

    status, client_data = me["client"]
    require(status, 200, "Client profile")
    assert client_data["role"] == "client"

    status, operator_data = me["operator"]
    require(status, 200, "Operator profile")
    assert operator_data["role"] == "operator"

    user_id = client_data["id"]

    # 02. Account creation before KYC
    matrix(
        "POST /accounts without KYC",
        BANK, "/accounts",
        expected(403, 403),
        "POST",
        {"currency": "KZT"},
    )

    # 03. KYC submission
    application = {
        "full_name": "Иван Тестов",
        "iin": f"{uuid.uuid4().int % 10**12:012d}",
        "birth_date": "1995-05-20",
        "document_number": "n1234567",
    }

    submitted = matrix(
        "POST /kyc/applications",
        ID, "/kyc/applications",
        expected(201, 403),
        "POST",
        application,
        order=["anonymous", "operator", "client"],
    )

    status, app = submitted["client"]
    require(status, 201, "KYC application")

    # 04. Operator queue
    matrix(
        "GET /kyc/applications",
        ID, "/kyc/applications",
        expected(403, 200),
    )

    # 05. Client application
    matrix(
        "GET /kyc/applications/mine",
        ID, "/kyc/applications/mine",
        expected(200, 403),
    )

    # 06. KYC decision
    decision_path = (
        f"/kyc/applications/{app['id']}/decision"
    )

    decision = matrix(
        "POST /kyc/applications/{id}/decision",
        ID, decision_path,
        expected(403, 200),
        "POST",
        {"decision": "approved"},
    )

    require(
        decision["operator"][0],
        200,
        "KYC approval",
    )

    # Create owned test account and card through API
    status, account = call(
        BANK + "/accounts",
        "POST",
        {"currency": "KZT"},
        tokens["client"],
    )
    require(status, 201, "Create test account")
    account_id = account["id"]

    status, card = call(
        BANK + "/cards",
        "POST",
        {
            "account_id": account_id,
            "brand": "visa",
            "holder_name": "TEST CLIENT",
        },
        tokens["client"],
    )
    require(status, 201, "Create test card")
    card_id = card["id"]

    # 07. Accounts list
    matrix(
        "GET /accounts",
        BANK, "/accounts",
        expected(200, 200),
    )

    # 08. Account ownership
    matrix(
        "GET /accounts/{id}",
        BANK, f"/accounts/{account_id}",
        expected(200, 404),
    )

    # 09. Account statement
    matrix(
        "GET /accounts/{id}/statement",
        BANK, f"/accounts/{account_id}/statement",
        expected(200, 404),
    )

    # 10. Cards list
    matrix(
        "GET /cards",
        BANK, "/cards",
        expected(200, 200),
    )

    # 11. Card ownership
    matrix(
        "GET /cards/{id}",
        BANK, f"/cards/{card_id}",
        expected(200, 404),
    )

    # 12. Missing transfer
    matrix(
        "GET /transfers/{missing_id}",
        BANK, f"/transfers/{uuid.uuid4()}",
        expected(404, 404),
    )

    # 13. Exchange rates
    matrix(
        "GET /fx/rates",
        BANK, "/fx/rates",
        expected(200, 200),
    )

    # 14. Backoffice client list
    matrix(
        "GET /backoffice/clients",
        ID, "/backoffice/clients",
        expected(403, 200),
    )

    # 15. Backoffice client accounts
    matrix(
        "GET /backoffice/clients/{id}/accounts",
        BANK,
        f"/backoffice/clients/{user_id}/accounts",
        expected(403, 200),
    )

    # 16. Card freeze
    matrix(
        "POST /cards/{id}/freeze",
        BANK, f"/cards/{card_id}/freeze",
        expected(200, 404),
        "POST", {},
        order=["anonymous", "operator", "client"],
    )

    # 17. Card unfreeze
    matrix(
        "POST /cards/{id}/unfreeze",
        BANK, f"/cards/{card_id}/unfreeze",
        expected(200, 404),
        "POST", {},
        order=["anonymous", "operator", "client"],
    )

    summary()

    return 0 if len(results) == 51 and all(results) else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:
        print(f"\nSETUP ERROR: {error}")
        summary()
        sys.exit(1)
