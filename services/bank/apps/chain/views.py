"""HTTP журнала-цепочки. Читать и проверять может любой вошедший клиент: это прозрачность, не секрет."""
from datetime import UTC

from django.db import connection
from py_common.drf_auth import JWTAuthentication, has_role
from py_common.problem import ProblemError
from rest_framework.response import Response
from rest_framework.views import APIView

from . import seal
from .models import ChainBlock


def _iso(m):
    return m.astimezone(UTC).isoformat().replace("+00:00", "Z")


def block_out(b: ChainBlock) -> dict:
    return {"height": b.height, "block_hash": b.block_hash, "prev_hash": b.prev_hash, "merkle_root": b.merkle_root,
            "first_posting_id": b.first_posting_id, "last_posting_id": b.last_posting_id,
            "postings_count": b.postings_count, "sealed_at": _iso(b.sealed_at)}


class ChainView(APIView):
    def get(self, request):
        seal.seal()  # лениво запечатываем новое: квитанции всегда внутри блока
        blocks = list(ChainBlock.objects.order_by("-height")[:20])
        head = blocks[0] if blocks else None
        return Response({
            "height": head.height if head else 0,
            "head_hash": head.block_hash if head else seal.merkle.GENESIS,
            "pending_postings": seal.pending_count(),
            "blocks": [block_out(b) for b in blocks],
            "anchor_hint": "head_hash можно записать в публичный блокчейн (например, calldata транзакции в Sepolia): "
                           "так даже администратор банка не сможет незаметно переписать историю.",
        })


class ChainVerifyView(APIView):
    def post(self, request):
        seal.seal()
        return Response(seal.verify())


class ChainSealView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [has_role("operator", "admin")]

    def post(self, request):
        b = seal.seal()
        return Response({"sealed": block_out(b) if b else None})


class TransferProofView(APIView):
    """Блокчейн-квитанция перевода: проводки, путь Меркла, блок. Только участнику перевода (чужой = 404)."""

    def get(self, request, transfer_id):
        with connection.cursor() as cur:
            cur.execute(
                "SELECT t.entry_id FROM transfers t JOIN accounts f ON f.id = t.from_account_id "
                "JOIN accounts d ON d.id = t.to_account_id "
                "WHERE t.id = %s AND (f.owner_id = %s OR d.owner_id = %s)",
                [transfer_id, request.user.id, request.user.id],
            )
            row = cur.fetchone()
        if row is None:
            raise ProblemError("transfer_not_found", "Перевод не найден", 404)
        return Response(seal.proof_for_entry(row[0]))
