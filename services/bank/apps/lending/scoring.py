"""Скоринг заявки (Алина). Правила версионируются."""
RULES_VERSION = "v1-draft"

APPROVE_FROM = 70  # болжамды шектер: жоба кестесінен алыңыз
MANUAL_FROM = 40
BASE_SCORE = 50


def _rules(income: int, obligations: int, amount: int, term: int, age: int):
    """Қолданылған ережелер тізімі: (код, ұпай). Тек бүтін сандар."""
    hits: list[tuple[str, int]] = []

    # Қарыз жүктемесі (DTI) bps-пен: 3000 = 30%
    dti_bps = obligations * 10000 // income
    if dti_bps <= 3000:
        hits.append(("low_debt_load", 30))
    elif dti_bps > 7000:
        hits.append(("very_high_debt_load", -40))
    elif dti_bps > 5000:
        hits.append(("high_debt_load", -30))

    # Болжамды айлық төлем (пайызсыз) табысқа қатынасы
    installment_bps = (amount // term) * 10000 // income
    if installment_bps > 4000:
        hits.append(("installment_too_large", -30))
    elif installment_bps <= 2000:
        hits.append(("installment_comfortable", 10))

    # Жас
    if 21 <= age <= 60:
        hits.append(("age_in_range", 10))
    else:
        hits.append(("age_out_of_range", -10))
    return hits


def score_application(
    income_minor: int,
    obligations_minor: int,
    amount_minor: int,
    term_months: int,
    age: int,
):
    """Возвращает (score, decision: approve|manual|reject, reasons)."""
    if income_minor <= 0:
        return 0, "reject", ["no_income"]
    if term_months <= 0 or amount_minor <= 0 or obligations_minor < 0:
        raise ValueError("қате параметрлер")
    if age < 18:
        return 0, "reject", ["underage"]

    hits = _rules(income_minor, obligations_minor, amount_minor, term_months, age)
    score = BASE_SCORE + sum(p for _, p in hits)

    if score >= APPROVE_FROM:
        return score, "approve", []
    negatives = sorted((h for h in hits if h[1] < 0), key=lambda h: h[1])
    reasons = [code for code, _ in negatives[:3]]
    decision = "manual" if score >= MANUAL_FROM else "reject"
    return score, decision, reasons