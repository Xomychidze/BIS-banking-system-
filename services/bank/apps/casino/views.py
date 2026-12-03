"""HTTP казино. Контракт: openapi.yaml. Чужие ставки = 404."""
import uuid
from datetime import UTC

from apps.core.services import public
from py_common.idempotency import idempotent
from py_common.problem import ProblemError
from rest_framework.response import Response
from rest_framework.views import APIView

from . import fair, games, slots
from .models import CasinoBet, CasinoSeed


def _m(v):
    return {"amount_minor": v, "currency": games.CURRENCY}


def _iso(m):
    return m.astimezone(UTC).isoformat().replace("+00:00", "Z")


def seed_out(s: CasinoSeed, reveal=False) -> dict:
    return {"id": str(s.id), "server_seed_hash": s.server_seed_hash, "client_seed": s.client_seed, "nonce": s.nonce,
            "active": s.active, "server_seed": s.server_seed if (reveal or not s.active) else None,
            "revealed_at": _iso(s.revealed_at) if s.revealed_at else None}


def bet_out(b: CasinoBet) -> dict:
    s = b.seed
    extra = {}
    if b.game == "slots":
        extra = {"reels": [slots.SYMBOLS[i] for i in slots.reels(b.roll)], "multiplier": slots.outcome(b.roll)[0] / 100}
    return {**extra, "id": str(b.id), "game": b.game, "amount": _m(b.amount_minor), "target": b.target,
            "roll": b.roll / 100, "roll_hundredths": b.roll, "win": b.win, "payout": _m(b.payout_minor),
            "net": _m(b.net_minor), "nonce": b.nonce, "seed_hash": s.server_seed_hash, "client_seed": s.client_seed,
            "server_seed": s.server_seed if not s.active else None, "created_at": _iso(b.created_at)}


def _body(request):
    if not isinstance(request.data, dict):
        raise games._err("body", "ожидается JSON-объект")  # noqa: SLF001
    return request.data


class RulesView(APIView):
    def get(self, request):
        uid = request.user.id
        return Response({
            "game": "dice", "currency": games.CURRENCY, "rtp_percent": fair.RTP_NUM, "house_edge_percent": 100 - fair.RTP_NUM,
            "min_bet": _m(games.MIN_BET), "max_bet": _m(games.MAX_BET), "max_payout": _m(games.MAX_PAYOUT),
            "daily_loss_limit": _m(games.loss_limit(uid)), "lost_last_24h": _m(games.lost_last_24h(uid)),
            "games": ["dice", "slots"],
            "slots": {"rtp_percent": slots.RTP_PERCENT, "symbols": slots.SYMBOLS, "paytable": slots.PAYTABLE,
                      "max_bet": _m(games.MAX_PAYOUT // slots.MAX_MULTIPLIER)},
            "how_it_works": "Бросок 0.00-99.99 считается как HMAC-SHA256(server_seed, client_seed:nonce). "
                            "Хэш server_seed показан до ставок, сам сид раскрывается при замене пары.",
            "demo": "Игра на демо-деньгах учебного банка.",
        })


class SeedView(APIView):
    def get(self, request):
        return Response(seed_out(games.active_seed(request.user.id)))


class SeedRotateView(APIView):
    def post(self, request):
        client_seed = request.data.get("client_seed") if isinstance(request.data, dict) else None
        new, old = games.rotate_seed(request.user.id, client_seed)
        return Response({"active": seed_out(new), "revealed": seed_out(old, reveal=True) if old else None}, status=201)


class BetListCreateView(APIView):
    def get(self, request):
        items = CasinoBet.objects.filter(user_id=request.user.id).select_related("seed").order_by("-created_at")[:50]
        return Response({"items": [bet_out(b) for b in items]})

    @idempotent(public.IdempotencyRecord)
    def post(self, request):
        body = _body(request)
        try:
            account_id = uuid.UUID(str(body.get("account_id")))
        except ValueError:
            raise games._err("account_id", "ожидается uuid") from None  # noqa: SLF001
        amount = body.get("amount")
        if not isinstance(amount, dict) or amount.get("currency") != games.CURRENCY:
            raise games._err("amount", "ожидается {amount_minor (целое), currency: KZT}")  # noqa: SLF001
        public.require_kyc(request.user.id)
        bet = games.place_bet(user_id=request.user.id, account_id=account_id, amount_minor=amount.get("amount_minor"),
                              target=body.get("target"), game=body.get("game", "dice"))
        return Response(bet_out(bet), status=201)


class BetVerifyView(APIView):
    """Пересчитать исход ставки по раскрытым сидам. Пока сид активен, раскрыть его нельзя: замените пару."""

    def get(self, request, bet_id):
        b = CasinoBet.objects.select_related("seed").filter(id=bet_id, user_id=request.user.id).first()
        if b is None:
            raise ProblemError("not_found", "Ставка не найдена", 404)
        s = b.seed
        if s.active:
            return Response({"verifiable": False, "reason": "Серверный сид ещё не раскрыт: замените пару сидов (POST /casino/seed/rotate)"})
        value = fair.roll(s.server_seed, s.client_seed, b.nonce)
        win_ok = (slots.payout(b.amount_minor, value) > b.amount_minor) == b.win if b.game == "slots" else fair.is_win(value, b.target) == b.win
        return Response({
            "verifiable": True, "hash_matches": fair.seed_hash(s.server_seed) == s.server_seed_hash,
            "recomputed_roll": value / 100, "roll": b.roll / 100, "roll_matches": value == b.roll,
            "win_matches": win_ok,
        })
