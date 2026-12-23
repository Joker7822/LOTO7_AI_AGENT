"""No-winner handling on historical prefixes and isolated future issues."""
import copy
import json
from dataclasses import asdict
from pathlib import Path

import numpy as np
import pytest

import audit_ledger as ledger
import loto7_v2_runner as v2
import production_roi_cooccurrence35_v4 as v4
import production_subset32 as subset
import production_ticket_geometry35 as geometry
import weekly_production_prediction as weekly
from balanced_uniform_portfolio import validate_portfolio
from production_roi_cash35_v2 import training_arrays_from_canonical_rows
from test_production_roi_cash35_v2 import _configure, _history
from test_production_subset32 import set_709_schedule


@pytest.mark.parametrize("target,prior,slot", [
    (348, 347, 1), (397, 396, 1), (495, 493, 2), (656, 655, 1), (657, 656, 1),
])
def test_historical_initial_jackpot_collision(target, prior, slot):
    rows = ledger.read_csv(Path("loto7.csv"))[:target-1]
    history, _, _ = training_arrays_from_canonical_rows(rows)
    initial = subset.rank_prefix(history)
    with pytest.raises(ValueError, match="missing necessary public payout"):
        v4.candidate_from_canonical_rows(rows, initial[1])
    with pytest.raises(ValueError, match="production boundary"):
        subset.production_rank(history, target)
    q, order, model, meta = subset.resolve_layout_rank(rows, initial)
    np.testing.assert_allclose(q, 1/37)
    assert order == subset.rank_order(np.ones(37), target)
    assert meta["payout_retry"]["matches"] == [
        {"draw": f"第{prior}回", "initial_ticket": slot}]
    assert meta["payout_retry"]["initial_mask"] == initial[3]["mask"] != 0
    assert meta["mask"] == 0 and meta["uniform_fallback"] and "-retry-" in model
    tickets, _ = v4.candidate_from_canonical_rows(rows, order)
    validate_portfolio(tickets)
    assert sorted(n for t in tickets for n in t) == sorted(order[:35])


def fixture(tmp_path, monkeypatch):
    # The gap-only model's top seven are exactly the last draw's labels.
    path = tmp_path / "history.csv"
    x = _history(path, n=708)
    rows = ledger.read_csv(path)
    for row in rows:
        row["1等口数"] = "1口"
    rows[-1]["1等当選金額"] = rows[-1]["1等口数"] = "該当なし"
    edges = np.zeros((32, 3))
    edges[8] = 0.01
    monkeypatch.setattr(subset, "block_scores", lambda *_: edges)
    _configure(monkeypatch)
    set_709_schedule(tmp_path/"out", monkeypatch)
    cfg = v2.DEFAULT_CHAMPION
    champion = tmp_path / "champion.json"
    champion.write_text(json.dumps({"model_version": cfg.version(), "config": asdict(cfg)}))
    ledger.write_csv(path, rows, list(rows[0]))
    return rows, x, dict(csv_path=path, out_dir=tmp_path/"out", champion_file=champion,
                         research_state=tmp_path/"unused.json")


def test_retry_state_verified_ledger_immutable(tmp_path, monkeypatch):
    rows, x, args = fixture(tmp_path, monkeypatch)
    result = weekly.publish(**args)
    out = args["out_dir"]
    state = json.loads((out/"agent_state.json").read_text())
    assert result["production_subset32"] == state["production_subset32"]
    assert result["production_subset32"]["payout_retry"]["initial_mask"] == 8
    assert result["model_version"].startswith(f"{subset.VERSION}-m00-retry-m08+")
    assert state["production_rank_order"] == subset.rank_order(np.ones(37), 709)
    assert len(ledger.read_csv(out/"predictions.csv")) == 5
    assert geometry.verify_canonical_publication(out)["checked_active_tickets"] == 5
    assert state["production_purchase_automation"] is False
    assert state["production_roi_prediction_skill_confirmed"] is False
    subset.verify_before_append(rows, state, 709)
    for change in ("omit", "mislabel", "forge", "exclusions"):
        bad = copy.deepcopy(state)
        details = bad["production_subset32"]
        if change == "omit":
            del details["payout_retry"]
        elif change == "mislabel":
            bad["production_rank_model_version"] = subset.production_rank(x, 709)[2]
        elif change == "forge":
            details["payout_retry"]["matches"][0]["draw"] = "第1回"
        else:
            bad["production_rank_excluded_numbers"] = [0, 0]
        with pytest.raises(RuntimeError, match="invalid subset ranking"):
            subset.verify_before_append(rows, bad, 709)
    files = [out/name for name in ("predictions.csv", "weekly_production_prediction_state.json")]
    before = [path.read_bytes() for path in files]
    monkeypatch.setattr(subset, "production_rank", lambda *_: pytest.fail("retrained"))
    assert weekly.publish(**args)["reason"] == "republished_frozen_ledger_prediction"
    assert [path.read_bytes() for path in files] == before


@pytest.mark.parametrize("idx,field,value", [
    (-1, "1等当選金額", ""), (-1, "1等口数", ""), (-1, "1等口数", "1口"),
    (-1, "1等当選金額", "100,000円"), (-1, "1等口数", "0口"),
    (-1, "2等当選金額", "該当なし"), (-2, "6等当選金額", "9,,00円"),
    (-104, "5等当選金額", ""), (-2, "1等当選金額", "0円"),
])
def test_invalid_source_does_not_authorize_retry(tmp_path, monkeypatch, idx, field, value):
    rows, _, args = fixture(tmp_path, monkeypatch)
    rows[idx][field] = value
    ledger.write_csv(args["csv_path"], rows, list(rows[0]))
    with pytest.raises(ValueError, match="count|payout"):
        weekly.publish(**args)
    assert not (args["out_dir"]/"predictions.csv").exists()


def test_noncollision_outside_lookback_and_already_uniform(tmp_path, monkeypatch):
    rows, x, _ = fixture(tmp_path, monkeypatch)
    initial = subset.production_rank(x, 709)
    rows[-1]["1等口数"], rows[-1]["1等当選金額"] = "1口", "500,000,000円"
    rows[-105]["1等口数"] = rows[-105]["1等当選金額"] = "該当なし"
    rows[-105]["本数字"] = rows[-1]["本数字"]
    assert subset.resolve_layout_rank(rows, initial) is initial
    with pytest.raises(ValueError, match="target disagree"):
        subset.resolve_layout_rank(rows[:-1], initial)
    monkeypatch.setattr(subset, "block_scores", lambda *_: np.zeros((32, 3)))
    neutral = subset.production_rank(x, 709)
    rows[-1]["1等口数"] = rows[-1]["1等当選金額"] = "該当なし"
    rows[-1]["本数字"] = " ".join(map(str, neutral[1][:7]))
    with pytest.raises(ValueError, match="already in uniform layout"):
        subset.resolve_layout_rank(rows, neutral)


def test_secondary_failure_does_not_retry_again(tmp_path, monkeypatch):
    _, _, args = fixture(tmp_path, monkeypatch)
    calls = []
    def unavailable(rows, order):
        calls.append(order)
        raise ValueError("layout unavailable")
    monkeypatch.setattr(v4, "candidate_from_canonical_rows", unavailable)
    with pytest.raises(ValueError, match="layout unavailable"):
        weekly.publish(**args)
    assert calls == [subset.rank_order(np.ones(37), 709)]
    assert not (args["out_dir"]/"predictions.csv").exists()
