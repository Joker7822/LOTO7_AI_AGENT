"""Stage 15 regression tests. No network or actual forecast publication."""
from collections import Counter
from copy import deepcopy
from datetime import datetime
from itertools import combinations
from math import comb
import json
from pathlib import Path
import random

import pytest

from audit_ledger import read_csv
from research import repartition_replay as study
from research import repartition_forward as forward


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
    assert p["history"][0] == study.START and p["window"] == study.WINDOW
    assert tuple(p["rules"]) == study.RULES and tuple(p["ratios"]) == study.RATIOS
    assert tuple(p["metrics"]) == study.METRICS and study.TESTS == 30
    path = tmp_path/"bad.json"
    path.write_text("{}")
    monkeypatch.setattr(study,"SPEC",path)
    with pytest.raises(ValueError, match="drift"):
        study.protocol()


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


def fixture(monkeypatch,history):
    rows = deepcopy(history)
    prefix = rows[:228]
    monkeypatch.setattr(study,"FIRST",229)
    monkeypatch.setattr(forward.prior,"FIRST",229)
    parents, order = sample()
    opts = {study.old.PARENTS[k]:dict(tickets=parents[k]) for k in "CS"}
    monkeypatch.setattr(study.old.allocation,"forecast",lambda _:({"current":order},opts))
    plans, _ = study.refill.plans(parents,order,prefix)
    digest = forward.prior.digest
    hashes = {k:digest([study.refill.VERSION,229,k,plans[k]]) for k in study.refill.ARMS}
    day = rows[228]["抽せん日"]
    stamp = datetime.fromisoformat(day).replace(tzinfo=forward.prior.JST)
    earlier = dict(target=229,scheduled=day,recorded_at_jst=stamp.isoformat(),
                   hashes=hashes,prefix_digest=digest(prefix))

    def verify(record, data, issued):
        if len(data) < 229:
            return dict(status="WAIT_FOR_RESULT",scored=False)
        if not issued:
            raise ValueError("missing verified ledger")
        return dict(scored=True,results=study.refill.grade(plans,rows[228],parents))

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


@pytest.mark.parametrize("seed",[0,2,3,4,8,26,38,138,174,211])
def test_all_unordered_splits_and_frozen_three(history,seed):
    parents,order = sample(seed)
    original = deepcopy(parents)
    layouts,spaces = study.plans(parents,order,history)
    prev,_ = study.refill.plans(parents,order,history)
    assert parents == original and tuple(layouts) == study.ARMS and len(layouts) == 18
    assert all(layouts[k] == prev[k] for k in study.CONTROLS)
    for q in study.RATIOS:
        base = prev["alternate_"+q]
        ts = base["tickets"]
        free = [i for i,n in enumerate(base["edits"]) if n]
        s = spaces[q]
        if len(free)!=2 or not study.third.third(base):
            assert s is None and all(layouts[r+"_"+q]==base for r in study.RULES)
            continue
        i,j = free
        pool = set(ts[i]) | set(ts[j])
        assert len(pool) == 14 and s["pool"] == tuple(sorted(pool))
        unique = set()
        assert study.partition(s,s["picks"]["alternate"]) == ts
        for idx,subset in enumerate(combinations(sorted(pool)[1:],6)):
            t = study.partition(s,idx)
            assert all(t[k]==ts[k] for k in range(5) if k not in free)
            assert set(t[i]) | set(t[j]) == pool and not set(t[i])&set(t[j])
            assert len(set(t[i]) & set(ts[i])) >= 4
            unique.add(min(t[i],t[j]))
            assert min(t[i],t[j]) == (min(pool),)+subset
            assert int(s["moved"][idx]) == study.third.distance(dict(tickets=t),base)
            assert s["gap"][idx] == abs(sum(map(order.index,t[i]))-sum(map(order.index,t[j])))
        assert len(unique) == study.COUNT == comb(14,7)//2
        for rule in study.RULES:
            picked = layouts[rule+"_"+q]
            assert picked["tickets"] == study.partition(s,s["picks"][rule])
            assert picked["edits"] == tuple(len(set(t)-set(u)) for t,u in zip(picked["tickets"],base["original"]))
        for rule,index in (("top",slice(7)),("weave",slice(None,None,2))):
            wanted = tuple(sorted([n for n in order if n in pool][index]))
            assert wanted in layouts[rule+"_"+q]["tickets"]


