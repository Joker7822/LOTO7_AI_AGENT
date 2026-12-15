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


SHADOW_ARMS = ("champion", "frequency", "rank_blend_equal")
SHADOW_MIN_HISTORY = 52
SHADOW_WINDOW = 120


def equal_rank_blend(champion, frequency):
    """Fixed equal-weight Borda rank blend; never observes the target outcome."""
    a, b = list(champion), list(frequency)
    if len(a) != 37 or len(b) != 37 or set(a) != LABELS or set(b) != LABELS:
        raise ValueError("rank blend requires two complete permutations")
    positions_a = {n: i for i, n in enumerate(a)}
    positions_b = {n: i for i, n in enumerate(b)}
    return sorted(LABELS, key=lambda n: (positions_a[n] + positions_b[n], positions_a[n]))


def choose_shadow_rank_arm(prior_rows, target_round):
    """Choose using settled prior observations only, never the current target."""
    if any(r["round"] >= target_round for r in prior_rows):
        raise ValueError("shadow ranking selection requires strictly prior rounds")
    if len(prior_rows) < SHADOW_MIN_HISTORY:
        return "champion"
    window = prior_rows[-SHADOW_WINDOW:]
    # Primary: fewer winning main numbers excluded. Secondary: all-seven
    # containment, then global rank AUC. Stable ties prefer the Champion.
    return max(SHADOW_ARMS, key=lambda arm: (
        sum(r[arm]["top35_hits"] for r in window),
        sum(r[arm]["top35_all_main"] for r in window),
        sum(r[arm]["rank_auc"] for r in window),
        -SHADOW_ARMS.index(arm),
    ))


def summarize_shadow_rank_rows(rows):
    trained = [r for r in rows if r["round"] >= 101]
    if not trained:
        raise ValueError("no shadow ranking observations")
    groups = {"trained_101_plus": trained,
              "after_selector_warmup": trained[SHADOW_MIN_HISTORY:],
              **{f"recent_{k}": trained[-k:] for k in (120, 60, 30)}}
    periods = {}
    for name, subset in groups.items():
        if not subset:
            continue
        arms = {}
        for arm in (*SHADOW_ARMS, "shadow_selected"):
            arms[arm] = {
                key: mean(r[arm][key] for r in subset)
                for key in ("top7_hits", "top34_hits", "top35_hits",
                            "top34_all_main", "top35_all_main", "rank_auc")
            }
        periods[name] = {
            "rounds": len(subset), "first_round": subset[0]["round"],
            "last_round": subset[-1]["round"], "arms": arms,
            "selected_counts": {arm: sum(r["shadow_choice"] == arm for r in subset)
                                for arm in SHADOW_ARMS},
            "selected_minus_champion": {
                key: arms["shadow_selected"][key] - arms["champion"][key]
                for key in arms["champion"]
            },
        }
    return {
        "version": "rank-tail-shadow-selector-v1",
        "scope": "retrospective_strict_prefix_research_only",
        "minimum_prior_trained_rounds": SHADOW_MIN_HISTORY,
        "rolling_window_rounds": SHADOW_WINDOW,
        "primary_metric": "top35_hits",
        "periods": periods,
        "production_changed": False,
        "authorizes_promotion": False,
        "future_oos_confirmed": False,
    }


def shadow_rank_markdown(report):
    lines = ["# 除外数字選択：固定混合・逐次選択の研究診断", "",
             "固定順位混合と、過去52回以上・最大120回だけで選択する研究方式。",
             "本番変更なし。過去の探索的比較であり、将来の改善は未確認。", ""]
    for name, period in report["periods"].items():
        lines += [f"## {name} ({period['rounds']} draws)", "",
                  "| 方式 | Top7 | Top35 | Top35全包含 | AUC |",
                  "|---|---:|---:|---:|---:|"]
        for arm, row in period["arms"].items():
            lines.append(f"| {arm} | {row['top7_hits']:.5f} | {row['top35_hits']:.5f} | "
                         f"{row['top35_all_main']:.5f} | {row['rank_auc']:.5f} |")
        lines.append("")
    return "\n".join(lines)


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
