import sys
import subprocess
from pathlib import Path
import uuid

from smoke_clients import (
    ID, URL, call, check,
    login, create_staff, results,
)

BANK = "http://127.0.0.1:8001/api/v1"
PROXY = "http://localhost:4200/api/v1"


def main():
    marker = uuid.uuid4().hex[:8]
    email = f"details-{marker}@example.com"
    password = "correct-horse-battery"

    status, body = call(
        ID + "/auth/register",
        "POST",
        {
            "email": email,
            "password": password,
            "full_name": "Details Test Client",
        },
    )
    assert status == 201, (status, body)

    client = login(email, password)
    operator = create_staff("operator")
    admin = create_staff("admin")

    status, body = call(
        URL + "?q=" + marker,
        token=operator,
    )

    assert status == 200
    assert len(body["items"]) == 1

    user_id = body["items"][0]["id"]
    path = f"/backoffice/clients/{user_id}/accounts"
    endpoint = BANK + path

    check("Unauthorized: 401",
          call(endpoint)[0] == 401)

    check("Client: 403",
          call(endpoint, token=client)[0] == 403)

    check("Operator: 200",
          call(endpoint, token=operator)[0] == 200)

    check("Admin: 200",
          call(endpoint, token=admin)[0] == 200)

    status, data = call(endpoint, token=operator)

    check("Response structure",
          status == 200
          and isinstance(data.get("accounts"), list)
          and isinstance(data.get("cards"), list))

    check("New client: empty accounts",
          data.get("accounts") == [])

    check("New client: empty cards",
          data.get("cards") == [])

    check("Read-only endpoint: POST rejected",
          call(endpoint, "POST", {}, operator)[0] == 405)

    status, proxied = call(
        PROXY + path,
        token=operator,
    )

    check("Frontend proxy",
          status == 200 and proxied == data)


    other_email = f"other-{marker}@example.com"

    status, _ = call(
        ID + "/auth/register",
        "POST",
        {
            "email": other_email,
            "password": password,
            "full_name": "Other Test Client",
        },
    )
    assert status == 201

    status, other = call(
        URL + "?q=" + other_email,
        token=operator,
    )
    assert status == 200
    assert len(other["items"]) == 1

    other_id = other["items"][0]["id"]

    seed = f"""
import uuid
from apps.core.models import Card
from apps.core.services.ledger import open_account

for owner in ['{user_id}', '{other_id}']:
    account = open_account(uuid.UUID(owner), 'KZT')

    Card.objects.create(
        account=account,
        owner_id=uuid.UUID(owner),
        brand='visa',
        bin='411111',
        last4='1234',
        pan_hash=uuid.uuid4().hex + uuid.uuid4().hex,
        expiry_month=12,
        expiry_year=2030,
        holder_name='TEST CLIENT',
        status='active',
    )
"""

    subprocess.run(
        [sys.executable, "manage.py", "shell", "-c", seed],
        cwd=Path(__file__).resolve().parents[1] / "services/bank",
        check=True,
        capture_output=True,
        text=True,
    )

    status, data = call(endpoint, token=operator)

    accounts = data.get("accounts", [])
    cards = data.get("cards", [])

    check("Client has one account",
          status == 200 and len(accounts) == 1)

    check("Client has one card",
          len(cards) == 1)

    check("Card belongs to client account",
          bool(accounts) and bool(cards)
          and cards[0]["account_id"] == accounts[0]["id"])

    check("Card number masked",
          bool(cards)
          and cards[0]["masked_number"] == "•••• •••• •••• 1234")

    check("No sensitive card secrets",
          bool(cards)
          and not {"pan", "cvv", "pan_hash"}.intersection(cards[0]))

    other_endpoint = BANK + f"/backoffice/clients/{other_id}/accounts"
    other_status, other_data = call(other_endpoint, token=operator)

    check("Account ownership isolation",
          other_status == 200
          and len(accounts) == 1
          and len(other_data.get("accounts", [])) == 1
          and accounts[0]["id"] != other_data["accounts"][0]["id"])

    check("Card ownership isolation",
          len(cards) == 1
          and len(other_data.get("cards", [])) == 1
          and cards[0]["id"] != other_data["cards"][0]["id"])

    status, proxied = call(PROXY + path, token=operator)

    check("Populated frontend proxy",
          status == 200 and proxied == data)

    print("Demo client:", email)
    print("Client ID:", user_id)

    print(f"\nTOTAL: {sum(results)}/{len(results)}")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
