from copy import deepcopy
from datetime import datetime
from itertools import combinations,product
import json
from pathlib import Path

import pytest

from audit_ledger import read_csv
from research import hybrid_replay as model
from research import hybrid_forward as future


def example():
    order = list(range(1,38))
    def split(values):
        return [tuple(sorted(values[i:i+7])) for i in range(0,35,7)]
    groups = dict(C=split(order),S=[tuple(order[i:35:5]) for i in range(5)],
                  F=split(order[1:]+order[:1]),G=split(order[2:]+order[:2]))
    return groups,order,dict(draw=229,through=228,balanced="current",adaptive="spread")


def test_valid_layouts_routing_and_reproducibility():
    parents,order,state = example()
    frozen = deepcopy(parents)
    layouts = model.plans(parents,order,state)
    assert tuple(layouts)==model.ARMS and len(layouts)==14
    assert layouts["balanced"]==layouts["current"] and layouts["adaptive"]==layouts["spread"]
    assert layouts["balanced_mix"]==layouts["c3s2"] and layouts["adaptive_mix"]==layouts["c2s3"]
    assert layouts==model.plans(dict(reversed(list(parents.items()))),order,state) and parents==frozen
    for name,plan in layouts.items():
        model.validate_portfolio(plan["tickets"])
        assert len(set(plan["original"]))==5
        assert sum(plan["edits"])==35-len(set().union(*plan["original"]))
        assert set().union(*plan["original"])<=set().union(*plan["tickets"])
        if name in ("c2s2f","c2s2g"):
            assert plan["original"][0] not in parents["C"]+parents["S"]
            assert plan["tickets"][0]==plan["original"][0]
        if name=="c3s2":
            assert plan["tickets"][:3]==plan["original"][:3]


@pytest.mark.parametrize("arm",model.MIXES)
def test_minimum_overlap_against_independent_enumeration(arm):
    parents,order,state = example()
    selected = model.plans(parents,order,state)[arm]
    choices = []
    for code,n in model.QUOTAS[arm]:
        pool = [t for t in parents[code] if code in "CS" or t not in parents["C"]+parents["S"]]
        choices.append(list(combinations(pool,n)))
    combos = [sum(v,()) for v in product(*choices)]
    assert len(combos)=={"c4s1":25,"c1s4":25,"c3s2":100,"c2s3":100,"c2s2f":500,"c2s2g":500}[arm]
    assert sum(selected["edits"])==min(35-len(set().union(*v)) for v in combos if len(set(v))==5)
    assert "".join(k[0] for k in selected["labels"])=="".join(c*n for c,n in model.QUOTAS[arm])


def test_repair_reserves_numbers_in_later_tickets():
    groups,order,_ = example()
    raw = dict(zip(("C1","C2","C3","S1","S2"),groups["C"],strict=True))
    raw["C2"] = (1,9,10,11,12,13,14)
    # Make the only available replacement number 8. Reserve 15..35 even if ranked ahead of 8.
    raw["C4"] = groups["C"][1]
    plan = model.repair("c3s2",tuple(raw)[:5],raw,list(reversed(order)))
    assert plan["edits"]==(0,1,0,0,0) and list(plan["tickets"])==groups["C"]
    groups["S"] = groups["C"]
    exact = model.plans(groups,order,dict(draw=229,through=228,balanced="spread",adaptive="spread"))
    assert not any(exact["c3s2"]["edits"]) and len(set(exact["c3s2"]["original"]))==5


def test_reject_bad_rank_missing_new_ticket_and_future_state():
    p,o,s = example()
    with pytest.raises(ValueError):
        model.plans(p,o[:-1],s)
    with pytest.raises(ValueError):
        model.plans(p,o,dict(s,through=229))
    with pytest.raises(ValueError,match="eligible"):
        model.plans(dict(p,F=p["C"]),o,s)
    with pytest.raises(ValueError):
        model.plans(dict(p,S=p["S"][:4]),o,s)


def test_bonus_and_unknown_payout_stay_separate():
    parents,order,state = example()
    choices = model.plans(parents,order,state)
    actual = {"本数字":"01 02 03 08 16 23 34","ボーナス数字":"04 37"}
    scores = {a:model.score(v,actual,parents) for a,v in choices.items()}
    c = scores["current"]
    assert c["raw_any_prize"]==c["any_prize"]==1 and c["best_grade"]=="6等"
    assert c["main_ge4"]==0 and c["reference_yen"] is c["raw_reference_yen"] is None
    total = model.summary([scores])["current"]
    assert total["capped_yen"] is total["vs_spread"]["delta_yen"] is None
    actual["6等当選金額"]="1,200円"
    assert model.score(choices["current"],actual,parents)["reference_yen"]==1200
    actual["ボーナス数字"]="09 37"
    assert model.score(choices["current"],actual,parents)["any_prize"]==0
    with pytest.raises(ValueError):
        model.summary([{"current":c}])


