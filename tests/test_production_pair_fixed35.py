"""Operator pair switch, independent v4 validation and immutable weekly output."""
from copy import deepcopy
from datetime import datetime
import json
from pathlib import Path

import pytest

import audit_ledger as ledger
import production_pair_evidence as evidence
import production_pair_fixed35 as fixed
import production_pair_ridge as ridge
import production_publication_status as status
import production_ticket_geometry35 as geometry
from production_roi_cash35_v2 import training_arrays_from_canonical_rows
from research.exclusion_pair_replay import portfolios
import weekly_production_prediction as weekly
from test_subset32_recovery import fixture


def test_next_draw_uses_no_dummy_or_target_row():
    rows = ledger.read_csv(Path("loto7.csv"))[:660]
    main, bonus, _ = training_arrays_from_canonical_rows(rows)
    for i, neutral, pair, weights in ridge.pair_plans(main, bonus):
        if i in (124, 347, 655, 659):
            assert ridge.next_pair(main[:i], bonus[:i]) == (i, neutral, pair, weights)
    with pytest.raises(ValueError, match="incomplete"):
        ridge.next_pair(main, bonus[:-1])
    with pytest.raises(ValueError, match="invalid draw"):
        ridge.next_pair(main, main)


def test_weekly_issues_exact_fixed_seats_and_rechecks_every_ticket(tmp_path, monkeypatch):
    rows, main, args = fixture(tmp_path, monkeypatch)
    _, bonus, _ = training_arrays_from_canonical_rows(rows)
    _, neutral, pair, weights = ridge.next_bonus_pair(main, bonus)
    expected = portfolios(rows, main, neutral, pair)[0]["ridge"][1]
    result = weekly.publish(**args)
    out = args["out_dir"]
    state = json.loads((out/"agent_state.json").read_text())
    info = result["production_pair_fixed"]
    assert result["model_version"].endswith("+pair-ridge-bonus-v2+"+geometry.ROI_COOCCURRENCE_VERSION)
    assert info == state["production_pair_fixed"]
    assert info["trained_through"] == 708 and info["target"] == 709
    assert info["weights"] == weights and info["excluded"] == list(pair)
    assert info["pair_count"] == 666 and info["target_outcome_used"] is False
    assert state["production_final_excluded_numbers"] == list(pair)
    assert state["production_final_selected_numbers"] == sorted(set().union(*expected))
    assert state["production_purchase_automation"] is False
    assert state["production_roi_prediction_skill_confirmed"] is False
    frozen = weekly._frozen_target_rows(out, 709)
    assert [tuple(ledger.nums(r["predicted_numbers"])) for r in frozen] == expected
    assert [r["numbers"] for r in ledger.read_csv(out/"candidate_tickets.csv")] == [
        r["predicted_numbers"] for r in frozen]
    for r in frozen:
        key = f"709|{r['ticket']}|{r['predicted_numbers']}|{r['prediction_created_at_jst']}"
        assert r["prediction_id"] == ledger.sha_text(key)[:20]
    evidence.verify_frozen(frozen, result, 709)
    for field, value in (("version", "other"), ("excluded", []), ("trained_through", 709),
                         ("target_outcome_used", True), ("final_layout_sha256", ""),
                         ("base_layout_sha256", ""), ("weights", [0]), ("replacements", [[0, 0]])):
        bad = deepcopy(result)
        bad["production_pair_fixed"][field] = value
        with pytest.raises(ValueError, match="pair-fixed"):
            evidence.verify_frozen(frozen, bad, 709)
    swapped = deepcopy(frozen)
    a, b = swapped[0], swapped[1]
    a["predicted_numbers"], b["predicted_numbers"] = b["predicted_numbers"], a["predicted_numbers"]
    ledger.write_csv(out/"predictions.csv", swapped, ledger.PRED_FIELDS)
    with pytest.raises(ValueError, match="pair-fixed"):
        geometry.verify_canonical_publication(out)
    with pytest.raises(ValueError, match="pair-fixed"):
        weekly.publish(**args)


