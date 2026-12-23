"""Stage 18 regression tests. No network or actual forecast publication."""
from collections import Counter
from copy import deepcopy
from datetime import datetime
from itertools import combinations
import json
from pathlib import Path
import random

import pytest

from audit_ledger import read_csv
from research import pair_hold_replay as study
from research import pair_hold_forward as forward


def sample(seed=3):
    rng = random.Random(seed)
    rank = list(range(1, 38))
    parents = {}
    for c in "CS":
        nums = rng.sample(rank, 35)
        parents[c] = [tuple(sorted(nums[i:i+7])) for i in range(0, 35, 7)]
    rng.shuffle(rank)
    return parents, rank


@pytest.fixture(scope="module")
def history():
    return read_csv(Path("loto7.csv"))[:230]


def fixture(monkeypatch,history):
    rows = deepcopy(history)
    prefix = rows[:228]
    monkeypatch.setattr(study,"FIRST",229)
    monkeypatch.setattr(forward.prior,"FIRST",229)
    parents, order = sample()
    opts = {study.old.PARENTS[k]:dict(tickets=parents[k]) for k in "CS"}
    monkeypatch.setattr(study.old.allocation,"forecast",lambda _:({"current":order},opts))
    plans = study.prior.plans(parents,order,prefix)
    digest = forward.prior.digest
    hashes = {k:digest([study.prior.VERSION,229,k,plans[k]]) for k in study.prior.ARMS}
    day = rows[228]["抽せん日"]
    stamp = datetime.fromisoformat(day).replace(tzinfo=forward.prior.JST)
    earlier = dict(target=229,scheduled=day,recorded_at_jst=stamp.isoformat(),
                   hashes=hashes,prefix_digest=digest(prefix))

    def verify(record, data, issued):
        if len(data) < 229:
            return dict(status="WAIT_FOR_RESULT",scored=False)
        if not issued:
            raise ValueError("missing verified ledger")
        return dict(scored=True,results=study.prior.grade(plans,rows[228]))

    monkeypatch.setattr(forward.previous,"grade",verify)
    _, proof = forward.selections(prefix,earlier)
    rec = dict(**forward.protocol(),**proof,earlier=earlier,target=229,scheduled=day,recorded_at_jst=stamp.isoformat())
    return json.loads(json.dumps(rec)), rows


def test_forward_pending_completed_missing_ledger(monkeypatch, history):
    rec, rows = fixture(monkeypatch,history)
    pending = forward.progress([rec],rows[:228],[])
    assert pending["pending"] == [229] and pending["scored"] == 0 and pending["totals"] is None
    with pytest.raises(ValueError,match="ledger"):
        forward.grade(rec,rows,[])
    done = forward.progress([rec],rows,[True])
    assert done["scored"] == 1 and done["missed"] == [230]
    assert done["totals"][study.PRIMARY]["n"] == 1 and not done["complete"]
    with pytest.raises(ValueError,match="duplicate"):
        forward.progress([rec,rec],rows,[True])


@pytest.mark.parametrize("key,value", [("issued",True),("target",229.0),("primary","rank_c3s2"),("target",230),("reference","current"),
    ("production_promotion",True),("hashes",{}),("code",{}),("prefix_digest",""),("earlier_digest",""),
    ("recorded_at_jst","2017-09-08T17:00:00+09:00")])
def test_tampering_and_cutoff(monkeypatch,history,key,value):
    rec,rows = fixture(monkeypatch,history)
    with pytest.raises(ValueError):
        forward.grade(dict(rec,**{key:value}),rows[:228],[])


def test_forward_mismatched_history_and_controls(monkeypatch,history):
    rec,rows = fixture(monkeypatch,history)
    wrong = deepcopy(rec)
    wrong["earlier"]["hashes"][study.REFERENCE] = ""
    wrong["earlier_digest"] = forward.prior.digest(wrong["earlier"])
    with pytest.raises(ValueError,match="control"):
        forward.grade(wrong,rows,[])
    rows[228]["抽せん日"] = rows[227]["抽せん日"]
    with pytest.raises(ValueError,match="result"):
        forward.grade(rec,rows,[True])
    rows[10]["本数字"] = "bad"
    with pytest.raises(ValueError, match="history"):
        forward.grade(rec,rows,[])


