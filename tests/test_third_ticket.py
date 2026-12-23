from copy import deepcopy
from datetime import datetime
from itertools import product
import json
from pathlib import Path
import random

import pytest

from audit_ledger import read_csv
from research import third_ticket_replay as study
from research import third_ticket_forward as forward


def sample(seed):
    order = list(range(1, 38))
    rng = random.Random(seed)
    def partition():
        values = rng.sample(order, 35)
        return [tuple(sorted(values[i:i+7])) for i in range(0, 35, 7)]
    return {"C": partition(), "S": partition()}, order


@pytest.mark.parametrize("seed", (0, 2, 3, 4, 8, 26, 38, 138, 174, 211))
def test_all_feasible_thirds_and_no_collateral_changes(seed):
    parents, order = sample(seed)
    original = deepcopy(parents)
    controls = study.dual.plans(parents, order)
    plans = study.plans(parents, order)
    assert parents == original and tuple(plans) == study.ARMS and len(plans) == 10
    assert plans == study.plans(dict(reversed(list(parents.items()))), order)
    for a in study.CONTROLS:
        assert plans[a] == controls[a]
    for q in study.RATIOS:
        base, fixed, any_pair, loose = [plans[s+"_"+q] for s in study.STEPS]
        original = base["original"]
        owners = [[i for i,t in enumerate(original) if n in t] for n in order]
        # Independent feasibility calculation. Enumerate even when anchors conflict.
        available = []
        for victims in product(*(v for v in owners if len(v) == 2)):
            lost = [victims.count(i) for i in range(5)]
            if lost.count(0) >= 3 and 0 in lost[:3] and 0 in lost[3:]:
                frozen = {k for k,d in zip(base["labels"],lost) if not d}
                available.append((set(base["anchors"]) <= frozen, max(lost)))
        peak = max(base["edits"])
        assert study.third(fixed) == any(same and cost <= peak for same, cost in available)
        assert study.third(any_pair) == any(cost <= peak for _,cost in available)
        assert study.third(loose) == any(cost <= max(peak,3) for _,cost in available)
        assert fixed["anchors"] == base["anchors"]
        if study.third(fixed):
            assert any_pair == fixed
        if study.third(any_pair):
            assert loose == any_pair
        for i, p in enumerate((fixed,any_pair,loose)):
            study.old.validate_portfolio(p["tickets"])
            assert p["labels"] == base["labels"] and p["original"] == original
            assert sum(p["edits"]) == sum(base["edits"])
            assert max(p["edits"]) <= (max(3,peak) if i == 2 else peak)
            assert set().union(*p["tickets"]) == set().union(*base["tickets"])
            assert all(len(set(x)-set(y)) == n for x,y,n in zip(original,p["tickets"],p["edits"]))
            assert p == base or study.third(p)
            if study.third(base) or base["fallback"]:
                assert p == base


@pytest.mark.parametrize("seed,first", [(26,0),(2,1),(4,2),(8,3),(138,None)])
def test_nested_selection_paths(seed, first):
    plans = study.plans(*sample(seed))
    statuses = [study.third(plans[s+"_c3s2"]) for s in study.STEPS]
    assert statuses == [first is not None and i >= first for i in range(4)]
    assert plans["pair_c3s2"]["fallback"] == (seed == 138)


@pytest.mark.parametrize("issue", ["overlap","invalid_order","incomplete"])
def test_validation(issue):
    parents, order = sample(2)
    if issue == "overlap":
        parents["C"][1] = parents["C"][0]
    elif issue == "invalid_order":
        order[0] = order[-1]
    else:
        del parents["S"]
    with pytest.raises(ValueError):
        study.plans(parents, order)


def test_discordance_and_unknown_prize():
    def score(n, amount):
        return dict.fromkeys(study.METRICS,n) | {"reference_yen":amount, "tickets":str(n)}
    wins = [score(1,1000)]*6
    losses = [score(0,0)]*6
    check = study.compare(wins, losses)
    assert check["any_prize"] == dict(gained=6, lost=0, delta=6, paired_p=0.03125)
    assert (check["delta_yen"],check["different"],check["drop_best"]) == (6000,6,5000)
    assert study.compare(wins,wins)["main_ge4"]["paired_p"] == 1
    assert study.compare([score(1,None)], [wins[0]])["delta_yen"] is None
    parents,order = sample(4)
    layout = study.plans(parents,order)
    ticket = layout[study.PRIMARY]["tickets"][0]
    actual = {"本数字":" ".join(map(str,ticket)),
              "ボーナス数字":" ".join(map(str,[x for x in order if x not in ticket][:2]))}
    scores = study.grade(layout, actual, parents)
    totals = study.summary([scores])[study.PRIMARY]
    assert totals["reference_yen"] is None and totals["grades"]["1等"]==1
    assert totals["vs_current"]["delta_yen"] is None
    with pytest.raises(ValueError):
        study.grade({},actual,parents)
    with pytest.raises(ValueError):
        study.summary([{}])


