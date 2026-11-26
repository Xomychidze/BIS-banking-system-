import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ID = "http://127.0.0.1:8002/api/v1"
URL = ID + "/backoffice/clients"
results = []


def call(url, method="GET", body=None, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token

    req = urllib.request.Request(
        url,
        method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers=headers,
    )

    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def check(name, ok):
    results.append(bool(ok))
    print(("PASS " if ok else "FAIL ") + name)


def login(email, password):
    status, body = call(
        ID + "/auth/login",
        "POST",
        {"email": email, "password": password},
    )
    assert status == 200, (status, body)
    return body["access_token"]


def create_staff(role):
    email = f"{role}-{uuid.uuid4().hex[:8]}@example.com"
    password = "staff-password-123"

    subprocess.run(
        [
            sys.executable, "manage.py", "create_staff",
            "--email", email, "--role", role,
        ],
        cwd=ROOT / "services/identity",
        check=True,
        capture_output=True,
        env={**os.environ, "STAFF_PASSWORD": password},
    )
    return login(email, password)


def main():
    marker = uuid.uuid4().hex[:8]
    email = f"client-{marker}@example.com"
    password = "correct-horse-battery"

    status, body = call(
        ID + "/auth/register",
        "POST",
        {
            "email": email,
            "password": password,
            "full_name": "Test Client",
        },
    )
    assert status == 201, (status, body)

    client = login(email, password)
    operator = create_staff("operator")
    admin = create_staff("admin")

    check("No token: 401", call(URL)[0] == 401)
    check("Client: 403", call(URL, token=client)[0] == 403)
    check("Operator: 200", call(URL, token=operator)[0] == 200)
    check("Admin: 200", call(URL, token=admin)[0] == 200)

    status, body = call(URL + "?q=" + marker, token=operator)
    items = body.get("items", [])

    check(
        "Partial email search",
        status == 200 and len(items) == 1
        and items[0]["email"] == email,
    )

    required = {
        "id", "email", "full_name",
        "role", "kyc_status", "created_at",
    }

    check(
        "Required fields",
        bool(items) and required <= items[0].keys(),
    )

    status, body = call(
        URL + "?q=missing-" + uuid.uuid4().hex,
        token=operator,
    )
    check("Empty search", status == 200 and body.get("items") == [])

    print(f"\nTOTAL: {sum(results)}/{len(results)}")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
