"""Research-only two-by-two comparison of ranking and cash/cooccurrence allocation."""
from numbers import Integral

from research.ranking_selection_diagnostics import frequency_ranking, equal_rank_blend
from research.roi_cash_robust_v3 import refine
from research.roi_cash_cooccurrence_v4 import refine_cooccurrence
from roi_operational_risk import _cashflow_diagnostics, _paired_block_resampling
from roi_first_governance import ROUND_COST_YEN

ARMS = ("champion_rank", "champion_v4", "blend_rank", "blend_v4")


def blend_portfolios(history, bonus, payouts, champion):
    """Freeze the challenger arms using prior draws only."""
    if len(history) != len(bonus) or len(history) != len(payouts):
        raise ValueError("prefix length mismatch")
    rank = equal_rank_blend(champion, frequency_ranking(history))
    plain = [tuple(sorted(rank[i:i+7])) for i in range(0, 35, 7)]
    robust, _ = refine(history, bonus, payouts, rank)
    optimized, _ = refine_cooccurrence(history, bonus, payouts, rank, start=robust)
    for tickets in (plain, optimized):
        if (len(tickets) != 5 or any(len(t) != 7 for t in tickets)
                or sorted(n for t in tickets for n in t) != sorted(rank[:35])):
            raise ValueError("factorial arm violates disjoint35")
    return rank, plain, optimized


def summarize_factorial(records):
    """Pair all arms on the same draws and retain every hypothetical cost."""
    if not records:
        return {"status": "insufficient_history", "authorizes_promotion": False}
    ids = [r["round"] for r in records]
    if ids != list(range(ids[0], ids[-1]+1)):
        raise ValueError("factorial requires consecutive chronological rounds")
    cash = {arm: [r[arm]["cash"] for r in records] for arm in ARMS}
    for values in cash.values():
        if any(v is not None and (isinstance(v, bool) or not isinstance(v, Integral) or v < 0)
               for v in values):
            raise ValueError("invalid factorial payout")
    n = len(ids)
    result = {"status": "incomplete_payouts", "draws": n, "first_round": ids[0],
              "last_round": ids[-1], "authorizes_promotion": False}
    if any(v is None for values in cash.values() for v in values):
        return result
    cash = {arm: [int(v) for v in values] for arm, values in cash.items()}
    cost = n * ROUND_COST_YEN
    comparisons = {}
    for name, a, b in (
        ("ranking_effect_rank_order", "blend_rank", "champion_rank"),
        ("ranking_effect_v4", "blend_v4", "champion_v4"),
        ("allocation_effect_champion", "champion_v4", "champion_rank"),
        ("allocation_effect_blend", "blend_v4", "blend_rank"),
        ("combined_vs_champion_rank", "blend_v4", "champion_rank"),
    ):
        delta = [x-y for x,y in zip(cash[a],cash[b])]
        comparisons[name] = {
            "delta_yen": sum(delta),
            "roi_delta_percentage_points": 100 * sum(delta) / cost,
            "delta_without_top_four_positive_yen": sum(delta)-sum(sorted((d for d in delta if d>0),reverse=True)[:4]),
            "paired_resampling": _paired_block_resampling(cash[a],cash[b]),
        }
    interaction = sum(cash["blend_v4"])-sum(cash["blend_rank"])-sum(cash["champion_v4"])+sum(cash["champion_rank"])
    return {**result, "status": "exploratory_historical_only",
            "reference_cost_yen_per_arm": cost,
            "arms": {arm: {"payout_yen": sum(values), "roi": sum(values)/cost,
                           **_cashflow_diagnostics(values)} for arm, values in cash.items()},
            "comparisons": comparisons,
            "ranking_allocation_interaction_yen": interaction,
            "actual_purchase_verified": False, "future_oos_confirmed": False}


def factorial_report(records):
    return {"version": "rank-cash-factorial-v1",
            "ranking_policy": "fixed_equal_borda_champion_and_prior_cumulative_frequency",
            "allocation_policy": "rank_order_vs_existing_v4_refinement",
            "periods": {"all_trained": summarize_factorial(records),
                        **{f"last{n}": summarize_factorial(records[-n:]) for n in (120,60,30)}},
            "records": records,
            "production_changed": False, "authorizes_promotion": False,
            "limitations": "Reused historical outcomes; pointwise resampling only, no independent future evidence."}
