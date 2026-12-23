from copy import deepcopy
from datetime import datetime, timedelta
import json
from pathlib import Path

import numpy as np
import pytest

import audit_ledger as ledger
from production_roi_cash35_v2 import training_arrays_from_canonical_rows
from research import upper_grade_replay as model
from research import upper_grade_forward as forward

prior = forward.prior


@pytest.fixture(scope="module")
def draws():
    return ledger.read_csv(Path("loto7.csv"))[:129]


@pytest.fixture(scope="module")
def records(draws):
    return model.replay(draws[:128])


def test_all_moves_match_direct_calculation(draws, records):
    main, bonus, payouts = training_arrays_from_canonical_rows(draws[:124])
    main, bonus, payouts = (x[-104:] for x in (main, bonus, payouts))
    seats = np.array([int(n) for n in records[0]["tickets"].replace("|", " ").split()])

    def direct(flat):
        t = flat.reshape(5, 7) - 1
        m = main[:, t].sum(axis=2)
        b = bonus[:, t].sum(axis=2)
        grade = np.where(m >= 4, m-2, 0)
        grade[(m == 3) & (b > 0)] = 1
        grade[(m == 6) & (b > 0)] = 5
        grade[m == 7] = 6
        prize = payouts[np.arange(104)[:, None], grade]
        prize = np.where(prize < 0, np.nan, prize)
        metrics = [grade.max(axis=1) > 0, m.max(axis=1) >= 4, m.max(axis=1) >= 5,
                   np.minimum(prize.sum(axis=1), 10000)]
        return np.stack(metrics).reshape(4, 2, 52).sum(axis=2)

    original = direct(seats)
    delta = model.changes(seats, main, bonus, payouts)
    assert delta.shape == (490, 4, 2)
    assert len(set(zip(model.L, model.R))) == 490
    for k, (i, j) in enumerate(zip(model.L, model.R, strict=True)):
        assert i // 7 != j // 7
        alt = seats.copy()
        alt[i], alt[j] = alt[j], alt[i]
        np.testing.assert_array_equal(direct(alt)-original, delta[k])


def test_bonus_and_cap_across_all_tickets():
    main = np.zeros((104, 37), dtype=int)
    main[:, [0, 1, 2, 7, 8, 9, 10]] = 1
    bonus = np.zeros_like(main)
    bonus[:52, [3, 36]] = 1
    bonus[52:, [35, 36]] = 1
    pays = np.tile(np.array([0, 2000, 9000, 12000, 40000, 50000, 60000]), (104, 1))
    seats = np.arange(1, 36)
    score = model.training(seats, main, bonus, pays)
    np.testing.assert_array_equal(score, [[52, 52], [52, 52], [0, 0], [520000, 468000]])
    pays[0, 1] = -1
    with pytest.raises(ValueError, match="unknown"):
        model.changes(seats, main, bonus, pays)
    with pytest.raises(ValueError, match="52-draw"):
        model.changes(seats, main[1:], bonus[1:], pays[1:])


def test_selection_rules_missing_awards_and_ties():
    d = np.zeros((5, 4, 2))
    assert model.choose(d, "joint") is None
    d[0, model.FOUR] = [12, 4]
    d[0, model.CASH] = [5000, -1]
    d[1, model.FIVE] = [10, 0]
    d[1, model.WIN] = [-1, 2]
    d[2, model.FOUR] = [99, 99]
    d[2, model.CASH] = [np.nan, 1]
    d[3:, model.FOUR] = [1, 1]
    assert model.choose(d, "joint") == 3
    assert model.choose(d, "four") == 0
    assert model.choose(d, "five") == 1
    d[3:, model.CASH, 0] = -1
    assert model.choose(d, "joint") is None
    with pytest.raises(ValueError):
        model.choose(d, "invalid")


def test_no_future_results_in_decisions(draws, records):
    changed = deepcopy(draws)
    for i in range(124, 129):
        for key in ("本数字", "ボーナス数字", "4等当選金額", "5等当選金額", "6等当選金額"):
            changed[i][key] = draws[i-124][key]
    n = len(model.ARMS)
    for r, other in zip(records[:n], model.replay(changed)[:n], strict=True):
        for key in ("arm", "excluded_pair", "tickets", "path", "gate_enabled"):
            assert r[key] == other[key]
        for key in r:
            if key.startswith("fit_"):
                assert r[key] == other[key]
    with pytest.raises(ValueError, match="not enough"):
        model.replay(draws[:124])


