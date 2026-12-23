"""Bonus-aware 709+ Production and a separate, fixed 26-draw paired comparison."""
from copy import deepcopy
import json
from pathlib import Path

import numpy as np
import pytest

import audit_ledger as ledger
import bonus_pair_comparison as watch
import production_pair_evidence as proof
import production_pair_ridge as ridge
import weekly_production_prediction as weekly
from pair_layout_probability import fair_win_rate, random_layout_rate
from production_roi_cash35_v2 import training_arrays_from_canonical_rows
from test_subset32_recovery import fixture


def test_retained_grade_six_labels_and_batch_ridge_without_lookahead():
    probs = {(7, 2): .23248499521155414, (7, 1): .1669041061666855,
             (7, 0): .09130391462885083, (6, 2): .13450402407904208,
             (6, 1): .09130391462885083, (5, 2): .06694529869789963}
    for counts, prob in probs.items():
        assert random_layout_rate(*counts) == pytest.approx(prob, abs=1e-15)
    assert fair_win_rate() == pytest.approx(.1897359712415657, abs=1e-15)
    with pytest.raises(ValueError):
        random_layout_rate(5, 1)
    main, bonus, _ = training_arrays_from_canonical_rows(ledger.read_csv(Path("loto7.csv"))[:130])
    end = 125
    X, y = [], []
    for i in range(104, end):
        X.append(ridge.features(main[:i], bonus[:i]))
        for a in range(37):
            for b in range(a+1, 37):
                y.append(probs[7-main[i,a]-main[i,b], 2-bonus[i,a]-bonus[i,b]])
    X = np.vstack(X)
    expected = np.linalg.solve(X.T @ X + 6660*np.eye(6), X.T @ (np.array(y)-fair_win_rate()))
    prefix = ridge.next_bonus_pair(main[:end], bonus[:end])
    np.testing.assert_allclose(prefix[-1], expected, rtol=1e-10, atol=1e-14)
    for i in (0, 1):
        main[end:] = np.roll(main[end:], i, axis=1)
        bonus[end:] = np.roll(bonus[end:], i, axis=1)
        assert next(p for p in ridge.pair_plans(main, bonus, bonus_aware=True) if p[0]==end) == prefix
    with pytest.raises(ValueError, match="invalid draw"):
        ridge.next_bonus_pair(main, main)


def issued(tmp_path, monkeypatch):
    _, _, args = fixture(tmp_path, monkeypatch)
    out = args["out_dir"]
    (out/"prediction_corrections.csv").touch()
    result = weekly.publish(**args)
    frozen = weekly._frozen_target_rows(out, 709)
    return args, result, frozen


def test_control_proofs_verify_and_original_v1_stays_readable(tmp_path, monkeypatch):
    args, result, frozen = issued(tmp_path, monkeypatch)
    arms = proof.verify_frozen(frozen, result, 709)
    assert set(arms) == set(watch.ARMS)
    info = result["production_pair_fixed"]
    assert set(range(1,38)).difference(*arms["previous"]) == set(info["control"]["excluded"])
    for field, value in (("layout_sha256", "0"*64), ("excluded", [0, 10]),
                         ("weights", ["?"]*6), ("version", "unknown")):
        bad = deepcopy(result)
        data = bad["production_pair_fixed"]
        data["control"][field] = value
        data["evidence_sha256"] = proof.evidence_digest(data)
        with pytest.raises(ValueError, match="control"):
            proof.verify_frozen(frozen, bad, 709)
    old = dict(info)
    control = old.pop("control")
    for k in ("objective", "evidence_sha256", "lookback"):
        del old[k]
    old.update(version=proof.LEGACY_VERSION, selection_authority=proof.LEGACY_AUTHORITY,
               excluded=control["excluded"], weights=control["weights"],
               replacements=control["replacements"], final_layout_sha256=control["layout_sha256"])
    name = result["model_version"].replace(proof.VERSION, proof.LEGACY_VERSION)
    rows = [dict(row, model_version=name, predicted_numbers=ledger.fmt(ticket))
            for row, ticket in zip(frozen, arms["previous"], strict=True)]
    assert proof.verify_frozen(rows, dict(result, model_version=name, production_pair_fixed=old), 709) is None


