#!/usr/bin/env python3
"""Budget and risk diagnostics, not a purchase executor or positive-EV estimator."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Mapping, Sequence
import math
import random

from roi_first_governance import ROUND_COST_YEN

VERSION = "roi-first-budget-risk-v1"


@dataclass(frozen=True)
class BudgetLimits:
    max_tickets_per_draw: int = 5
    ticket_price_yen: int = 300
    warning_four_draw_spend_yen: int = 6000
    warning_thirteen_draw_spend_yen: int = 19500


def _validate(config: BudgetLimits) -> None:
    if (type(config.max_tickets_per_draw) is not int
            or type(config.ticket_price_yen) is not int
            or type(config.warning_four_draw_spend_yen) is not int
            or type(config.warning_thirteen_draw_spend_yen) is not int
            or not 1 <= config.max_tickets_per_draw <= 5
            or config.ticket_price_yen != 300
            or config.warning_four_draw_spend_yen < 0
            or config.warning_thirteen_draw_spend_yen < 0):
        raise ValueError("invalid risk budget")


def _rollup(cash: list[int], length: int) -> dict:
    if not cash:
        raise ValueError("risk metrics need confirmed historical rounds")
    k=min(length,len(cash))
    values=[sum(cash[i-k:i]) for i in range(k,len(cash)+1)]
    return {
        "window_rounds":k,
        "worst_net_yen":min(values),
        "best_net_yen":max(values),
        "last_net_yen":values[-1],
    }


def _cashflow_diagnostics(payouts: Sequence[int]) -> dict:
    """Historical draw-level risk; no assumptions about personal bankroll."""
    total = sum(payouts)
    ordered = sorted(payouts, reverse=True)
    balance = peak = drawdown = streak = max_streak = 0
    for payout in payouts:
        net = payout - ROUND_COST_YEN
        balance += net
        peak = max(peak, balance)
        drawdown = max(drawdown, peak - balance)
        streak = streak + 1 if net < 0 else 0
        max_streak = max(max_streak, streak)
    cost = len(payouts) * ROUND_COST_YEN
    return {
        "largest_draw_payout_yen": ordered[0],
        "largest_draw_share_of_payout": ordered[0] / total if total else None,
        "top_four_draw_share_of_payout": sum(ordered[:4]) / total if total else None,
        "roi_without_largest_draw_payout": (total - ordered[0]) / cost,
        "roi_without_top_four_draw_payouts": (total - sum(ordered[:4])) / cost,
        "excluded_payouts_keep_full_historical_cost": True,
        "max_peak_to_trough_net_drawdown_yen": drawdown,
        "max_consecutive_negative_net_draws": max_streak,
        "negative_net_draws": sum(p < ROUND_COST_YEN for p in payouts),
        "zero_payout_draws": sum(p == 0 for p in payouts),
    }


def _paired_block_resampling(combo: Sequence[int], baseline: Sequence[int]) -> dict:
    """Exploratory circular block resampling, not prospective confidence."""
    n = len(combo)
    if n != len(baseline):
        raise ValueError("paired cashflow length mismatch")
    block, reps, seed = 4, 2048, 20261215
    if n < 2 * block:
        return {"status": "insufficient_history", "draws": n}
    rng = random.Random(seed)
    costs = n * ROUND_COST_YEN
    samples = {"combination_roi": [], "baseline_roi": [], "roi_delta": []}
    # Both arms share exactly the same sampled draw indices.
    for _ in range(reps):
        a = b = count = 0
        while count < n:
            start = rng.randrange(n)
            length = min(block, n - count)
            for offset in range(length):
                index = (start + offset) % n
                a += combo[index]
                b += baseline[index]
            count += length
        samples["combination_roi"].append(a / costs)
        samples["baseline_roi"].append(b / costs)
        samples["roi_delta"].append((a - b) / costs)
    def bounds(values: list[float]) -> list[float]:
        values.sort()
        return [values[int(.025 * (reps - 1))],
                values[math.ceil(.975 * (reps - 1))]]
    return {
        "status": "exploratory_historical_only",
        "method": "paired_circular_block_percentile",
        "draws": n, "block_draws": block, "replicates": reps, "seed": seed,
        "central_95_percent_resampling_interval": {
            key: bounds(values) for key, values in samples.items()
        },
        "prospective_evidence": False,
        "authorizes_promotion": False,
    }


def evaluate_budget_risk(
    rounds: Sequence[Mapping],
    roi_report: Mapping,
    selection_report: Mapping,
    config: BudgetLimits = BudgetLimits(),
) -> dict:
    """Read-only. No real spending amounts or user bankroll are assumed."""
    _validate(config)
    if not rounds or not isinstance(roi_report,dict) or not isinstance(selection_report,dict):
        raise ValueError("missing audited cashflow evidence")
    n=len(rounds)
    if (roi_report["periods"]["all_2_plus"]["draws"] != n
            or selection_report["rounds"] != n):
        raise ValueError("mismatched cashflow horizons")
    cash=[]
    combo_payouts=[]
    baseline_payouts=[]
    last_round=1
    for i,row in enumerate(rounds):
        round_no=int(row["round"])
        if round_no != last_round+1:
            raise ValueError("noncontiguous audit rounds")
        last_round=round_no
        if row.get("public_payout_complete") not in (True,"True","true") or row.get("baseline_payout_complete") not in (True,"True","true"):
            raise ValueError("missing prize amounts must fail closed")
        earned=int(row["public_payout_yen"])
        baseline=int(row["baseline_payout_yen"])
        if earned < 0 or baseline < 0:
            raise ValueError("invalid negative historical payout")
        combo_payouts.append(earned)
        baseline_payouts.append(baseline)
        cash.append(earned-ROUND_COST_YEN)
    total_cost=n*ROUND_COST_YEN
    combo_total=sum(cash)+total_cost
    if combo_total != roi_report["periods"]["all_2_plus"]["combo_payout_yen"]:
        raise ValueError("cashflow does not reconcile with ROI-first summary")
    if sum(baseline_payouts) != roi_report["periods"]["all_2_plus"]["baseline_payout_yen"]:
        raise ValueError("baseline cashflow does not reconcile with ROI-first summary")
    if selection_report["cost_yen_per_arm"] != total_cost:
        raise ValueError("selection cost does not reconcile")
    per_round=config.ticket_price_yen*config.max_tickets_per_draw
    limits_breached={
        "per_draw_limit": per_round>ROUND_COST_YEN,
        "four_draw_warning_limit": 4*per_round>config.warning_four_draw_spend_yen,
        "thirteen_draw_warning_limit":13*per_round>config.warning_thirteen_draw_spend_yen,
    }
    return {
        "version":VERSION,
        "purpose":"research_risk_disclosure_not_a_purchase_instruction",
        "budget_config":asdict(config),
        "current_ticket_cost_yen":ROUND_COST_YEN,
        "hypothetical_max_per_draw_yen":per_round,
        "hypothetical_four_draw_spend_yen":4*per_round,
        "hypothetical_thirteen_draw_spend_yen":13*per_round,
        "historical_rounds":n,
        "historical_combination_total_spend_yen":total_cost,
        "historical_combination_total_payout_yen":combo_total,
        "historical_combination_net_yen":combo_total-total_cost,
        "historical_combination_roi":combo_total/total_cost,
        "worst_four_draw_cash_window":_rollup(cash,4),
        "worst_thirteen_draw_cash_window":_rollup(cash,13),
        "worst_twenty_six_draw_cash_window":_rollup(cash,26),
        "historical_cashflow_diagnostics": {
            "combination": _cashflow_diagnostics(combo_payouts),
            "baseline": _cashflow_diagnostics(baseline_payouts),
            "paired_block_resampling": _paired_block_resampling(combo_payouts, baseline_payouts),
        },
        "limits_breached":limits_breached,
        "expected_future_roi":"not_verified",
        "verified_positive_expected_value":False,
        "automated_purchase_enabled":False,
        "purchase_recommended":False,
        "production_tickets_modified":False,
        "registered_future_oos_modified":False,
        "commentary":(
            "Past cash returns are highly variable and do not imply profitable "
            "future purchases. Estimates of personal affordability or expected "
            "future payout are unavailable without independent evidence."
        ),
    }


def risk_markdown(report: Mapping) -> str:
    diagnostics = report["historical_cashflow_diagnostics"]["combination"]
    return "\n".join([
        "# LOTO7 投資・回収率リスク監査（自動購入なし）",
        "",
        f"- 1回5口の参考支出：**{report['current_ticket_cost_yen']:,}円**",
        f"- 4回継続購入時の参考支出：**{report['hypothetical_four_draw_spend_yen']:,}円**",
        f"- 13回継続購入時の参考支出：**{report['hypothetical_thirteen_draw_spend_yen']:,}円**",
        f"- 過去全期間の仮想純損益：**{report['historical_combination_net_yen']:,}円**",
        f"- 最悪の連続4回の仮想損益：**{report['worst_four_draw_cash_window']['worst_net_yen']:,}円**",
        f"- 最悪の連続13回の仮想損益：**{report['worst_thirteen_draw_cash_window']['worst_net_yen']:,}円**",
        f"- 最大ドローダウン（仮想累積損益）：**{diagnostics['max_peak_to_trough_net_drawdown_yen']:,}円**",
        f"- 最大連続赤字回数：**{diagnostics['max_consecutive_negative_net_draws']}回**",
        f"- 最大払戻1回の払戻額のみを除外した回収率：**{100*diagnostics['roi_without_largest_draw_payout']:.2f}%**（全費用を保持）",
        f"- 最大払戻4回の払戻額のみを除外した回収率：**{100*diagnostics['roi_without_top_four_draw_payouts']:.2f}%**（全費用を保持）",
        "- ブロック再標本化は過去の探索的診断のみ。将来回収率の信頼区間ではありません。",
        "- 過去データから将来の黒字を確認できません。**自動購入は無効**です。",
        "- 発行予測や凍結台帳は変更しません。",
        "",
    ])
