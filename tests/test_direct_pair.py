"""Stage 19 regression tests. No network or actual forecast publication."""
from collections import Counter
from math import comb
from copy import deepcopy
from datetime import datetime
from itertools import combinations
import json
from pathlib import Path
import random

import pytest

from audit_ledger import read_csv
from research import direct_pair_replay as study
from research import direct_pair_forward as forward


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


@pytest.mark.parametrize("key,value", [("issued",True),("target",229.0),("primary","direct_rank_c3s2"),("target",230),("reference","current"),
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


def test_protocol_and_scope(tmp_path, monkeypatch):
    spec = study.protocol()
    assert spec["version"] == study.VERSION
    assert (spec["primary"], spec["reference"]) == (study.PRIMARY, study.REFERENCE)
    assert spec["history"] == [study.START, study.END] and spec["forward"] == [study.FIRST, study.LAST]
    assert spec["blocks"] == [52, 52] and spec["primary_metric"] == "main_ge5"
    assert tuple(spec["ratios"]) == study.RATIOS
    assert tuple(spec["proposals"]) == study.pairs.RULES
    assert tuple(spec["metrics"]) == study.METRICS
    assert len(study.CONTROLS) == 167 and len(set(study.ARMS)) == len(study.ARMS) == 193
    assert study.TESTS == 312 and not spec["production_promotion"]
    assert study.POLICIES[study.PRIMARY] == ("direct", "gain_c3s2", "w104_c3s2",
                                            "positive_gain_incumbent_c3s2", "c3s2")
    bad = tmp_path/"protocol.json"
    bad.write_text("{}")
    monkeypatch.setattr(study, "SPEC", bad)
    with pytest.raises(ValueError, match="drift"):
        study.protocol()


@pytest.mark.parametrize("early,late,reason", [(1,1,"accept"), (100,0,"late"), (0,100,"early"),
    (-1,9,"early"), (1,-1,"late"), (-1,0,"neither"), (0,0,"neither")])
def test_strict_two_half_test(early, late, reason):
    row = dict(delta_early=early, delta_late=late, identical=0, pair="13", early_pair="23", late_pair="13")
    assert study.decide("direct", row) == reason
    assert study.decide("aligned", row) == ("positions" if reason == "accept" else reason)
    assert study.decide("aligned", dict(row, early_pair="13")) == reason
    assert study.decide("direct", dict(row, identical=1)) == "identical"
    with pytest.raises(ValueError):
        study.decide("other", row)


@pytest.mark.parametrize("seed", [0, 2, 3, 4, 5, 8, 16])
def test_whole_layout_vs_previous_and_unchanged_controls(seed, history):
    parents, rank = sample(seed)
    original = deepcopy(parents)
    prefix = history[:228]
    old = study.prior.plans(parents, rank, prefix)
    controls = study.prior.grade(old, history[228])
    plans = study.plans(parents, rank, prefix)
    scores = study.grade(plans, history[228])
    assert original == parents and tuple(scores) == study.ARMS
    assert all(plans[k] == old[k] and scores[k] == controls[k] for k in study.CONTROLS)
    for arm, (gate, prop, inc, prev, ratio) in study.POLICIES.items():
        r = scores[arm]
        for field, name in (("base", "alternate_"+ratio), ("hold", inc), ("offer", prop)):
            ts = list(map(set, plans[name]["tickets"]))
            for half, block in (("early", prefix[-104:-52]), ("late", prefix[-52:])):
                expected = sum(comb(len(t.intersection(study.old.nums(row["本数字"]))), 2)
                               for t in ts for row in block)
                assert r[field+"_"+half] == expected
        ok = r["offer_early"] > r["hold_early"] and r["offer_late"] > r["hold_late"]
        if gate == "aligned":
            ok &= r["early_pair"] == r["late_pair"] == plans[prop]["pair"]
        chosen = prop if ok else inc
        assert r["selected"] == chosen and r["applied"] == r["accepted"] == ok
        assert r["previous_accepted"] == controls[prev]["accepted"]
        assert set().union(*plans[arm]["tickets"]) == set().union(*plans[inc]["tickets"])
        assert all(r[k] == v for k, v in controls[chosen].items())
        if not r["incumbent_changed"]:
            assert controls[prev]["tickets"] == r["tickets"]
    if seed in (2, 4):
        primary = scores[study.PRIMARY]
        assert primary["previous_accepted"] == 1 and not primary["accepted"]
        assert primary["reason"] == ("late" if seed == 2 else "early")


@pytest.mark.parametrize("key,bad", [("delta_early", 9999), ("selected","current"), ("pair","00"),
                                     ("previous_accepted",3), ("reason","fake"), ("tickets",())])
def test_reject_inconsistent_decision(key, bad, history):
    plans = study.plans(*sample(), history[:228])
    plans[study.PRIMARY][key] = bad
    with pytest.raises(ValueError, match="decision"):
        study.grade(plans, history[228])


def test_roll_forward_and_no_target_leakage(history):
    rows = deepcopy(history[:229])
    frame = study.old.rebuild(rows, check=True)[-1]
    scores, trace = study.replay([frame], rows)
    for k in ("本数字", "ボーナス数字", "4等当選金額"):
        rows[-1][k] = rows[9][k]
    other = study.old.rebuild(rows)[-1]
    new_scores, tr = study.replay([other], rows)
    assert frame == other and trace == tr
    for arm in study.POLICIES:
        exclude = {*study.METRICS, "reference_yen"}
        assert all(scores[0][arm][k] == new_scores[0][arm][k] for k in (*study.FIELDS, "tickets") if k not in exclude)
    for wrong in [[], [dict(frame, draw=230)], [dict(frame, date="invalid")]]:
        with pytest.raises(ValueError):
            study.replay(wrong, rows)
    with pytest.raises(ValueError):
        study.summarize(scores, "")


@pytest.mark.parametrize("g,l,t,k", [(0,0,0,0), (1,0,0,1), (0,1,4,3), (2,3,2,4), (2,2,2,6), (0,0,10,4)])
def test_switch_distribution_by_enumeration(g, l, t, k):
    values = [1]*g + [-1]*l + [0]*t
    ways = Counter(map(sum, combinations(values, k)))
    assert study.switch_counts(g, l, t, k) == ways
    with pytest.raises(ValueError):
        study.switch_counts(g, l, t, len(values)+1)


def test_conditional_switch_benchmark_and_same_layout():
    rows = []
    for flag, same, k, gain in [(0,0,1,1), (0,0,0,-1), (0,1,0,0), (1,0,0,0), (1,0,1,1), (1,0,0,0)]:
        a, b = int(gain > 0), int(gain < 0)
        chosen = dict.fromkeys(study.METRICS, a if k else b)
        rows.append({study.PRIMARY: dict(chosen, incumbent_changed=flag, identical=same, applied=k),
                     study.REFERENCE: dict.fromkeys(study.METRICS, b), "gain_c3s2": dict.fromkeys(study.METRICS, a)})
    x = study.timing_check(rows)["main_ge5"]
    assert [v["n"] for v in x["strata"]] == [2,3]
    assert x["counts"] == {"-1":"2", "0":"1", "1":"2", "2":"1"}
    assert x["mean"] == 1/3 and x["observed"] == 2
    assert (x["below"], x["equal"], x["above"]) == (5/6, 1/6, 0)


def test_missing_money_three_references_and_paired_tests(history):
    graded = study.grade(study.plans(*sample(),history[:228]),history[228])
    rows = [{k: dict(v, draw=i, reference_yen=None, main_ge5=int(k == study.PRIMARY))
             for k,v in graded.items()} for i in range(12)]
    t = study.summary(rows, test=True)[study.PRIMARY]
    assert t["accepted"]+t["skipped"] == 12
    for key in ("vs_hold", "vs_propose", "vs_previous"):
        assert t[key]["main_ge5"]["paired_p"] == 2/2**12
        assert t[key]["main_ge5"]["adjusted"] == 624/2**12
        assert t[key]["delta_yen"] is None and t[key]["main_ge5"]["gained"] == 12
    with pytest.raises(ValueError):
        study.summary([{}])


def test_detect_prior_drift(tmp_path):
    (tmp_path/"inputs.csv").write_text("draw\n228\n")
    with pytest.raises(ValueError, match="stage 18"):
        study.check_previous(tmp_path, {"inputs.csv": [dict(draw=229)]}, [], "")
