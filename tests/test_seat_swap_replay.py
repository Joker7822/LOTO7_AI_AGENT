from copy import deepcopy
from datetime import datetime, timedelta
import json
from pathlib import Path

import numpy as np
import pytest

import audit_ledger as ledger
from production_pair_ridge import next_pair
from production_roi_cash35_v2 import training_arrays_from_canonical_rows
from research import seat_swap_forward as forward
from research import seat_swap_replay as model


@pytest.fixture(scope="module")
def draws():
    return ledger.read_csv(Path("loto7.csv"))[:128]


@pytest.fixture(scope="module")
def records(draws):
    return model.replay(draws[:126])


def parse(row):
    return [tuple(map(int, t.split())) for t in row["tickets"].split("|")]


def test_all_swaps_match_direct_recount(draws, records):
    main, bonus, _ = training_arrays_from_canonical_rows(draws[:124])
    main, bonus = main[-104:], bonus[-104:]
    start = np.array(parse(records[0]))
    def totals(tickets):
        m = main[:, tickets-1].sum(axis=2)
        b = bonus[:, tickets-1].sum(axis=2)
        paid = ((m >= 4) | ((m == 3) & (b >= 1))).any(axis=1)
        return paid.reshape(2, 52).sum(axis=1), (m >= 4).any(axis=1).sum()
    baseline = totals(start)[0]
    delta, ge4 = model.swap_scores(start, main, bonus)
    assert len(set(zip(model.L, model.R))) == 490
    for k, (i, j) in enumerate(zip(model.L, model.R, strict=True)):
        tmp = start.copy().reshape(-1)
        tmp[i], tmp[j] = tmp[j], tmp[i]
        halves, hits = totals(tmp.reshape(5, 7))
        np.testing.assert_array_equal(halves-baseline, delta[k])
        assert hits == ge4[k]


def test_all_plans_use_production_35_and_budget(draws, records):
    assert len(records) == 14
    for i in range(2):
        group = records[i*7:i*7+7]
        assert [r["arm"] for r in group] == list(model.ARMS)
        start = parse(group[0])
        for r in group:
            result = parse(r)
            model.validate_portfolio(result)
            assert set().union(*result) == set().union(*start)
            if not r["arm"].startswith("swap"):
                continue
            path = json.loads(r["path"])
            assert len(path) == r["swaps"] <= int(r["arm"][-1])
            seats = [set(t) for t in start]
            for left, right in path:
                a = next(t for t in seats if left in t)
                b = next(t for t in seats if right in t)
                assert a is not b
                a.remove(left)
                b.remove(right)
                a.add(right)
                b.add(left)
            assert [tuple(sorted(t)) for t in seats] == result
            for field in ("fit_first", "fit_last"):
                assert r[field] >= group[0][field]+len(path)
        assert json.loads(group[1]["path"]) == json.loads(group[3]["path"])[:1]
        assert json.loads(group[2]["path"]) == json.loads(group[3]["path"])[:2]


def test_no_target_or_future_data_reaches_any_arm(draws, records):
    changed = deepcopy(draws)
    for i in range(124, 128):
        for field in ("本数字", "ボーナス数字", "5等当選金額"):
            changed[i][field] = draws[i-124][field]
    for r, alt in zip(records[:7], model.replay(changed)[:7], strict=True):
        for field in ("arm", "excluded_pair", "tickets", "path", "fit_first", "fit_last"):
            assert r[field] == alt[field]
    with pytest.raises(ValueError, match="insufficient"):
        model.replay(draws[:124])


def test_zero_gain_and_short_history(records):
    x = np.zeros((104,37), dtype=np.int8)
    x[:, :7] = 1
    bonus = np.zeros_like(x)
    bonus[:, 7:9] = 1
    perfect = [tuple(range(i, i+7)) for i in range(1, 36, 7)]
    snapshots = model.limited(perfect, x, bonus)
    assert all(tickets == perfect and swaps == 0 for tickets, swaps, _ in snapshots.values())
    with pytest.raises(ValueError, match="104 completed"):
        model.limited(perfect, x[:103], bonus[:103])


