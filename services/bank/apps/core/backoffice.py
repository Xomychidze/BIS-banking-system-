from py_common.drf_auth import JWTAuthentication, has_role
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Account, AccountKind, Card
from .views import account_out, card_out


class ClientAccountsView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [has_role("operator", "admin")]

    def get(self, request, user_id):
        accounts = Account.objects.filter(
            owner_id=user_id,
            kind=AccountKind.CUSTOMER,
        ).order_by("created_at", "id")

        cards = Card.objects.filter(
            owner_id=user_id,
            account__owner_id=user_id,
            account__kind=AccountKind.CUSTOMER,
        ).order_by("created_at", "id")

        return Response({
            "accounts": [account_out(a) for a in accounts],
            "cards": [card_out(c) for c in cards],
        })
