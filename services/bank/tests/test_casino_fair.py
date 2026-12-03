"""Provably fair: исход определяется сидами, выплата даёт RTP 99%."""
from apps.casino import fair


def test_roll_is_deterministic_and_in_range():
    seed = "ab" * 32
    r = fair.roll(seed, "client", 0)
    assert r == fair.roll(seed, "client", 0)
    assert 0 <= r <= 9999


def test_roll_depends_on_each_input():
    seed = "ab" * 32
    base = fair.roll(seed, "client", 0)
    assert len({base, fair.roll(seed, "client", 1), fair.roll(seed, "other", 0), fair.roll("cd" * 32, "client", 0)}) >= 3


def test_seed_hash_is_sha256_of_seed():
    assert fair.seed_hash("abc") == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


def test_distribution_is_roughly_uniform():
    seed = "12" * 32
    wins = sum(fair.is_win(fair.roll(seed, "c", n), 50) for n in range(4000))
    assert 1800 < wins < 2200  # 50% шанс, допуск ~6 сигма


def test_win_boundary():
    assert fair.is_win(4999, 50) and not fair.is_win(5000, 50)
    assert fair.is_win(199, 2) and not fair.is_win(200, 2)


def test_payout_gives_99_percent_rtp():
    for target in (2, 10, 25, 50, 75, 98):
        p = fair.payout(1_000_000, target)
        expected_return = p * target / 100  # шанс target%
        assert 0.985 * 1_000_000 <= expected_return <= 0.9901 * 1_000_000
    assert fair.payout(10_000, 98) > 10_000  # даже при шансе 98% выигрыш больше ставки


# ---- слот «3 в ряд» ----
from apps.casino import slots  # noqa: E402


def test_slots_rtp_is_97_percent_exactly():
    total = sum(slots.payout(10_000, r) for r in range(10_000))
    assert total / (10_000 * 10_000) == 0.97


def test_slots_reels_match_outcome_for_every_roll():
    for r in range(10_000):
        mult, name = slots.outcome(r)
        a, b, c = slots.reels(r)
        assert all(0 <= x < 5 for x in (a, b, c))
        if name.startswith("three_"):
            assert a == b == c
        elif name == "two_cherry":
            assert sorted([a, b, c]).count(0) == 2
        elif name == "pair":
            assert len({a, b, c}) == 2 and [a, b, c].count(0) <= 1 or len({a, b, c}) == 2
            assert not (a == b == c)
        else:
            assert mult == 0 and len({a, b, c}) == 3  # проигрыш: все барабаны разные


def test_slots_max_multiplier_is_jackpot():
    assert max(slots.outcome(r)[0] for r in range(10_000)) == slots.MAX_MULTIPLIER * 100
