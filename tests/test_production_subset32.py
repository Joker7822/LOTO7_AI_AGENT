import json
from dataclasses import asdict

import numpy as np
import pytest

import audit_ledger as ledger
import loto7_v2_runner as v2
import production_subset32 as p
import production_ticket_geometry35 as geometry
import weekly_production_prediction as weekly
from test_production_roi_cash35_v2 import _history, _configure


def test_cost_majority_and_exclusion():
    z = np.zeros((32, 3))
    z[1] = 1
    z[2] = 2
    z[4] = [100, 100, 0]
    assert p.choose_subset(z, 708) == 1
    assert p.choose_subset(z, 708, no20=True) == 2
    z[2, 0] = -1
    assert p.choose_subset(z, 708, no20=True) == 0
    z[2, 1] = np.nan
    with pytest.raises(ValueError):
        p.choose_subset(z, 708)


def test_fallback_and_boundary(tmp_path, monkeypatch):
    x = _history(tmp_path/"data.csv", n=709)
    monkeypatch.setattr(p, "block_scores", lambda *_: np.zeros((32, 3)))
    q, order, model, meta = p.production_rank(x[:-1], 709)
    assert sorted(order) == list(range(1, 38))
    assert order == p.production_rank(x[:-1], 709)[1] != p.production_rank(x, 710)[1]
    assert meta["uniform_fallback"] and model.endswith("-m00")
    np.testing.assert_allclose(q, np.ones(37)/37)
    for target in (708, 710):
        with pytest.raises(ValueError):
            p.production_rank(x[:-1], target)


def set_709_schedule(out, monkeypatch):
    out.mkdir(exist_ok=True)
    monkeypatch.setattr(weekly.v4, "now_jst", lambda: "2026-12-25T13:17:00+09:00")
    (out/"source_validation.json").write_text(json.dumps({
        "status": "ok", "verification": "verified_two_result_sources",
        "latest": {"round": 708, "date": "2026-12-18"},
        "sources": {"official_schedule": {"round": 709, "date": "2026-12-25"}},
    }))


def test_new_issue_verified_from_history_and_republish(tmp_path, monkeypatch):
    data = tmp_path/"data.csv"
    x = _history(data, n=708)
    _configure(monkeypatch)
    out = tmp_path/"out"
    set_709_schedule(out, monkeypatch)
    cfg = v2.DEFAULT_CHAMPION
    champion = tmp_path/"model.json"
    champion.write_text(json.dumps({"model_version":cfg.version(), "config":asdict(cfg)}))
    args = dict(csv_path=data, out_dir=out, champion_file=champion, research_state=tmp_path/"missing")
    result = weekly.publish(**args)
    state = json.loads((out/"agent_state.json").read_text())
    _, ranking, model, meta = p.production_rank(x, 709)
    assert result["production_subset32"] == meta and not meta["mask"] & 1
    assert result["model_version"].startswith(model+"+")
    assert state["production_rank_order"] == ranking
    assert geometry.verify_canonical_publication(out)["checked_active_tickets"] == 5
    for key, value in [("production_rank_order", ranking[::-1]), ("production_subset32", {})]:
        with pytest.raises(RuntimeError, match="invalid subset ranking"):
            p.verify_before_append(ledger.read_csv(data), {**state, key:value}, 709)
    frozen = (out/"predictions.csv").read_bytes()
    assert weekly.publish(**args)["published"]
    assert (out/"predictions.csv").read_bytes() == frozen