def test_gate_needs_a_full_strictly_prior_window(records):
    flat = [[0, 0, 0, 0]] * 103
    improved = [0, 1, 0, 0]
    assert model.gate_open(flat+[improved])
    assert not model.gate_open(flat[:-1]+[improved])
    assert not model.gate_open([improved]+flat+[[0, 0, 0, 0]])
    assert not model.gate_open(flat+[[1, 0, 0, 1]])
    assert not model.gate_open(flat+[[0, 1, 0, -1]])
    assert not model.gate_open(flat[:-1]+[None, improved])
    data = []
    for i in range(105):
        for row in records[:len(model.ARMS)]:
            is_joint = row["arm"] == "joint"
            enabled = int(i == 104)
            data.append(dict(row, draw=i+125, gate_enabled=enabled, any_prize=1,
                             main_ge4=int(is_joint), main_ge5=0, capped_yen=1000,
                             tickets="y" if is_joint or (enabled and row["arm"] == "gated") else "x"))
    assert model.gate_audit(data) == dict(complete_windows=1, nondeclining_all_four=1, enabled=1)
    data[-1]["tickets"] = "x"
    with pytest.raises(ValueError, match="strict past"):
        model.gate_audit(data)


def test_aligned_omission_and_missing_amount(records):
    delta = [1000, -500, 100, -900]
    data = [dict(r, reference_yen=2000+(delta[r["draw"]-125] if r["arm"] == "five" else 0))
            for r in records]
    s = model.sensitivity(data)["five"]
    assert s == dict(difference_yen=-300, drop_one_low_yen=-1300, drop_one_high_yen=600,
                     drop_one_wins=2, drop_one_losses=2)
    data[0]["reference_yen"] = None
    assert model.sensitivity(data)["five"] is None


def test_replay_integrity_and_reports(records, tmp_path):
    out = tmp_path/"new"
    s = model.save(records, "fixture", out)
    assert s["historical_only"] and not s["promotion"] and not s["purchase_automation"]
    assert [p["first"] for p in s["quarters"]] == [125, 126, 127, 128]
    for arm in model.ARMS:
        a = s["all"][arm]
        assert a["any_prize"]["count"] >= a["main_ge4"]["count"] >= a["main_ge5"]["count"]
        assert sum(a["ticket_grades"].values()) == 20
    model.check_prior(records, out/"upper_grades.csv")
    with pytest.raises(ValueError, match="mismatch"):
        model.check_prior([dict(records[0], tickets="x"), *records[1:]], out/"upper_grades.csv")
    with pytest.raises(ValueError, match="35 labels"):
        model.summarize([records[0], dict(records[1], excluded_pair="x"), *records[2:]])
    with pytest.raises(FileExistsError):
        model.save(records, "fixture", out)
    assert model.fair_threshold(4) == pytest.approx(0.0735498090811)
    assert model.fair_threshold(5) == pytest.approx(0.00453888855217)
    with pytest.raises(ValueError):
        model.fair_threshold(3)


def test_forward_and_replay_match_and_reject_tampering(draws, records, monkeypatch):
    monkeypatch.setattr(prior, "FIRST", 126)
    prefix, actual = draws[:125], draws[125]
    day = datetime.fromisoformat(actual["抽せん日"]).replace(tzinfo=prior.JST)
    arms, hashes = prior.compute(prefix)
    earlier = dict(target=126, first=126, last=734, version=prior.study.VERSION,
                   primary=prior.study.PRIMARY, issued=False, research_only=True, promotion=False,
                   prefix_sha256=prior.digest(prefix), source_sha256="fixture", hashes=hashes,
                   scheduled=actual["抽せん日"], recorded_at_jst=(day-timedelta(days=1)).isoformat(),
                   code_sha256=prior.code_identity())
    layouts, proof = forward.commitment(prefix, earlier)
    record = dict(version=model.VERSION, target=126, primary=model.PRIMARY, earlier=earlier,
                  code=forward.identity(), recorded_at_jst=day.isoformat(), research_only=True,
                  production_promotion=False, issued=False, **proof)
    issued = [dict(target_round="第126回", ticket=str(i), predicted_numbers=ledger.fmt(t),
                   model_version="rank+pair-ridge-fixed-v1+v4", data_sha256="fixture",
                   prediction_created_at_jst=day.replace(hour=14).isoformat())
              for i, t in enumerate(arms["fixed"][0], 1)]
    assert forward.grade(record, prefix, [])["status"] == "WAIT_FOR_RESULT"
    with pytest.raises(ValueError, match="baseline"):
        forward.grade(record, draws, [])
    result = forward.grade(json.loads(json.dumps(record)), draws, issued)
    assert result["scored"] and not result["production_promotion"]
    for r in records[len(model.ARMS):2*len(model.ARMS)]:
        assert prior.study.pack(layouts[r["arm"]][0]) == r["tickets"]
        assert result["results"][r["arm"]]["ticket_grades"] == r["ticket_grades"]
    for key, value in (("hashes", dict(proof["hashes"], five="bad")), ("issued", True),
                       ("recorded_at_jst", day.replace(hour=17).isoformat()), ("code", {})):
        with pytest.raises(ValueError):
            forward.grade(dict(record, **{key: value}), draws, issued)
