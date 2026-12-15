"""Research-only matched comparison: one rank-35 slot is replaced by rank 1."""
from __future__ import annotations

from math import comb
from statistics import mean

from top1_overlap34 import validate_tickets
from roi_operational_risk import _paired_block_resampling
from roi_first_governance import ROUND_COST_YEN


def matched_ranked_geometry(ranking):
    """Hold four tickets fixed; replace rank 35 in ticket five by rank 1."""
    ranking = list(ranking)
    if len(ranking) != 37 or set(ranking) != set(range(1, 38)):
        raise ValueError("expected complete ranking permutation")
    disjoint = [tuple(sorted(ranking[i:i + 7])) for i in range(0, 35, 7)]
    shared = disjoint[:4] + [tuple(sorted([*ranking[28:34], ranking[0]]))]
    # The validator expects the two anchor-bearing tickets first.
    validate_tickets([shared[0], shared[4], *shared[1:4]], ranking[0])
    return disjoint, shared


def geometry_cash_summary(rows):
    trained = [r for r in rows if r["round"] >= 101]
    if not trained:
        raise ValueError("no trained geometry observations")
    periods = {}
    for name, subset in (("trained_101_plus", trained),
                         *((f"recent_{n}", trained[-n:]) for n in (120, 60, 30))):
        complete = all(r["disjoint_payout"] is not None and r["shared_payout"] is not None
                       for r in subset)
        item = {
            "draws": len(subset), "first_round": subset[0]["round"],
            "last_round": subset[-1]["round"], "payouts_complete": complete,
            "mean_max_hits_disjoint": mean(r["disjoint_max_hits"] for r in subset),
            "mean_max_hits_shared": mean(r["shared_max_hits"] for r in subset),
            "top1_hit_rate": mean(r["top1_hit"] for r in subset),
            "rank35_hit_rate": mean(r["rank35_hit"] for r in subset),
        }
        if complete:
            a = [r["shared_payout"] for r in subset]
            b = [r["disjoint_payout"] for r in subset]
            cost = len(subset) * ROUND_COST_YEN
            deltas = [x - y for x, y in zip(a, b)]
            item.update({
                "reference_cost_yen_per_arm": cost,
                "shared_payout_yen": sum(a), "disjoint_payout_yen": sum(b),
                "shared_roi": sum(a) / cost, "disjoint_roi": sum(b) / cost,
                "roi_delta_percentage_points": 100 * sum(deltas) / cost,
                "delta_excluding_top_four_positive_contributions_yen":
                    sum(deltas) - sum(sorted((d for d in deltas if d > 0), reverse=True)[:4]),
                "paired_resampling": _paired_block_resampling(a, b),
            })
        periods[name] = item
    return {
        "version": "ranked34-vs35-matched-cash-v1",
        "scope": "retrospective_strict_prefix_research_only",
        "contrast": "replace_rank35_by_rank1_in_fifth_rank_order_ticket",
        "periods": periods,
        "fair_draw_first_prize_probability_per_arm": 5 / comb(37, 7),
        "actual_purchase_verified": False,
        "production_changed": False, "authorizes_promotion": False,
    }


def geometry_cash_markdown(report):
    lines = ["# 同一順位での35非重複・34共有比較", "",
             "順位順配置の第5口のみ35位を1位で置換。他の4口を固定。",
             "公表払戻額による仮想比較。将来の回収率・本番採用を保証しない。", "",
             "| 期間 | 回数 | 35非重複 ROI | 34共有 ROI | 差 (pt) |",
             "|---|---:|---:|---:|---:|"]
    for name, item in report["periods"].items():
        if not item["payouts_complete"]:
            lines.append(f"| {name} | {item['draws']} | 不明 | 不明 | 不明 |")
            continue
        lines.append(f"| {name} | {item['draws']} | {100*item['disjoint_roi']:.2f}% | "
                     f"{100*item['shared_roi']:.2f}% | {item['roi_delta_percentage_points']:+.2f} |")
    return "\n".join(lines + [""])
