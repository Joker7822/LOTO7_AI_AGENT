"""Research-only consensus selection and retrospective multiplicity diagnostics."""
from research.adaptive_rank_cash_mix import ARMS, SELECTION_CAP_YEN, _cash
from roi_first_governance import ROUND_COST_YEN, paired_signflip_yen
from roi_operational_risk import _cashflow_diagnostics, _paired_block_resampling

HORIZONS = (26, 52, 120)
MIN_HISTORY = max(HORIZONS)
COMPARED = (*ARMS[1:], "adaptive", "consensus")


def choose_consensus(prior, target):
    ids = [r["round"] for r in prior]
    if ids and ids != list(range(ids[0], target)):
        raise ValueError("consensus requires consecutive strictly prior rounds")
    if len(prior) < MIN_HISTORY:
        return {"arm": "R100", "reason": "warmup"}
    window = prior[-MIN_HISTORY:]
    cash = {arm: [_cash(r, arm) for r in window] for arm in ARMS}
    if any(v is None for values in cash.values() for v in values):
        return {"arm": "R100", "reason": "incomplete_prior_payouts"}
    scores, winners = {}, {}
    for n in HORIZONS:
        key = str(n)
        scores[key] = {arm: sum(min(v, SELECTION_CAP_YEN) for v in values[-n:])
                       for arm, values in cash.items()}
        winners[key] = max(ARMS, key=lambda a: (scores[key][a], -ARMS.index(a)))
    agreed = len(set(winners.values())) == 1
    candidate = winners[str(MIN_HISTORY)]
    return {"arm": candidate if agreed else "R100",
            "reason": "unanimous_horizons" if agreed else "disagreement_fallback",
            "winners": winners, "capped_payout_yen": scores,
            "first_prior_round": window[0]["round"], "last_prior_round": window[-1]["round"]}


def holm(pvalues):
    """Familywise adjustment of the declared baseline comparisons."""
    if any(not 0 <= p <= 1 for p in pvalues.values()):
        raise ValueError("invalid p-value")
    ordered = sorted(pvalues, key=lambda a: (pvalues[a], a))
    adjusted, running = {}, 0.0
    for i, arm in enumerate(ordered):
        running = max(running, min(1.0, (len(ordered)-i)*pvalues[arm]))
        adjusted[arm] = running
    return adjusted


def summarize(records):
    if not records:
        return {"status": "insufficient_history", "authorizes_promotion": False}
    ids = [r["round"] for r in records]
    if ids != list(range(ids[0], ids[-1]+1)):
        raise ValueError("consensus report requires consecutive rounds")
    for r in records:
        a = r["consensus_selection"]["arm"]
        if a not in ARMS or r["consensus"] != r[a]:
            raise ValueError("consensus grade differs from frozen arm")
    n = len(records)
    cost = n * ROUND_COST_YEN
    result = {"draws": n, "first_round": ids[0], "last_round": ids[-1],
              "reference_cost_yen_per_arm": cost,
              "selected_counts": {a: sum(r["consensus_selection"]["arm"] == a for r in records) for a in ARMS},
              "disagreement_fallbacks": sum(r["consensus_selection"]["reason"] == "disagreement_fallback" for r in records),
              "switches": sum(a["consensus_selection"]["arm"] != b["consensus_selection"]["arm"]
                              for a,b in zip(records, records[1:])),
              "authorizes_promotion": False}
    cash = {a: [_cash(r,a) for r in records] for a in (*ARMS, "adaptive", "consensus")}
    if any(v is None for values in cash.values() for v in values):
        return {**result, "status": "incomplete_payouts"}
    base = cash["R100"]
    comparisons = {}
    for arm in (*COMPARED,):
        values = cash[arm]
        delta = [a-b for a,b in zip(values,base)]
        comparisons[arm] = {"delta_yen": sum(delta),
            "roi_delta_percentage_points": 100*sum(delta)/cost,
            "delta_without_top_four_positive_yen": sum(delta)-sum(sorted((v for v in delta if v>0),reverse=True)[:4]),
            "paired_resampling": _paired_block_resampling(values,base)}
    return {**result, "status": "exploratory_historical_only",
            "arms": {a: {"payout_yen": sum(v), "roi": sum(v)/cost,
                         **_cashflow_diagnostics(v)} for a,v in cash.items()},
            "comparisons_vs_R100": comparisons,
            "consensus_minus_adaptive_yen": sum(cash["consensus"])-sum(cash["adaptive"])}


def family_audit(records):
    """One fixed family, full common post-warmup period, four-draw block signs."""
    if len(records) < 8:
        return {"status": "insufficient_history", "authorizes_promotion": False}
    cash = {a: [_cash(r,a) for r in records] for a in ("R100", *COMPARED)}
    if any(v is None for values in cash.values() for v in values):
        return {"status": "incomplete_payouts", "authorizes_promotion": False}
    tests = {}
    for arm in COMPARED:
        delta = [a-b for a,b in zip(cash[arm],cash["R100"])]
        blocks = [sum(delta[i:i+4]) for i in range(0,len(delta),4)]
        tests[arm] = paired_signflip_yen(blocks, seed=20261216)
    adjusted = holm({a: v["one_sided_p"] for a,v in tests.items()})
    return {"status": "exploratory_historical_only", "draws": len(records),
            "family": list(COMPARED), "block_draws": 4, "tests": tests,
            "holm_adjusted_p": adjusted, "alpha": .05,
            "reject_after_holm": {a: p < .05 for a,p in adjusted.items()},
            "authorizes_promotion": False,
            "limitations": "Approximate block-sign symmetry assumption; selected on reused historical outcomes. Holm covers this family only, not prior research or repeated inspection."}


def consensus_report(records):
    for i,r in enumerate(records):
        if r["consensus_selection"] != choose_consensus(records[:i],r["round"]):
            raise ValueError("consensus selection does not match prior evidence")
    active = records[MIN_HISTORY:]
    return {"version": "multihorizon-rank-cash-v1", "horizons": list(HORIZONS),
            "selection_cap_yen": SELECTION_CAP_YEN, "min_history": MIN_HISTORY,
            "periods": {"all": summarize(records), "after_common_warmup": summarize(active),
                        **{f"last{n}": summarize(active[-n:]) for n in HORIZONS}},
            "multiplicity": family_audit(active), "records": records,
            "production_changed": False, "authorizes_promotion": False,
            "future_oos_confirmed": False, "actual_purchase_verified": False}
