from py_common.drf_auth import JWTAuthentication, has_role
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Role, User


class ClientsView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [has_role("operator", "admin")]

    def get(self, request):
        q = request.query_params.get("q", "").strip()

        clients = User.objects.filter(role=Role.CLIENT)

        if q:
            clients = clients.filter(email__icontains=q)

        clients = clients.order_by("-created_at", "id")

        return Response({
            "items": [
                {
                    "id": str(client.id),
                    "email": client.email,
                    "full_name": client.full_name,
                    "role": client.role,
                    "kyc_status": client.kyc_status,
                    "created_at": client.created_at.isoformat(),
                }
                for client in clients
            ]
        })