def test_missing_refits_are_never_losses(records):
    data = [dict(r, any_prize=None) if r["arm"] == "refit" else r for r in records]
    s = model.summarize(data)
    assert s["refit"]["held"] == 2 and s["refit"]["wins"] == 0
    assert s["refit"]["win_rate"] is None and s["refit"]["past_difference"] is None
    assert "fair_upper_tail" not in s["refit"]
    with pytest.raises(ValueError):
        model.summarize(data[:-1])
    with pytest.raises(ValueError):
        model.summarize([*data[:1], dict(data[1], excluded_pair="invalid"), *data[2:]])


def test_report_and_create_only_output(tmp_path, records):
    summary = model.save(records, "fixture", tmp_path/"new")
    assert summary["historical_only"] and not summary["production_promotion"]
    assert summary["future_observations"] == 0
    for arm in model.ARMS:
        s = summary["all"][arm]
        assert s["ge3"] >= s["ge4"] >= s["ge5"]
        assert sum(s["max_main_histogram"]) == 2
        assert s["gained"] - s["lost"] == s["wins"] - s["same_draw_base_wins"]
        assert s["ge3"] - s["match3_missed_bonus"] == s["wins"]
    with pytest.raises(FileExistsError):
        model.save(records, "fixture", tmp_path/"new")
    with pytest.raises(ValueError):
        model.reference_check(records, tmp_path/"new"/"layouts.csv")


@pytest.mark.parametrize("hour,minute,allowed", [(16,59,True), (17,0,False), (20,1,False)])
def test_future_cutoff(hour, minute, allowed):
    now = datetime(2026, 12, 25, hour, minute, tzinfo=forward.JST)
    if allowed:
        forward.before_cutoff(709, now.date(), now)
    else:
        with pytest.raises(ValueError):
            forward.before_cutoff(709, now.date(), now)
    for bad in (708, 735):
        with pytest.raises(ValueError):
            forward.before_cutoff(bad, now.date(), now)


def test_pending_then_synthetic_grade_and_tamper_checks(monkeypatch, draws, records):
    # Use an isolated synthetic schedule. No real future ticket or ledger is created.
    prefix = deepcopy(draws[:124])
    monkeypatch.setattr(forward, "FIRST", 125)
    actual = deepcopy(draws[124])
    day = datetime.fromisoformat(actual["抽せん日"]).replace(tzinfo=forward.JST)
    arms, hashes = forward.compute(prefix)
    assert model.pack(arms["fixed"][0]) == records[0]["tickets"]
    record = dict(target=125, version=model.VERSION, primary=model.PRIMARY, first=125, last=734,
                  scheduled=actual["抽せん日"], code_sha256=forward.code_identity(), issued=False,
                  research_only=True, promotion=False, recorded_at_jst=(day-timedelta(days=1)).isoformat(),
                  prefix_sha256=forward.digest(prefix), hashes=hashes, source_sha256="fixture")
    issued = [dict(target_round="第125回", ticket=str(i), predicted_numbers=ledger.fmt(t),
                   model_version="rank+pair-ridge-fixed-v1+v4",data_sha256="fixture",
                   prediction_created_at_jst=day.replace(hour=14).isoformat())
              for i,t in enumerate(arms["fixed"][0],1)]
    assert forward.grade(record, prefix, [])["status"] == "WAIT_FOR_RESULT"
    with pytest.raises(ValueError, match="baseline"):
        forward.grade(record, [*prefix, actual], [])
    result = forward.grade(record, [*prefix, actual], issued)
    assert result["scored"] and not result["promotion"]
    for r in records[:7]:
        assert result["results"][r["arm"]]["ticket_grades"] == r["ticket_grades"]
    for key, value in (("hashes", {}), ("code_sha256", {}), ("prefix_sha256", ""),
                       ("recorded_at_jst", day.replace(hour=17).isoformat())):
        with pytest.raises(ValueError):
            forward.grade(dict(record, **{key:value}), [*prefix, actual], issued)
    with pytest.raises(ValueError, match="baseline"):
        forward.grade(record, [*prefix, actual], [*issued[:-1],dict(issued[-1],predicted_numbers="")])