def test_exact_support_scores_and_ties(history):
    parents,order = sample()
    _,spaces = study.plans(parents,order,history)
    counts = [Counter(pair for row in block for pair in combinations(sorted(study.old.nums(row["本数字"])),2))
              for block in [history[-104:-52],history[-52:]]]
    for s in spaces.values():
        choices = []
        for z in range(study.COUNT):
            tickets = study.partition(s,z)
            values = [sum(c[p] for j in (s["i"],s["j"]) for p in combinations(tickets[j],2)) for c in counts]
            assert values == [s["past"][z],s["recent"][z]]
            choices.append((min(values),sum(values),s["gap"][z],s["moved"][z],z))
        for k,cost in (("stable",lambda t:(-t[0],-t[1],t[3],t[4])),
                       ("joint",lambda t:(-t[1],t[3],t[4])),("even",lambda t:t[2:])):
            assert s["picks"][k]==min(choices,key=cost)[-1]


@pytest.mark.parametrize("n,good",[(0,0),(3,0),(4,0),(5,36),(6,176),(7,491)])
def test_conditional_five_count(history,n,good):
    parents,order = sample()
    layouts,spaces = study.plans(parents,order,history)
    s = spaces["c3s2"]
    outside = [k for k in order if k not in s["pool"]]
    frozen = [t for k,t in enumerate(s["base"]["tickets"]) if k not in (s["i"],s["j"])]
    mixed = [x for row in zip(*frozen) for x in row]
    main = list(s["pool"][:n])+mixed[:7-n]
    bonus = [x for x in outside if x not in main][:2]
    actual = {"本数字":" ".join(map(str,main)),"ボーナス数字":" ".join(map(str,bonus))}
    scores = study.grade(layouts,actual,parents)
    d = study.exhaust(s,"c3s2",231,actual,scores)
    assert d["counts"]["main_ge5"] == good and d["max_one"] == n
    if good:
        assert d["yen"] is None
    r = [{k:dict(draw=231,**v) for k,v in scores.items()}]
    b = study.bounds(r,[d],"c3s2")
    assert b["main_ge5"]["uniform"] == good/study.COUNT
    assert b["main_ge5"]["high"] == int(n>=5)
    with pytest.raises(ValueError):
        study.bounds(r,[d,d],"c3s2")


def test_zero_information_ties(history):
    p,rank = sample()
    controls,_ = study.refill.plans(p,rank,history)
    base = controls[study.REFERENCE]
    free = set().union(*(t for n,t in zip(base["edits"],base["tickets"]) if n))
    fixed = sorted(set(rank)-free)[:7]
    prefix = [dict(r,本数字=" ".join(map(str,fixed))) for r in history]
    s = study.space(base,rank,prefix)
    assert s["picks"]["stable"] == s["picks"]["joint"] == s["picks"]["alternate"]
    with pytest.raises(ValueError):
        study.partition(s,-1)


def test_history_and_missing_inputs(history):
    p,o = sample()
    layouts,spaces = study.plans(p,o,history)
    old = deepcopy(history)
    old[-105]["本数字"] = "1"
    old[-1]["ボーナス数字"] = "1"
    assert layouts==study.plans(p,o,old)[0]
    with pytest.raises(ValueError):
        study.plans(p,o[:-1],old)
    with pytest.raises(ValueError):
        study.plans(p,o,old[:103])
    with pytest.raises(ValueError):
        study.space(dict(layouts[study.REFERENCE],edits=(0,)*5),o,history)
    with pytest.raises(ValueError):
        study.grade({},history[-1],p)
    old[-1]["回別"] = "第10回"
    with pytest.raises(ValueError):
        study.plans(p,o,old)
    with pytest.raises(ValueError):
        study.summary([{}])