def test_record_created_once_and_never_rebuilt_on_republish(tmp_path, monkeypatch):
    args, result, frozen = issued(tmp_path, monkeypatch)
    out = args["out_dir"]
    snapshot = out/"bonus_pair_oos/freeze_0709.json"
    original = snapshot.read_bytes()
    report = watch.summary(out)
    assert report["graded"] == 0 and report["pending"] == [709]
    assert report["totals"]["bonus"]["rate"] is None
    with pytest.raises(FileExistsError):
        watch.record_new_issue(out, 709, frozen, result)
    assert snapshot.read_bytes() == original
    for target in (708, 735):
        watch.record_new_issue(out, target, [], {})
        assert not watch._path(out, target).exists()
    snapshot.write_bytes(original.replace(b'"target": 709', b'"target": 710'))
    assert watch.summary(out)["blocked"] == [709]
    snapshot.unlink()
    assert weekly.publish(**args)["reason"] == "republished_frozen_ledger_prediction"
    assert not snapshot.exists()
    assert watch.summary(out)["missing"] == [709]


def test_grade_only_verified_actual_include_bonus_and_follow_corrections(tmp_path, monkeypatch):
    args, result, frozen = issued(tmp_path, monkeypatch)
    out = args["out_dir"]
    source, actuals = out/"source_validation.json", out/"actual_results.csv"
    source.write_text(json.dumps({"status":"ok", "verification":watch.TRUST, "latest":{"round":709}}))
    monkeypatch.setattr(ledger, "now_jst", lambda: "2026-12-25T20:00:00+09:00")
    tickets = proof.verify_frozen(frozen, result, 709)["bonus"]
    # Three main hits on the first ticket plus a bonus. Each other ticket has one main.
    main = tickets[0][:3] + tuple(t[0] for t in tickets[1:])
    row = {"回別":"第709回", "抽せん日":"2026-12-25", "本数字":ledger.fmt(main),
           "ボーナス数字":ledger.fmt(tickets[0][3:5]),
           **{f"{g}等当選金額":"900円" for g in range(1, 7)}}
    def append():
        assert ledger.append_actual_snapshots([row], out/"predictions.csv", actuals,
            source, out/"prediction_corrections.csv") == 1
    append()
    report = watch.summary(out)
    assert report["graded"] == 1 and report["pending"] == []
    assert report["totals"]["bonus"] == dict(won=1, rate=1, ge4=0, ge5=0, reference_roi=.6)
    assert "60.00%" in "\n".join(watch.status_lines(out))
    assert not report["automatic_promotion"] and not report["actual_purchase_verified"]
    row["6等当選金額"] = "該当なし"
    append()
    assert watch.summary(out)["totals"]["bonus"]["reference_roi"] is None
    row["本数字"] = ledger.fmt(tickets[0])
    row["ボーナス数字"] = ledger.fmt(tickets[1][:2])
    append()
    assert watch.summary(out)["totals"]["bonus"]["ge5"] == 1
    actual = ledger.read_csv(actuals)[-1]
    for key, value, field in (("source_status","historical","pending"),
                              ("source_verification","unknown","pending"),
                              ("recorded_at_jst","2026-12-25T13:32:00+09:00","blocked"),
                              ("result_id","x","blocked"), ("source_report_sha256","","blocked")):
        ledger.write_csv(actuals, [dict(actual, **{key:value})], ledger.ACTUAL_FIELDS)
        report = watch.summary(out)
        assert report[field] == [709] and report["graded"] == 0
    ledger.write_csv(actuals, [actual], ledger.ACTUAL_FIELDS)
    ledger.write_csv(out/"prediction_corrections.csv",
                     [{"action":"invalidate", "prediction_id":frozen[0]["prediction_id"]}],
                     ["action", "prediction_id"])
    assert watch.summary(out)["blocked"] == [709]


def test_mismatched_draw_day_stops_before_ledger_append(tmp_path, monkeypatch):
    _, _, args = fixture(tmp_path, monkeypatch)
    path = args["out_dir"]/"source_validation.json"
    path.write_text(path.read_text().replace("2026-12-25", "2027-01-08"))
    with pytest.raises(RuntimeError, match="schedule"):
        weekly.publish(**args)
    assert not (args["out_dir"]/"predictions.csv").exists()


def test_unavailable_monitor_never_causes_duplicate_issue(tmp_path, monkeypatch, capsys):
    _, _, args = fixture(tmp_path, monkeypatch)
    def unavailable(*args):
        raise OSError("read only")
    monkeypatch.setattr(watch, "record_new_issue", unavailable)
    assert weekly.publish(**args)["published"]
    assert "Paired monitoring unavailable" in capsys.readouterr().out
    assert weekly.publish(**args)["reason"] == "republished_frozen_ledger_prediction"
    assert len(ledger.read_csv(args["out_dir"]/"predictions.csv")) == 5
    assert watch.summary(args["out_dir"])["missing"] == [709]