def test_no_target_leakage_replay_matches_prefix():
    rows = read_csv(Path("loto7.csv"))[:229]
    original = model.rebuild(rows,check=True)
    orders,options = model.allocation.forecast(rows[:228])
    assert original[-1]["order"]==orders["current"]
    for key,k in model.PARENTS.items():
        assert original[-1]["parents"][key]==options[k]["tickets"]
    states = model.check_history(original,rows)
    plans = model.replay(original,states,rows)[0]
    for field in ("本数字","ボーナス数字"):
        rows[228][field] = rows[1][field]
    assert original==model.rebuild(rows)
    assert states==model.check_history(original,rows)
    after = model.replay(original,states,rows)[0]
    assert all(plans[a]["tickets"]==after[a]["tickets"] for a in model.ARMS)


def test_forward_guard_and_paired_totals(monkeypatch):
    monkeypatch.setattr(model,"FIRST",229)
    monkeypatch.setattr(future.prior,"FIRST",229)
    rows = read_csv(Path("loto7.csv"))[:230]
    prev = future.previous
    prefix,actual = rows[:228],rows[228]
    stamp = datetime.fromisoformat(actual["抽せん日"]).replace(tzinfo=future.prior.JST)
    p,o,s = example()
    groups = {"current":p["C"],"spread":p["S"]}
    options = {k:dict(tickets=p[c]) for c,k in model.PARENTS.items()}
    hashes = {k:future.prior.digest([model.allocation.VERSION,229,k,v]) for k,v in options.items()}
    earlier = dict(target=229,scheduled=actual["抽せん日"],recorded_at_jst=stamp.isoformat(),
                   earlier=dict(hashes=hashes),state_digest="expected")
    monkeypatch.setattr(model.allocation,"forecast",lambda x:({"current":o},options))
    monkeypatch.setattr(prev,"selections",lambda x,y:((s,groups),{"state_digest":"expected"}))

    def verify_prior(record,history,issued):
        if len(history)<229:
            return dict(target=229,status="WAIT_FOR_RESULT",scored=False)
        if not issued:
            raise ValueError("no verified ledger")
        return dict(choices=dict(s,current="current",spread="spread"),scored=True,
                    scores=model.timing.evaluate_pair(groups,actual))

    monkeypatch.setattr(prev,"grade",verify_prior)
    _,proof = future.selections(prefix,earlier)
    rec = dict(**future.protocol(),**proof,target=229,scheduled=actual["抽せん日"],
               recorded_at_jst=stamp.isoformat(),earlier=earlier)
    assert future.progress([rec],prefix,[])["pending"]==[229]
    with pytest.raises(ValueError,match="ledger"):
        future.grade(rec,rows,[])
    completed = future.progress([json.loads(json.dumps(rec))],rows,[True])
    assert completed["scored"]==1 and completed["missed"]==[230]
    assert completed["totals"]["c3s2"]["n"]==1
    with pytest.raises(ValueError,match="duplicate"):
        future.progress([rec,rec],prefix,[])
    for k,v in (("issued",True),("target",230),("prefix_digest",""),("earlier_digest",""),
                ("hashes",{}),("code",{}),("state_digest",""),("recorded_at_jst",stamp.replace(hour=17).isoformat())):
        with pytest.raises(ValueError):
            future.grade(dict(rec,**{k:v}),prefix,[])
    with pytest.raises(ValueError,match="stage 10"):
        future.selections(prefix,dict(earlier,state_digest="changed"))
    with pytest.raises(ValueError,match="stage 9"):
        future.selections(prefix,dict(earlier,earlier={"hashes":dict(hashes,current_fixed_four="changed")}))


def test_earlier_program_chain_through_stage3():
    layers = [future.previous]
    for _ in range(6):
        layers.append(layers[-1].previous)
    record = dict(code_sha256=future.prior.code_identity())
    for j in reversed(range(7)):
        module = layers[j]
        code = module.protocol()["code"] if j<5 else module.identity()
        record = dict(code=code,earlier=record)
    assert future.earlier_code_matches(record)
    for depth in range(8):
        broken = deepcopy(record)
        layer = broken
        for _ in range(depth):
            layer = layer["earlier"]
        layer["code" if depth<7 else "code_sha256"] = {}
        assert not future.earlier_code_matches(broken)