def test_no_lookahead_and_prefix_reproduction():
    rows = read_csv(Path("loto7.csv"))[:229]
    frame = study.old.rebuild(rows, check=True)[-1]
    before = study.replay([frame], rows)[0]
    orders, opts = study.old.allocation.forecast(rows[:-1])
    parents = {k:opts[study.old.PARENTS[k]]["tickets"] for k in "CS"}
    layouts = study.plans(parents,orders["current"])
    for key in ("本数字","ボーナス数字"):
        rows[-1][key] = rows[4][key]
    updated = study.old.rebuild(rows)[-1]
    after = study.replay([updated],rows)[0]
    assert frame == updated
    for a in study.ARMS:
        assert before[a]["tickets"] == after[a]["tickets"] == study.old.pack(layouts[a]["tickets"])
    with pytest.raises(ValueError):
        study.replay([dict(frame,draw=230)], rows)
    with pytest.raises(ValueError):
        study.replay([], rows)


def fixture(monkeypatch):
    rows = read_csv(Path("loto7.csv"))[:230]
    prefix = rows[:228]
    for obj in (study,forward.prior):
        monkeypatch.setattr(obj, "FIRST", 229)
    parents, order = sample(4)
    options = {study.old.PARENTS[k]: {"tickets":parents[k]} for k in "CS"}
    monkeypatch.setattr(study.old.allocation, "forecast", lambda _: ({"current":order}, options))
    plans = study.dual.plans(parents,order)
    hashes = {k:forward.prior.digest([study.dual.VERSION,229,k,plans[k]]) for k in study.dual.ARMS}
    day = rows[228]["抽せん日"]
    stamp = datetime.fromisoformat(day).replace(tzinfo=forward.prior.JST)
    earlier = dict(target=229, scheduled=day, recorded_at_jst=stamp.isoformat(),
                   hashes=hashes, prefix_digest=forward.prior.digest(prefix))
    def verify(record,history,issued):
        if len(history)<229:
            return dict(status="WAIT_FOR_RESULT",scored=False)
        if not issued:
            raise ValueError("missing verified ledger")
        return dict(scored=True, results=study.dual.grade(plans, rows[228], parents))
    monkeypatch.setattr(forward.previous,"grade",verify)
    _, proof = forward.selections(prefix, earlier)
    rec = dict(**forward.protocol(), **proof, earlier=earlier, target=229, scheduled=day,
               recorded_at_jst=stamp.isoformat())
    return json.loads(json.dumps(rec)),rows


def test_forward_count_only_completed(monkeypatch):
    rec,rows = fixture(monkeypatch)
    pending = forward.progress([rec],rows[:228],[])
    assert pending["pending"] == [229] and pending["scored"]==0 and pending["totals"] is None
    with pytest.raises(ValueError,match="ledger"):
        forward.grade(rec,rows,[])
    state = forward.progress([rec], rows, [True])
    assert state["scored"]==1 and state["missed"]==[230]
    assert state["totals"][study.PRIMARY]["n"]==1 and not state["complete"]
    with pytest.raises(ValueError,match="duplicate"):
        forward.progress([rec,rec], rows, [True])


@pytest.mark.parametrize("k,v", [("issued",True), ("target",230), ("reference","changed"), ("hashes",{}),
                                 ("code",{}), ("prefix_digest",""), ("earlier_digest",""),
                                 ("recorded_at_jst","2017-09-08T17:00:00+09:00")])
def test_no_altered_or_late_registrations(monkeypatch,k,v):
    rec,rows = fixture(monkeypatch)
    with pytest.raises(ValueError):
        forward.grade(dict(rec,**{k:v}),rows[:228],[])


def test_changed_history_or_control(monkeypatch):
    rec,rows = fixture(monkeypatch)
    wrong = deepcopy(rec)
    wrong["earlier"]["hashes"]["pair_c3s2"] = ""
    wrong["earlier_digest"] = forward.prior.digest(wrong["earlier"])
    with pytest.raises(ValueError, match="control"):
        forward.grade(wrong,rows,[])
    rows[228]["抽せん日"] = rows[227]["抽せん日"]
    with pytest.raises(ValueError, match="result"):
        forward.grade(rec,rows,[True])
    rows[4]["本数字"] = "changed"
    with pytest.raises(ValueError, match="history"):
        forward.grade(rec,rows[:228],[])
