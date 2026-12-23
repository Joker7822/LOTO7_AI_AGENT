"""Stage 14 regression tests. No network or actual forecast publication."""
from copy import deepcopy
from datetime import datetime
from itertools import combinations, product
import json
from pathlib import Path
import random

import pytest

from audit_ledger import read_csv
from research import refill_replay as study
from research import refill_forward as forward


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


def test_protocol_matches_runtime(tmp_path, monkeypatch):
    p = study.protocol()
    assert (p["version"],p["primary"],p["reference"]) == (study.VERSION,study.PRIMARY,study.REFERENCE)
    assert p["forward"] == [study.FIRST, study.LAST]
    assert p["history"][0] == study.START and p["pair_window"] == study.WINDOW
    assert tuple(p["rules"]) == study.RULES and tuple(p["ratios"]) == study.RATIOS
    assert tuple(p["metrics"]) == study.METRICS and study.TESTS == 30
    path = tmp_path/"bad.json"
    path.write_text("{}")
    monkeypatch.setattr(study,"SPEC",path)
    with pytest.raises(ValueError, match="drift"):
        study.protocol()


@pytest.mark.parametrize("seed", [0,2,3,4,8,26,38,138,174,211])
def test_complete_legal_space_and_rules(history, seed):
    parents, order = sample(seed)
    before = deepcopy(parents)
    layouts, menus = study.plans(parents, order, history)
    stage13 = study.third.plans(parents, order)
    assert parents == before and tuple(layouts) == study.ARMS
    assert all(layouts[k] == stage13[k] for k in study.CONTROLS)
    history_sets = [set(map(int,r["本数字"].split())) for r in history[-104:]]
    for q in study.RATIOS:
        base = stage13["third_"+q]
        tickets, raw = base["tickets"], base["original"]
        free = [i for i,(t,u) in enumerate(zip(tickets,raw)) if t != u]
        labels = {base["labels"][k][0] for k in range(5) if k not in free}
        options = menus[q]
        if len(free) != 2 or len(labels) < 2:
            assert not options and all(layouts[r+"_"+q] == base for r in study.RULES)
            continue
        i,j = free
        pool = set().union(*tickets)-set().union(*raw)
        a = base["edits"][i]
        ranked = [x for x in order if x in pool]
        expected = {frozenset(x) for x in combinations(pool,a)}
        assert len(options) == len(expected)
        assert {frozenset(o["left"]) for o in options} == expected
        bins = [[],[]]
        for x in ranked:
            b = 0 if len(bins[0]) < a and (len(bins[0]) <= len(bins[1]) or len(bins[1]) == len(pool)-a) else 1
            bins[b].append(x)
        assert set(layouts["alternate_"+q]["tickets"][i]) & pool == set(bins[0])
        assert set(layouts["reverse_"+q]["tickets"][i]) & pool == set(ranked[-a:])
        assert sorted(r for o in options for r in o["selected"]) == sorted(study.RULES)
        for o in options:
            ts = o["tickets"]
            assert set().union(*ts) == set().union(*tickets)
            assert all(len(set(t)-set(u)) == n for t,u,n in zip(ts,raw,base["edits"]))
            assert all(set(t)-pool == set(u)-pool for t,u in zip(ts,tickets))
            assert o["moved"] == sum(len(set(t)-set(u)) for t,u in zip(ts,tickets))
            assert o["gap"] == abs(sum(map(order.index,ts[i]))-sum(map(order.index,ts[j])))
            assert o["pairs"] == sum(n*(n-1)//2 for h in history_sets for k in (i,j)
                                     for n in [len(h.intersection(ts[k]))])
            for r in o["selected"]:
                assert layouts[r+"_"+q]["tickets"] == ts
        for r,field,sign in [("balance","gap",1),("focus","gap",-1),("pairs","pairs",-1)]:
            best = min(options,key=lambda o:(sign*o[field],o["moved"],list(map(order.index,o["left"]))))
            assert r in best["selected"]


def test_alternate_all_capacities_and_tie_breaks():
    for a,b in product(range(1,8),repeat=2):
        pool = tuple(range(a+b))
        opts = [dict(pool=pool,left=p,gap=1,pairs=0,moved=2*len(set(p)-set(pool[:a])),id=k)
                for k,p in enumerate(combinations(pool,a),1)]
        picks = study.select(opts)
        assert all(picks[r] == opts[0] for r in ("balance","focus","pairs","third"))
        deal = [k for step in range(max(a,b)) for k,n in enumerate((a,b)) if step < n]
        assert picks["alternate"]["left"] == tuple(k for k,v in enumerate(deal) if not v)