def test_protocol_and_fallback_ids(monkeypatch, tmp_path):
    p = study.protocol()
    assert (p["version"], p["primary"], p["reference"]) == (study.VERSION, study.PRIMARY, study.REFERENCE)
    assert p["history"] == [study.START, study.END] and p["forward"] == [study.FIRST, study.LAST]
    assert p["blocks"] == [study.HALF]*2 and not p["production_promotion"]
    assert tuple(p["groups"]) == study.GROUPS and tuple(p["metrics"]) == study.METRICS
    assert tuple(p["proposals"]) == study.prior.RULES
    assert len(study.ARMS) == len(set(study.ARMS)) == 167 and study.TESTS == 1000
    assert len(study.POLICIES) == 125
    assert not any("incumbent_current" in a for a in study.ARMS)
    file = tmp_path/"wrong.json"
    file.write_text("{}")
    monkeypatch.setattr(study, "SPEC", file)
    with pytest.raises(ValueError, match="drift"):
        study.protocol()


@pytest.mark.parametrize("gate,field,value,expected", [
    ("stable", "early", 0, "gain_not_positive"), ("stable", "late", -1, "gain_not_positive"),
    ("stable", "pair", "35", "pair_disagreement"),
    ("stable", "early_pair", "25", "pair_disagreement"),
    ("stable", "late_pair", "12", "pair_disagreement"),
    ("stable", "early_on_late", -1, "accept"),
    ("positive", "late_pair", "25", "accept"), ("positive", "early", 0, "gain_not_positive"),
    ("positive", "late", 0, "gain_not_positive"), ("positive", "early", -2, "gain_not_positive"),
    ("cross", "early_on_late", 0, "transfer_not_positive"),
    ("cross", "late_on_early", -1, "transfer_not_positive"),
    ("cross", "late", 0, "gain_not_positive"), ("cross", "late_pair", "23", "accept")])
def test_strict_boundaries_and_gate_independence(gate, field, value, expected):
    x = dict(early=1, late=1, pair="34", early_pair="34", late_pair="34", early_on_late=1, late_on_early=1)
    assert study.decide(gate, x) == "accept"
    x[field] = value
    assert study.decide(gate, x) == expected
    with pytest.raises(ValueError):
        study.decide("unsupported", x)


def test_no_leakage_or_date_drift(history):
    rows = deepcopy(history[:229])
    frame = study.old.rebuild(rows, check=True)[-1]
    original, trace = study.replay([frame], rows)
    for k in ("本数字", "ボーナス数字", "4等当選金額"):
        rows[-1][k] = rows[10][k]
    after = study.old.rebuild(rows)[-1]
    changed, other = study.replay([after], rows)
    assert frame == after and trace == other
    for arm in study.ARMS:
        assert all(original[0][arm].get(k) == changed[0][arm].get(k)
                   for k in ("tickets", "pair", "accepted", "reason", "selected"))
    with pytest.raises(ValueError):
        study.replay([], rows)
    with pytest.raises(ValueError):
        study.replay([dict(frame, draw=230)], rows)
    with pytest.raises(ValueError):
        study.replay([dict(frame, date="invalid")], rows)
    with pytest.raises(ValueError):
        study.summarize(original, "")


def test_only_104_prior_main_draws(history):
    rows = deepcopy(history)
    stored = study.blocks(rows)
    for half in stored:
        assert sum(half.values()) == 52*21
    rows[-105]["本数字"] = rows[-1]["ボーナス数字"] = "bad"
    assert study.blocks(rows) == stored
    with pytest.raises(ValueError):
        study.blocks(rows[:103])
    for key, value in [("本数字", "1 2 3 4 5 5 6"), ("回別", "第1回"), ("本数字", "01 02 03 04 05 06 38")]:
        bad = deepcopy(rows)
        bad[-104][key] = value
        with pytest.raises(ValueError):
            study.blocks(bad)


