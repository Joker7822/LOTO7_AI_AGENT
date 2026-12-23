from copy import deepcopy
from datetime import datetime, timedelta
import json
from math import comb
from pathlib import Path

import numpy as np
import pytest

import audit_ledger as ledger
from production_roi_cash35_v2 import training_arrays_from_canonical_rows
from research import role_mix_forward as future
from research import role_mix_replay as model


@pytest.fixture(scope="module")
def history():
    return ledger.read_csv(Path("loto7.csv"))


@pytest.fixture(scope="module")
def data(history):
    return model.replay(history[:128])


def test_all_490_deltas_directly(history):
    main, bonus, payouts = (a[-104:] for a in training_arrays_from_canonical_rows(history[:124]))
    start = np.arange(1, 36)

    def direct(seats):
        grid = seats.reshape(5, 7)-1
        hits = main[:, grid].sum(axis=2)
        bon = bonus[:, grid].sum(axis=2)
        ranks = np.select([hits == 7, (hits == 6) & (bon > 0), hits == 6, hits == 5,
                           hits == 4, (hits == 3) & (bon > 0)], [6, 5, 4, 3, 2, 1])
        money = payouts[np.arange(104)[:, None], ranks]
        amounts = np.where(money < 0, np.nan, money).sum(axis=1)
        best = ranks.max(axis=1)
        miss = (hits.max(axis=1) == 3) & (best == 0)
        stats = [best > 0, best >= 2, best >= 3, np.minimum(amounts, 10000), best == 1, miss]
        return np.stack(stats).reshape(6, 2, 52).sum(axis=2), miss, best == 1

    current, lost, _ = direct(start)
    delta, rescued = model.move_scores(start, main, bonus, payouts)
    assert delta.shape == (490, 6, 2)
    for n, (i, j) in enumerate(zip(model.L, model.R, strict=True)):
        trial = start.copy()
        trial[i], trial[j] = start[j], start[i]
        totals, _, wins = direct(trial)
        np.testing.assert_array_equal(delta[n], totals-current)
        assert rescued[n] == np.count_nonzero(lost & wins)


def test_whole_ticket_copy_and_impossible_three_cycle(history):
    main, bonus = training_arrays_from_canonical_rows(history[:104])[:2]
    base = [tuple(range(i, i+7)) for i in range(1, 36, 7)]
    def rotate(*indices):
        d = list(base)
        for left, right in zip(indices, indices[1:]+indices[:1]):
            d[left] = tuple(sorted([base[right][0], *base[left][1:]]))
        return d
    assert model.blend(base, rotate(0, 1), main, bonus) == rotate(0, 1)
    assert model.blend(base, rotate(0, 1, 2), main, bonus) == base
    donor = rotate(0, 1)[:2]+rotate(2, 3)[2:]
    assert model.blend(base, donor, main, bonus) in (rotate(0, 1), rotate(2, 3))
    different = base[:4]+[tuple(range(30, 37))]
    with pytest.raises(ValueError, match="pools"):
        model.blend(base, different, main, bonus)


def test_protection_and_restricted_second_move():
    values = np.zeros((490, 6, 2))
    hits = np.zeros(490, dtype=int)
    first = 0
    second = next(i for i, (a,b) in enumerate(zip(model.A, model.B)) if a == 2 and b == 3)
    for n in (first, second):
        values[n, model.WIN] = [1, 1]
        values[n, model.SIX] = [1, 1]
        values[n, model.MISS] = [0, -1]
        hits[n] = 1
    values[second, model.WIN] = [3, 3]
    assert model.best_move(values, hits) == second
    assert model.best_move(values, hits, (0, 1)) == first
    assert model.best_move(values, hits*0) is None
    for key, wrong in ((model.WIN, 0), (model.FOUR, -1), (model.FIVE, -1), (model.SIX, -1),
                       (model.CASH, -1), (model.CASH, np.nan), (model.MISS, 1)):
        modified = values.copy()
        modified[first, key, 0] = wrong
        assert model.best_move(modified, hits, (0, 1)) is None


def test_three_plus_bonus_is_not_a_miss(history):
    base = [tuple(range(i, i+7)) for i in range(1, 36, 7)]
    row = dict(history[0], 本数字="01 02 03 09 11 18 21", ボーナス数字="10 24")
    assert model.grade(base, row)["miss_three"] == 1
    result = model.grade(base, dict(row, ボーナス数字="04 24"))
    assert (result["miss_three"], result["six_only"], result["six_tickets"]) == (0, 1, 1)
    double = dict(row, 本数字="01 02 03 08 09 10 15", ボーナス数字="04 11")
    result = model.grade(base, double)
    assert (result["any_prize"], result["six_only"], result["six_tickets"]) == (1, 1, 2)
    with pytest.raises(ValueError, match="payout"):
        model.grade(base, dict(double, **{"6等当選金額": ""}))


def test_no_target_and_future_effect(history, data):
    altered = deepcopy(history[:129])
    for i in range(124, 129):
        for k in ("本数字", "ボーナス数字", "4等当選金額", "5等当選金額", "6等当選金額"):
            altered[i][k] = history[i-124][k]
    n = len(model.ARMS)
    for a,b in zip(model.replay(altered)[:n], data[:n], strict=True):
        for k in a:
            if k in ("tickets", "path", "arm", "excluded_pair", "changed_slots") or k.startswith("fit_"):
                assert a[k] == b[k]
    with pytest.raises(ValueError, match="not enough"):
        model.replay(history[:124])


