"""Research-only rank diagnostics: no ticket generation or promotion decisions."""
from __future__ import annotations

from math import comb
from statistics import mean

CUTS = (7, 14, 21, 28, 34, 35)
LABELS = set(range(1, 38))


def rank_metrics(ranking, actual):
    ranking = tuple(ranking)
    actual = set(actual)
    if len(ranking) != 37 or set(ranking) != LABELS:
        raise ValueError("ranking must be a permutation of 1..37")
    if len(actual) != 7 or not actual <= LABELS:
        raise ValueError("actual must contain seven distinct valid labels")
    positions = [i for i, value in enumerate(ranking, 1) if value in actual]
    return {
        **{f"top{k}_hits": sum(p <= k for p in positions) for k in CUTS},
        "rank_auc": (7 * 37 - sum(positions) - 21) / (7 * 30),
        "top34_all_main": int(max(positions) <= 34),
        "top35_all_main": int(max(positions) <= 35),
    }


def frequency_ranking(prefix):
    """A simple prior-only challenger, with a deterministic label tie-break."""
    if len(prefix) == 0 or prefix.ndim != 2 or prefix.shape[1] != 37:
        raise ValueError("expected nonempty prior draw matrix with 37 columns")
    counts = prefix.sum(axis=0)
    return sorted(LABELS, key=lambda n: (-int(counts[n - 1]), n))


def summarize_rank_rows(rows):
    trained = [r for r in rows if r["round"] >= 101]
    if not trained:
        raise ValueError("no trained ranking observations")
    fair = {
        **{f"top{k}_hits": 7 * k / 37 for k in CUTS},
        "rank_auc": 0.5,
        "top34_all_main": comb(34, 7) / comb(37, 7),
        "top35_all_main": comb(35, 7) / comb(37, 7),
    }
    groups = {"trained_101_plus": trained,
              **{f"recent_{k}": trained[-k:] for k in (120, 60, 30)}}
    periods = {}
    for name, subset in groups.items():
        metrics = {}
        for key, null in fair.items():
            champion = mean(r["champion"][key] for r in subset)
            frequency = mean(r["frequency"][key] for r in subset)
            metrics[key] = {
                "champion": champion, "prior_frequency": frequency,
                "fair_draw_expectation": null,
                "champion_minus_frequency": champion - frequency,
                "champion_minus_fair": champion - null,
            }
        periods[name] = {
            "rounds": len(subset), "first_round": subset[0]["round"],
            "last_round": subset[-1]["round"], "metrics": metrics,
        }
    return {
        "version": "rank-selection-diagnostics-v1",
        "scope": "retrospective_strict_prefix_research_only",
        "periods": periods,
        "coverage_is_not_ticket_win_probability": True,
        "production_changed": False,
        "authorizes_promotion": False,
    }


def rank_markdown(report):
    lines = ["# 数字順位・選択の独立診断", "",
             "順位付けのみを比較。35数字の全本数字包含率は1口の当選確率ではない。",
             "過去頻度は各対象回より前の抽せんだけで計算。第101回以降のみ評価。",
             "過去の探索的比較であり、将来の優位性や昇格を認定しない。", ""]
    for name, period in report["periods"].items():
        lines += [f"## {name} ({period['rounds']} draws)", "",
                  "| 指標 | Champion | 過去頻度 | 公正抽せん期待値 | 差（対頻度） |",
                  "|---|---:|---:|---:|---:|"]
        for key, row in period["metrics"].items():
            lines.append(f"| {key} | {row['champion']:.5f} | {row['prior_frequency']:.5f} | "
                         f"{row['fair_draw_expectation']:.5f} | {row['champion_minus_frequency']:+.5f} |")
        lines.append("")
    return "\n".join(lines)
