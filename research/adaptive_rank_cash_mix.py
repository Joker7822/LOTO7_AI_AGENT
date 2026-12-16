"""Exploratory rank mix selector; never writes or authorizes Production."""
from numbers import Integral

from research.ranking_selection_diagnostics import frequency_ranking, equal_rank_blend
from research.roi_cash_robust_v3 import refine
from research.roi_cash_cooccurrence_v4 import refine_cooccurrence
from roi_operational_risk import _cashflow_diagnostics, _paired_block_resampling
from roi_first_governance import ROUND_COST_YEN

WEIGHTS = (100, 75, 50, 25, 0)
ARMS = tuple(f"R{weight}" for weight in WEIGHTS)
MIN_OBSERVATIONS = 52
WINDOW = 120
SELECTION_CAP_YEN = 6000
LABELS = set(range(1, 38))


def weighted_rank(champion, frequency, weight):
    a, b = list(champion), list(frequency)
    if len(a) != 37 or len(b) != 37 or set(a) != LABELS or set(b) != LABELS:
        raise ValueError("expected complete rankings")
    if type(weight) is not int or weight not in WEIGHTS:
        raise ValueError("unregistered rank weight")
    if weight == 100:
        return a
    if weight == 0:
        return b
    if weight == 50:
        return equal_rank_blend(a, b)
    x, y = {n: i for i, n in enumerate(a)}, {n: i for i, n in enumerate(b)}
    return sorted(LABELS, key=lambda n: (weight*x[n] + (100-weight)*y[n], x[n]))


def freeze_mix_arms(history, bonus, payouts, champion, champion_tickets, blend, blend_tickets):
    """Reuse the existing 100/50 controls; fit other arms on the same prefix."""
    if not len(history) == len(bonus) == len(payouts):
        raise ValueError("prefix length mismatch")
    frequency = frequency_ranking(history)
    rankings, portfolios = {}, {}
    cache = {}
    for weight, arm in zip(WEIGHTS, ARMS):
        rank = weighted_rank(champion, frequency, weight)
        if weight == 50 and rank != list(blend):
            raise ValueError("R50 control mismatch")
        if weight == 100:
            tickets = champion_tickets
        elif weight == 50:
            tickets = blend_tickets
        elif tuple(rank) in cache:
            tickets = cache[tuple(rank)]
        else:
            robust, _ = refine(history, bonus, payouts, rank)
            tickets, _ = refine_cooccurrence(history, bonus, payouts, rank, start=robust)
        if (len(tickets) != 5 or any(len(t) != 7 for t in tickets)
                or sorted(n for t in tickets for n in t) != sorted(rank[:35])):
            raise ValueError("rank mix violates disjoint35")
        rankings[arm] = rank
        portfolios[arm] = tickets
        cache[tuple(rank)] = tickets
    return rankings, portfolios


def _cash(row, arm):
    value = row[arm]["cash"]
    if value is not None and (isinstance(value, bool) or not isinstance(value, Integral) or value < 0):
        raise ValueError("invalid rank mix payout")
    return None if value is None else int(value)


def choose_mix(prior, target):
    """Use settled, consecutive prior rows only; prefer R100 on ties."""
    ids = [r["round"] for r in prior]
    if ids and ids != list(range(ids[0], target)):
        raise ValueError("selector requires consecutive strictly prior observations")
    window = prior[-WINDOW:]
    cash = {arm: [_cash(r, arm) for r in window] for arm in ARMS}
    if len(window) < MIN_OBSERVATIONS:
        return {"arm": "R100", "reason": "warmup", "observations": len(window)}
    if any(v is None for values in cash.values() for v in values):
        return {"arm": "R100", "reason": "incomplete_prior_payouts", "observations": len(window)}
    scores = {arm: sum(min(v, SELECTION_CAP_YEN) for v in values) for arm, values in cash.items()}
    winner = max(ARMS, key=lambda arm: (scores[arm], -ARMS.index(arm)))
    return {"arm": winner, "reason": "prior_capped_cash", "observations": len(window),
            "first_prior_round": window[0]["round"], "last_prior_round": window[-1]["round"],
            "capped_payout_yen": scores}


def summarize_mix(records):
    if not records:
        return {"status": "insufficient_history", "authorizes_promotion": False}
    ids = [r["round"] for r in records]
    if ids != list(range(ids[0], ids[-1]+1)):
        raise ValueError("rank mix requires consecutive rounds")
    n = len(records)
    cost = n * ROUND_COST_YEN
    result = {"status": "incomplete_payouts", "draws": n, "first_round": ids[0],
              "last_round": ids[-1], "reference_cost_yen_per_arm": cost,
              "selected_counts": {arm: sum(r["selection"]["arm"] == arm for r in records) for arm in ARMS},
              "authorizes_promotion": False}
    for r in records:
        if r["selection"]["arm"] not in ARMS or r["adaptive"] != r[r["selection"]["arm"]]:
            raise ValueError("adaptive outcome disagrees with frozen selection")
    cash = {arm: [_cash(r, arm) for r in records] for arm in (*ARMS, "adaptive")}
    if any(v is None for values in cash.values() for v in values):
        return result
    base = cash["R100"]
    # Common removal: zero the same baseline-largest payout round in all arms.
    peak = max(range(n), key=lambda i: base[i])
    comparisons = {}
    for arm in (*ARMS[1:], "adaptive"):
        values = cash[arm]
        delta = [a-b for a,b in zip(values, base)]
        blocks = [sum(delta[i:i+120]) for i in range(0,n-119,120)]
        comparisons[arm] = {
            "delta_yen": sum(delta),
            "roi_delta_percentage_points": 100*sum(delta)/cost,
            "delta_excluding_common_peak_yen": sum(delta)-delta[peak],
            "delta_without_top_four_positive_yen": sum(delta)-sum(sorted((d for d in delta if d>0),reverse=True)[:4]),
            "paired_resampling": _paired_block_resampling(values, base),
            "complete_120_draw_blocks": len(blocks),
            "positive_complete_blocks": sum(v>0 for v in blocks),
        }
    return {**result, "status": "exploratory_historical_only",
            "common_peak_round": ids[peak],
            "arms": {arm: {"payout_yen": sum(values), "roi": sum(values)/cost,
                           "roi_without_common_peak": (sum(values)-values[peak])/cost,
                           **_cashflow_diagnostics(values)} for arm,values in cash.items()},
            "comparisons_vs_R100": comparisons}


def mix_report(records):
    for i, row in enumerate(records):
        if row["selection"] != choose_mix(records[:i], row["round"]):
            raise ValueError("selection does not match strictly prior evidence")
    active = records[MIN_OBSERVATIONS:]
    return {"version": "adaptive-rank-cash-mix-v1", "weights": list(WEIGHTS),
            "min_observations": MIN_OBSERVATIONS, "selection_window": WINDOW,
            "selection_cap_yen": SELECTION_CAP_YEN,
            "periods": {"all": summarize_mix(records), "after_warmup": summarize_mix(active),
                        **{f"last{n}": summarize_mix(active[-n:]) for n in (120,60,30)}},
            "records": records, "production_changed": False, "authorizes_promotion": False,
            "future_oos_confirmed": False, "actual_purchase_verified": False,
            "limitations": "Retrospective exploratory comparison, pointwise intervals; no proven future edge."}