def test_611_from_prefix_alone(history):
    arrays = training_arrays_from_canonical_rows(history[:610])
    pair = future.next_pair(*arrays[:2])[2]
    choices = model.decide(history[:610], *arrays, pair)
    fixed = choices["fixed"][0]
    guarded, moves = choices[model.PRIMARY]
    assert moves == [[8,9]]
    assert model.ticket_ids(fixed, guarded) == [1,3]
    assert model.grade(fixed, history[610])["reference_yen"] == 8300
    assert model.grade(guarded, history[610])["best_grade"] == "3等"
    assert model.grade(guarded, history[610])["reference_yen"] == 647700


@pytest.mark.parametrize("k", (4,5))
def test_single_swap_odds_by_direct_count(k):
    result = model.single_swap_opportunity(f"main_ge{k}")
    # The receiving six contain k-1 mains, the donor sends a main and receives a non-main.
    # For k=4, exclude three remaining mains entirely in the donor's six.
    choices = 2*comb(6,k-1)*(comb(29,7-k)-(comb(6,3) if k == 4 else 0))*comb(30,2)
    assert result["swapped_only"] == result["fixed_only"] == choices
    assert result["no_difference_lower_bound_26"] == pytest.approx((1-result["disagreement"])**26)


def test_complete_periods_and_order(data, tmp_path):
    summary = model.save(data, "sample", tmp_path/"out")
    assert not summary["production_promotion"] and summary["future_observations"] == 0
    assert [p["first"] for p in summary["quarters"]] == list(range(125,129))
    for arm in model.ARMS:
        stats = summary["all"][arm]
        assert sum(stats["transitions"].values()) == 4
        assert stats["any_prize"]["total"] == stats["six_only"]["total"]+stats["main_ge4"]["total"]
    with pytest.raises(FileExistsError):
        model.save(data, "sample", tmp_path/"out")
    with pytest.raises(ValueError):
        model.summarize(data[:-1])
    with pytest.raises(ValueError):
        model.summarize([data[1],data[0],*data[2:]])
    with pytest.raises(ValueError):
        model.summarize([data[0],dict(data[1], excluded_pair="x"),*data[2:]])


def test_pending_scored_missing_and_tampered(monkeypatch, history, data):
    prior = future.prior
    for module in (prior, model):
        monkeypatch.setattr(module, "FIRST", 126)
    prefix, actual = history[:125], history[125]
    day = datetime.fromisoformat(actual["抽せん日"]).replace(tzinfo=prior.JST)
    arms, hashes = prior.compute(prefix)
    first = dict(target=126, first=126, last=734, version=prior.study.VERSION,
                 primary=prior.study.PRIMARY, issued=False, research_only=True, promotion=False,
                 prefix_sha256=prior.digest(prefix), source_sha256="fixture", hashes=hashes,
                 scheduled=actual["抽せん日"], recorded_at_jst=(day-timedelta(days=2)).isoformat(),
                 code_sha256=prior.code_identity())
    prev = future.previous
    _, proof = prev.commitment(prefix, first)
    earlier = dict(version=prev.current.VERSION, target=126, primary=prev.current.PRIMARY,
                   earlier=first, code=prev.identity(), recorded_at_jst=(day-timedelta(days=1)).isoformat(),
                   research_only=True, production_promotion=False, issued=False, **proof)
    _, hashes = future.selections(prefix, earlier)
    rec = dict(**future.protocol(), earlier=earlier, target=126, scheduled=actual["抽せん日"],
               recorded_at_jst=day.isoformat(), hashes=hashes)
    issued = [dict(target_round="第126回", ticket=str(i), predicted_numbers=ledger.fmt(t),
                   model_version="rank+pair-ridge-fixed-v1+v4", data_sha256="fixture",
                   prediction_created_at_jst=day.replace(hour=14).isoformat())
              for i,t in enumerate(arms["fixed"][0],1)]
    pending = future.progress([rec], prefix, [])
    assert pending["totals"] is None and pending["scored"] == 0 and pending["pending"] == [126]
    with pytest.raises(ValueError, match="baseline"):
        future.grade(rec, history[:126], [])
    done = future.progress([json.loads(json.dumps(rec))], history[:127], issued)
    assert done["scored"] == 1 and done["missed"] == [127] and not done["complete"]
    assert not done["production_promotion"] and done["pending"] == []
    for r in data[len(model.ARMS):2*len(model.ARMS)]:
        for key in future.FIELDS:
            assert done["totals"][r["arm"]][key] == r[key]
    with pytest.raises(ValueError, match="duplicate"):
        future.progress([rec,rec], prefix, [])
    for key,val in (("hashes",dict(hashes, blend="bad")),("issued",True),("code",{}),
                    ("recorded_at_jst",day.replace(hour=17).isoformat())):
        with pytest.raises(ValueError):
            future.grade(dict(rec, **{key:val}), prefix, [])