def test_window_ignores_older_rows_and_bonus(history):
    prefix = deepcopy(history)
    counts = study.pair_counts(prefix)
    assert sum(counts.values()) == 104*21
    prefix[-105]["本数字"] = "00"
    prefix[-1]["ボーナス数字"] = "00"
    assert counts == study.pair_counts(prefix)
    with pytest.raises(ValueError):
        study.pair_counts(prefix[:103])
    prefix[-104]["回別"] = "第1回"
    with pytest.raises(ValueError):
        study.pair_counts(prefix)


@pytest.mark.parametrize("field", ["edits","order","rank"])
def test_invalid_refill(field):
    parents,order = sample()
    base = study.third.plans(parents,order)[study.REFERENCE]
    if field == "edits":
        base["edits"] = (0,)*5
    elif field == "order":
        order[0] = order[-1]
    else:
        order.reverse()
    with pytest.raises(ValueError):
        study.menu(base,order,{})


def test_no_target_lookahead(history):
    rows = deepcopy(history[:229])
    frame = study.old.rebuild(rows,check=True)[-1]
    results, options = study.replay([frame], rows)
    ranks, choices = study.old.allocation.forecast(rows[:-1])
    parents = {c:choices[study.old.PARENTS[c]]["tickets"] for c in "CS"}
    layouts, _ = study.plans(parents,ranks["current"],rows[:-1])
    for k in ("本数字","ボーナス数字","5等当選金額"):
        rows[-1][k] = rows[8][k]
    after = study.old.rebuild(rows)[-1]
    assert frame == after
    revised, _ = study.replay([after],rows)
    for a in study.ARMS:
        assert results[0][a]["tickets"] == revised[0][a]["tickets"] == study.old.pack(layouts[a]["tickets"])
    with pytest.raises(ValueError):
        study.replay([],rows)
    with pytest.raises(ValueError):
        study.replay([dict(frame,draw=230)],rows)
    with pytest.raises(ValueError):
        study.summary([{}])


def test_bounds_paid_and_missing(history):
    p,o = sample()
    plans, menus = study.plans(p,o,history[:228])
    first = plans[study.PRIMARY]["tickets"][0]
    actual = {"本数字":" ".join(map(str,first)), "ボーナス数字":" ".join(map(str,[n for n in o if n not in first][:2]))}
    scores = study.grade(plans,actual,p)
    rows = [{a:dict(draw=229,**s) for a,s in scores.items()}]
    options = study.score_options(menus,actual,scores,229,"2017-09-08")
    b = study.bounds(rows,options,"c3s2")
    assert b["reference_yen"] is None and b["main_ge5"]["low"] == b["main_ge5"]["high"] == 1
    assert study.summary(rows)[study.PRIMARY]["vs_third"]["delta_yen"] is None
    with pytest.raises(ValueError):
        study.bounds(rows,[],"c3s2")
    with pytest.raises(ValueError):
        study.grade({},actual,p)


def fixture(monkeypatch,history):
    rows = deepcopy(history)
    prefix = rows[:228]
    monkeypatch.setattr(study,"FIRST",229)
    monkeypatch.setattr(forward.prior,"FIRST",229)
    parents, order = sample()
    opts = {study.old.PARENTS[k]:dict(tickets=parents[k]) for k in "CS"}
    monkeypatch.setattr(study.old.allocation,"forecast",lambda _:({"current":order},opts))
    plans = study.third.plans(parents,order)
    digest = forward.prior.digest
    hashes = {k:digest([study.third.VERSION,229,k,plans[k]]) for k in study.third.ARMS}
    day = rows[228]["抽せん日"]
    stamp = datetime.fromisoformat(day).replace(tzinfo=forward.prior.JST)
    earlier = dict(target=229,scheduled=day,recorded_at_jst=stamp.isoformat(),
                   hashes=hashes,prefix_digest=digest(prefix))

    def verify(record, data, issued):
        if len(data) < 229:
            return dict(status="WAIT_FOR_RESULT",scored=False)
        if not issued:
            raise ValueError("missing verified ledger")
        return dict(scored=True,results=study.third.grade(plans,rows[228],parents))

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


@pytest.mark.parametrize("key,value", [("issued",True),("target",230),("reference","current"),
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
