"""Exact round-2-to-latest prequential replay of the production combination AI."""
from __future__ import annotations

import csv
import json
from dataclasses import asdict
from datetime import date, timedelta
from pathlib import Path

import pytest
from research.ranked_geometry_cash_audit import matched_ranked_geometry, geometry_cash_summary
import numpy as np
from math import comb
from research.ranking_selection_diagnostics import (rank_metrics, frequency_ranking, summarize_rank_rows,
    equal_rank_blend, choose_shadow_rank_arm, SHADOW_ARMS, rank_robustness_audit)

import loto7_v2_runner as v2
from research import production_combination_round2_replay as replay


def write_history(path: Path, count: int = 105, tamper_last: bool = False) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow([
            "回別", "抽せん日", "本数字", "ボーナス数字",
            "4等当選金額", "5等当選金額", "6等当選金額"
        ])
        for i in range(count):
            numbers = sorted((i*13 + j*5)%37+1 for j in range(7))
            if tamper_last and i == count-1:
                numbers = list(range(1,8))
            bonus = [n for n in range(1,38) if n not in numbers][:2]
            writer.writerow([
                f"第{i+1}回", (date(2013,4,5)+timedelta(days=i*7)).isoformat(),
                " ".join(str(n) for n in numbers),
                " ".join(str(n) for n in bonus),
                "10000円", "1700円", "900円",
            ])


def champion(path: Path) -> None:
    cfg=v2.DEFAULT_CHAMPION
    path.write_text(json.dumps({
        "model_version":cfg.version(),"config":asdict(cfg)
    }),encoding="utf-8")


