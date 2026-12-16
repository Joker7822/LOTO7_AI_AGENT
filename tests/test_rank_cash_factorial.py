import numpy as np
import pytest

from research.rank_cash_factorial import (
    ARMS, blend_portfolios, summarize_factorial, factorial_report,
)
from test_roi_cash_agent_v2 import sample, ranking


def test_factorial_portfolios_are_deterministic_and_keep_same_blended35():
    h, b, p = sample(105)
    rank, plain, optimized = blend_portfolios(h[:-1], b[:-1], p[:-1], ranking())
    assert sorted(rank) == list(range(1, 38))
    assert rank == blend_portfolios(h[:-1], b[:-1], p[:-1], ranking())[0]
    for tickets in (plain, optimized):
        assert len(tickets) == 5
        assert all(len(t) == 7 for t in tickets)
        assert sorted(n for t in tickets for n in t) == sorted(rank[:35])
    h[-1] = 0
    b[-1] = 0
    p[-1] = 0
    assert (rank, plain, optimized) == blend_portfolios(h[:-1], b[:-1], p[:-1], ranking())
    with pytest.raises(ValueError, match="prefix length"):
        blend_portfolios(h, b[:-1], p, ranking())


def test_factorial_contrasts_reconcile_and_use_full_cost():
    records = [{"round": i, **{arm: {"cash": v} for arm, v in
                zip(ARMS, (100, 200, 300, 500))}} for i in range(105, 115)]
    report = summarize_factorial(records)
    assert report["reference_cost_yen_per_arm"] == 15000
    assert report["arms"]["blend_v4"]["payout_yen"] == 5000
    assert report["arms"]["blend_v4"]["roi"] == 5000 / 15000
    c = report["comparisons"]
    assert c["ranking_effect_rank_order"]["delta_yen"] == 2000
    assert c["ranking_effect_v4"]["delta_yen"] == 3000
    assert c["allocation_effect_champion"]["delta_yen"] == 1000
    assert c["allocation_effect_blend"]["delta_yen"] == 2000
    assert c["combined_vs_champion_rank"]["delta_yen"] == 4000
    assert c["ranking_effect_v4"]["delta_without_top_four_positive_yen"] == 1800
    assert report["ranking_allocation_interaction_yen"] == 1000
    assert report["authorizes_promotion"] is False
    assert factorial_report(records)["production_changed"] is False


def test_factorial_refuses_missing_invalid_and_nonconsecutive_evidence():
    row = {"round": 105, **{arm: {"cash": 0} for arm in ARMS}}
    assert summarize_factorial([])["status"] == "insufficient_history"
    assert summarize_factorial([{**row, "blend_v4": {"cash": None}}])["status"] == "incomplete_payouts"
    with pytest.raises(ValueError, match="invalid factorial payout"):
        summarize_factorial([{**row, "blend_v4": {"cash": -1}}])
    with pytest.raises(ValueError, match="consecutive"):
        summarize_factorial([row, {**row, "round": 107}])