@pytest.mark.parametrize("method", ["next_bonus_pair", "next_pair"])
def test_failed_recomputation_cannot_reach_ledger(tmp_path, monkeypatch, method):
    _, _, args = fixture(tmp_path, monkeypatch)
    old = getattr(ridge, method)
    calls = []
    def disagree(*params):
        i, n, pair, w = old(*params)
        if calls:
            w[0] += 1
        calls.append(pair)
        return i, n, pair, w
    monkeypatch.setattr(ridge, method, disagree)
    with pytest.raises(RuntimeError, match="recomputation"):
        weekly.publish(**args)
    assert len(calls) == 2
    assert not (args["out_dir"]/"predictions.csv").exists()


def test_prior_validation_or_deadline_failure_never_commits(tmp_path, monkeypatch):
    _, _, args = fixture(tmp_path, monkeypatch)
    original = ledger.append_current_predictions
    def reject(*args, **kwargs):
        raise RuntimeError("base layout rejected")
    monkeypatch.setattr(ledger, "append_current_predictions", reject)
    with pytest.raises(RuntimeError, match="base layout rejected"):
        weekly.publish(**args)
    assert not (args["out_dir"]/"predictions.csv").exists()
    monkeypatch.setattr(ledger, "append_current_predictions", original)
    def late(stage, *params):
        old(stage, *params)
        monkeypatch.setattr(geometry, "production_window_guard", reject)
    old = fixed.verify_frozen
    monkeypatch.setattr(fixed, "verify_frozen", late)
    with pytest.raises(RuntimeError, match="base layout rejected"):
        weekly.publish(**args)
    assert not (args["out_dir"]/"predictions.csv").exists()


def test_old_issued_records_do_not_require_new_metadata():
    evidence.verify_frozen([], {"model_version": "baseline+old"}, 708)
    with pytest.raises(RuntimeError, match="unexpected base"):
        fixed.final_layout([{}]*707, {"production_rank_model_version": "baseline"}, [])


def test_unedited_watchdog_can_verify_without_retraining(tmp_path, monkeypatch):
    _, _, args = fixture(tmp_path, monkeypatch)
    out = tmp_path/"loto7_agent_output"
    args["out_dir"].rename(out)
    args.update(out_dir=out)
    when = "2026-12-25T13:01:00+09:00"
    monkeypatch.setattr(weekly.v4, "now_jst", lambda: when)
    args["csv_path"].rename(tmp_path/"loto7.csv")
    args["csv_path"] = tmp_path/"loto7.csv"
    rows = ledger.read_csv(args["csv_path"])
    rows[-1]["抽せん日"] = "2026-12-18"
    ledger.write_csv(args["csv_path"], rows, list(rows[0]))
    weekly.publish(**args)
    (out/"source_validation.json").write_text(json.dumps({
        "status":"ok", "verification":status.TRUST, "latest":{"round":708,"date":"2026-12-18"},
        "verification_provenance":{"draw_csv_sha256":ledger.sha_file(args["csv_path"])},
        "sources":{"official_schedule":{"round":709,"date":"2026-12-25"}}}))
    (out/"prediction_corrections.csv").touch()
    monkeypatch.setattr(ridge, "next_pair", lambda *args: pytest.fail("refit"))
    monkeypatch.setattr(ridge, "next_bonus_pair", lambda *args: pytest.fail("refit"))
    assert status.inspect(tmp_path, datetime.fromisoformat(when))["status"] == "VERIFIED_PUBLISHED"
    report = out/"weekly_production_prediction_state.json"
    data = json.loads(report.read_text())
    del data["production_pair_fixed"]
    report.write_text(json.dumps(data))
    assert status.inspect(tmp_path, datetime.fromisoformat(when))["status"] == "BLOCKED_INCONSISTENT"