def records(path:Path) -> list[dict]:
    with path.open(encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


def test_full_round2_replay_separates_cold_start_and_trained_ai(tmp_path):
    data,model=tmp_path/"history.csv",tmp_path/"champion.json"
    write_history(data,104)
    champion(model)
    out=tmp_path/"out"
    result=replay.run(csv_path=data,champion_file=model,out_dir=out,
                      matched_reps=2,verify_parity=True)
    assert result["target_round_first"] == 2
    assert result["target_round_last"] == 104
    assert result["source_rows"] == 104
    assert result["results"]["all_rounds_2_plus"]["round_count"] == 103
    assert result["results"]["uniform_cold_start_2_20"]["round_count"] == 19
    assert result["results"]["untrained_expert_21_100"]["round_count"] == 80
    assert result["results"]["approved_champion_101_plus"]["round_count"] == 4
    assert result["total_ticket_rows"]==103*10
    assert result["evaluated_combination_tickets"]==103*5
    assert result["evaluated_baseline_tickets"]==103*5
    assert result["cold_start_fallback_rounds"]==99
    assert result["champion_parity_target_rounds"]==[102,103,104]
    assert result["next_target_retrained_preview"]["target_round"]==105
    assert result["issued_predictions_changed"] is False
    assert result["future_oos_evidence_changed"] is False
    assert result["promotion_authorized_by_replay"] is False
    rank = result["rank_selection_diagnostics"]
    assert rank["periods"]["trained_101_plus"]["rounds"] == 4
    assert rank["authorizes_promotion"] is False
    assert json.loads((out/"rank_selection_diagnostics.json").read_text()) == rank
    assert (out/"RANK_SELECTION_REPORT.md").exists()
    shadow = result["rank_tail_shadow"]
    assert shadow["periods"]["trained_101_plus"]["selected_counts"]["champion"] == 4
    assert shadow["authorizes_promotion"] is False
    assert json.loads((out/"rank_tail_shadow.json").read_text()) == shadow
    assert (out/"RANK_TAIL_SHADOW_REPORT.md").exists()
    assert result["rank_robustness"]["status"] == "insufficient_history"
    geometry = result["ranked_geometry_cash"]
    assert geometry["periods"]["trained_101_plus"]["draws"] == 4
    assert geometry["authorizes_promotion"] is False
    assert json.loads((out/"ranked_geometry_cash.json").read_text()) == geometry
    assert (out/"RANKED_GEOMETRY_CASH_REPORT.md").exists()
    assert json.loads((out/"rank_robustness.json").read_text()) == result["rank_robustness"]

    rounds=records(out/"rounds_2_to_latest.csv")
    tickets=records(out/"tickets_2_to_latest.csv")
    assert [int(r["round"]) for r in rounds]==list(range(2,105))
    assert len(tickets)==103*10
    assert all(int(r["combo_swaps"])==0 for r in rounds[:99])
    assert all(r["combination_phase"]=="not_trainable_fallback_rank_order" for r in rounds[:99])
    assert all(r["combination_phase"]=="trained_pairwise_combination" for r in rounds[99:])
    assert all(r["combo_tickets"]==r["baseline_tickets"] for r in rounds[:99])
    for row in rounds:
        chosen={int(n) for n in row["rank_1_to_35"].split()}
        excluded={int(n) for n in row["excluded_rank_36_37"].split()}
        assert len(chosen)==35 and len(excluded)==2 and not chosen&excluded
        for arm,key in (("combination","combo_tickets"),("rank_order","baseline_tickets")):
            parts=row[key].split("|")
            assert len(parts)==5
            numbers=[int(v) for p in parts for v in p.split()]
            assert len(numbers)==len(set(numbers))==35
            assert set(numbers)==chosen
        assert len(row["source_prefix_sha256"])==64
        assert len(row["rank_sha256"])==64


def test_cannot_see_future_draw_when_replaying_historical_tickets(tmp_path):
    data1,data2=tmp_path/"104.csv",tmp_path/"105.csv"
    model=tmp_path/"champion.json"
    write_history(data1,104)
    write_history(data2,105,tamper_last=True)
    champion(model)
    out1,out2=tmp_path/"out1",tmp_path/"out2"
    replay.run(csv_path=data1,champion_file=model,out_dir=out1,
               matched_reps=2,verify_parity=False)
    replay.run(csv_path=data2,champion_file=model,out_dir=out2,
               matched_reps=2,verify_parity=False)
    assert records(out1/"rounds_2_to_latest.csv")==records(out2/"rounds_2_to_latest.csv")[:-1]
    assert records(out1/"tickets_2_to_latest.csv")==records(out2/"tickets_2_to_latest.csv")[:-10]
    assert json.loads((out1/"ranked_geometry_cash_rounds.json").read_text()) == json.loads((out2/"ranked_geometry_cash_rounds.json").read_text())[:-1]
    assert json.loads((out1/"rank_selection_rounds.json").read_text()) == json.loads((out2/"rank_selection_rounds.json").read_text())[:-1]


def test_wrong_min_training_and_missing_champion_fail_before_output(tmp_path):
    data=tmp_path/"draws.csv"
    model=tmp_path/"champ.json"
    write_history(data,104)
    champion(model)
    with pytest.raises(ValueError,match="min_train=100"):
        replay.run(csv_path=data,champion_file=model,out_dir=tmp_path/"not_created",min_train=80)
    with pytest.raises(RuntimeError,match="approved Champion"):
        replay.run(csv_path=data,champion_file=tmp_path/"not_exists",out_dir=tmp_path/"not_created")
    assert not (tmp_path/"not_created").exists()


def test_gapped_rounds_never_generate_research_predictions(tmp_path):
    data=tmp_path/"draws.csv"
    model=tmp_path/"champion.json"
    write_history(data,104)
    champion(model)
    lines=data.read_text(encoding="utf-8").splitlines()
    data.write_text("\n".join([lines[0],*lines[2:]])+"\n",encoding="utf-8")
    with pytest.raises(RuntimeError,match="contiguous"):
        replay.run(csv_path=data,champion_file=model,out_dir=tmp_path/"out")


def test_rank_selection_metrics_exact_bounds_and_fair_coverage():
    ranking = list(range(1, 38))
    best = rank_metrics(ranking, set(range(1, 8)))
    worst = rank_metrics(ranking, set(range(31, 38)))
    assert best["rank_auc"] == 1
    assert worst["rank_auc"] == 0
    assert best["top35_all_main"] == 1
    assert worst["top35_hits"] == 5
    assert worst["top34_hits"] == 4
    assert worst["top35_all_main"] == 0
    report = summarize_rank_rows([{"round": 101, "champion": best, "frequency": worst}])
    metrics = report["periods"]["trained_101_plus"]["metrics"]
    assert metrics["top35_all_main"]["fair_draw_expectation"] == comb(35, 7) / comb(37, 7)
    assert metrics["top34_all_main"]["fair_draw_expectation"] == comb(34, 7) / comb(37, 7)
    assert metrics["top7_hits"]["champion_minus_frequency"] == 7
    with pytest.raises(ValueError, match="permutation"):
        rank_metrics([1]*37, set(range(1, 8)))


def test_prior_frequency_is_deterministic_and_only_uses_supplied_prefix():
    matrix = np.zeros((2, 37), dtype=int)
    matrix[0, 29] = 1
    matrix[1, 36] = 1
    assert frequency_ranking(matrix[:1])[:2] == [30, 1]
    assert frequency_ranking(matrix)[:3] == [30, 37, 1]


def test_rank_blend_is_permutation_deterministic_and_has_stable_ties():
    a = list(range(1, 38))
    b = a[::-1]
    assert equal_rank_blend(a, a) == a
    assert equal_rank_blend(a, b) == a
    with pytest.raises(ValueError, match="permutations"):
        equal_rank_blend(a, [1]*37)


def test_shadow_rank_choice_uses_only_prior_settled_results():
    a = rank_metrics(list(range(1, 38)), set(range(1, 8)))
    b = rank_metrics(list(range(37, 0, -1)), set(range(1, 8)))
    rows = [{"round": r, "champion": b, "frequency": a, "rank_blend_equal": b}
            for r in range(101, 153)]
    assert choose_shadow_rank_arm(rows[:51], 152) == "champion"
    assert choose_shadow_rank_arm(rows, 153) == "frequency"
    with pytest.raises(ValueError, match="strictly prior"):
        choose_shadow_rank_arm(rows, 152)
    tied = [{"round": r, **{arm: a for arm in SHADOW_ARMS}} for r in range(101, 153)]
    assert choose_shadow_rank_arm(tied, 153) == "champion"


def test_rank_robustness_paired_identical_arms_and_warmup_exclusion():
    metric = rank_metrics(list(range(1, 38)), set(range(1, 8)))
    rows = [{"round": r, **{arm: metric.copy() for arm in (*SHADOW_ARMS, "shadow_selected")}}
            for r in range(101, 293)]
    report = rank_robustness_audit(rows)
    assert report == rank_robustness_audit(rows)
    assert report["first_round"] == 153
    assert report["draws"] == 140
    assert report["authorizes_promotion"] is False
    for arm in report["comparisons_vs_champion"].values():
        for result in arm.values():
            assert result["mean_delta"] == 0
            assert result["central_95_percent_resampling_intervals"] == {"4": [0, 0], "8": [0, 0]}
            assert result["complete_blocks"] == 1
            assert result["positive_complete_blocks"] == 0
    assert rank_robustness_audit(rows[:52])["status"] == "insufficient_history"
    with pytest.raises(ValueError, match="consecutive"):
        rank_robustness_audit(rows[:70] + rows[71:])


def test_rank_robustness_constant_improvement_has_exact_paired_interval():
    metric = rank_metrics(list(range(1, 38)), set(range(31, 38)))
    better = rank_metrics(list(range(1, 38)), set(range(1, 8)))
    rows = [{"round": r, "champion": metric.copy(), "frequency": better.copy(),
             "rank_blend_equal": metric.copy(), "shadow_selected": metric.copy()}
            for r in range(101, 173)]
    result = rank_robustness_audit(rows)["comparisons_vs_champion"]["frequency"]["top35_hits"]
    assert result["mean_delta"] == 2
    assert result["central_95_percent_resampling_intervals"] == {"4": [2, 2], "8": [2, 2]}


def test_matched_ranked_geometry_changes_only_rank35_slot():
    ranking = list(range(37, 0, -1))
    disjoint, shared = matched_ranked_geometry(ranking)
    assert disjoint[:4] == shared[:4]
    assert set(disjoint[4]) - set(shared[4]) == {ranking[34]}
    assert set(shared[4]) - set(disjoint[4]) == {ranking[0]}
    assert len(set().union(*map(set, disjoint))) == 35
    assert len(set().union(*map(set, shared))) == 34
    assert sum(ranking[0] in t for t in shared) == 2
    with pytest.raises(ValueError, match="permutation"):
        matched_ranked_geometry([1]*37)


def test_matched_geometry_cash_keeps_cost_and_unknown_prizes():
    row = {"round": 101, "disjoint_payout": 1500, "shared_payout": 3000,
           "disjoint_max_hits": 3, "shared_max_hits": 4, "top1_hit": 1, "rank35_hit": 0}
    period = geometry_cash_summary([row])["periods"]["trained_101_plus"]
    assert period["reference_cost_yen_per_arm"] == 1500
    assert period["shared_roi"] == 2
    assert period["disjoint_roi"] == 1
    assert period["delta_excluding_top_four_positive_contributions_yen"] == 0
    incomplete = geometry_cash_summary([{**row, "shared_payout": None}])["periods"]["trained_101_plus"]
    assert incomplete["payouts_complete"] is False
    assert "shared_roi" not in incomplete