@pytest.mark.parametrize("seed", [0, 2, 3, 8, 26, 138, 211])
def test_exact_controls_and_only_two_possible_actions(history, seed):
    p, order = sample(seed)
    original = deepcopy(p)
    trace = []
    choices = study.plans(p, order, history, trace=trace)
    previous = study.prior.plans(p, order, history)
    assert p == original and len(trace) == 30 and tuple(choices) == study.ARMS
    scores = study.grade(choices, history[-1])
    control_scores = study.prior.grade(previous, history[-1])
    assert all(choices[a] == previous[a] and scores[a] == control_scores[a] for a in study.CONTROLS)
    for arm, (gate, proposal, fallback, q) in study.POLICIES.items():
        x = choices[arm]
        pair = previous[proposal]["pair"]
        info = next(r for r in trace if r["pair"] == pair and r["group"] == q)
        valid = min(info["early"], info["late"]) > 0
        if gate == "stable":
            valid &= info["early_pair"] == pair == info["late_pair"]
        if gate == "cross":
            valid &= min(info["early_on_late"], info["late_on_early"]) > 0
        a = proposal if valid else fallback
        assert scores[arm]["accepted"] == valid
        assert x["selected"] == a and x["tickets"] == previous[a]["tickets"]
        assert set().union(*x["tickets"]) == set().union(*previous[fallback]["tickets"])
        assert scores[arm]["applied"] == int(x["tickets"] != previous[fallback]["tickets"])
        assert all(scores[arm][k] == v for k, v in control_scores[a].items())
    choices[study.PRIMARY]["selected"] = "spread"
    with pytest.raises(ValueError, match="invalid decision"):
        study.grade(choices, history[-1])


def test_half_optima_against_enumeration(history):
    trace = []
    layouts = study.plans(*sample(), history, trace=trace)
    base = layouts["alternate_c3s2"]["tickets"]
    weights = [Counter(p for row in block for p in combinations(sorted(study.old.nums(row["本数字"])), 2))
               for block in (history[-104:-52], history[-52:])]
    data = [r for r in trace if r["group"] == "c3s2"]
    leaders = [[], []]
    for r in data:
        pair = r["pair"]
        i, j = study.prior.PAIRS[pair]
        pool = sorted(base[i]+base[j])
        opening = [sum(w[e] for t in (base[i], base[j]) for e in combinations(sorted(t), 2)) for w in weights]
        all_scores = []
        for idx, tail in enumerate(combinations(pool[1:], 6), 1):
            left = {pool[0], *tail}
            right = set(pool)-left
            edges = [e for t in (left, right) for e in combinations(sorted(t), 2)]
            profit = [sum(w[e] for e in edges)-o for w, o in zip(weights, opening)]
            moved = min(len(set(base[i]) ^ t) for t in (left, right))
            all_scores.append((*profit, moved, idx))
        for k, name in enumerate(["early", "late"]):
            best = min(all_scores, key=lambda a: (-a[k], a[2], a[3]))
            leaders[k].append((-best[k], best[2], pair))
            assert (best[k], best[2], best[3]) == (r[name+"_best"], r[name+"_moved"], r[name+"_split"])
            assert all_scores[r["split"]-1][k] == r[name]
            assert best[1-k] == r[("early_on_late", "late_on_early")[k]]
    assert {(r["early_pair"], r["late_pair"]) for r in data} == {tuple(min(a)[2] for a in leaders)}


def test_both_contrasts_pvalues_and_unknown_money(history):
    scores = study.grade(study.plans(*sample(), history), history[-1])
    rows = [{k: dict(v, draw=i, reference_yen=None, main_ge5=int(k == study.REFERENCE))
             for k, v in scores.items()} for i in range(14)]
    t = study.summary(rows, test=True)[study.PRIMARY]
    assert t["accepted"]+t["skipped"] == 14 and t["applied"] <= t["accepted"]
    assert t["vs_propose"]["main_ge5"]["paired_p"] == 2/2**14
    assert t["vs_propose"]["main_ge5"]["adjusted"] == 2000/2**14
    assert t["vs_hold"]["main_ge5"]["adjusted"] == 1
    assert t["vs_hold"]["delta_yen"] is None and t["vs_propose"]["delta_yen"] is None
    with pytest.raises(ValueError):
        study.summary([{}])
