from copy import deepcopy
from datetime import date,datetime,timedelta
import json
from pathlib import Path

import pytest

from audit_ledger import read_csv
from research import switch_replay as model
from research import switch_forward as future


def example(n=240):
    def entry(win):
        return dict(any_prize=int(win),main_ge4=0,main_ge5=0,main_ge6=0,winning_tickets=int(win),
                    reference_yen=1000*int(win),ticket_grades="6等" if win else "はずれ")
    return [dict(draw=model.WARMUP+1+j,date=(date(2020,1,1)+timedelta(days=j)).isoformat(),
                 current=entry(False),spread=entry(True)) for j in range(n)]


def test_common_start_and_conservative_ties():
    history = example(105)
    s = model.replay(history)[0]
    assert (s["from_draw"],s["through"],s["draw"])==(125,228,229)
    assert (s["d26"],s["d52"],s["d104"],s["older52"])==(26,52,104,52)
    assert s["balanced"]=="spread" and s["adaptive"]=="current"
    for r in history:
        r["spread"]=deepcopy(r["current"])
    s = model.replay(history)[0]
    assert all(s[a]=="current" for a in model.ARMS if a!="spread")
    assert model.replay(history[:104],include_next=True)[0]==s
    with pytest.raises(ValueError):
        model.replay(history[:104])


def test_future_outcomes_cannot_change_decisions():
    history = example(300)
    states = model.replay(history)
    pivot = 235
    changed = deepcopy(history)
    for r in changed[pivot:]:
        r["current"],r["spread"] = r["spread"],r["current"]
    assert model.replay(changed)[:pivot-104+1]==states[:pivot-104+1]
    assert model.replay(history[:pivot],include_next=True)[-1]==states[pivot-104]
    assert model.replay(changed)[-1]["w26"]!=states[-1]["w26"]


def test_guard_rejects_one_hot_half_or_a_lost_upper_prize():
    h = example(105)
    for r in h[:52]:
        r["spread"]=deepcopy(r["current"])
    first = model.replay(h)[0]
    assert first["agree"]=="spread" and first["balanced"]=="current" and first["blocked_by"]=="older52"
    h = example(105)
    h[0]["current"].update(any_prize=1,main_ge4=1,main_ge5=1)
    first = model.replay(h)[0]
    assert first["agree"]=="spread" and first["blocked_by"]=="four five"
    h[1]["spread"]["main_ge4"]=1
    assert model.replay(h)[0]["blocked_by"]=="five"


def test_reviews_hold_the_previously_selected_side():
    h = example(136)
    for r in h[92:]:
        r["current"],r["spread"] = r["spread"],r["current"]
    states = model.replay(h)
    assert states[0]["agree"]=="spread" and states[1]["agree"]=="current"
    for k in (4,13):
        name = f"step{k}"
        assert all(s[name]=="spread" for s in states[:k])
        assert states[k][name]=="current"
        assert all(s[name]==states[i-i%k]["agree"] for i,s in enumerate(states))


def test_adaptive_uses_previous_completed_trials_and_not_a_future_winner():
    h = example(290)
    states = model.replay(h)
    assert all(s["adaptive"]=="current" for s in states[:104])
    assert [j for j,s in enumerate(states) if s["refit"]]==[104,130,156,182]
    assert all(s["adaptive_policy"]=="spread" for s in states[104:])
    h[205]["current"].update(any_prize=1,main_ge4=1,main_ge5=1)
    assert model.replay(h)[104]["adaptive_policy"]=="current"
    with pytest.raises(ValueError):
        model.select_adaptive(h[105:209],states[:104])


def test_input_guards_and_amounts(tmp_path):
    h = example()
    for broken in (h[1:],h[:105]+h[104:]):
        with pytest.raises(ValueError):
            model.replay(broken)
    invalid=deepcopy(h)
    invalid[0]["current"]["main_ge5"]=1
    with pytest.raises(ValueError):
        model.replay(invalid)
    states=model.replay(h)
    states[5]["balanced"]="current"
    with pytest.raises(ValueError):
        model.summarize(h,states,"demo")
    h[104]["spread"]["reference_yen"]=None
    s = model.save(h,"demo",tmp_path/"out")
    first = s["sections"]["all"]["totals"]["spread"]
    assert first["reference_yen"] is None and first["vs_current"]["drop_min"] is None
    assert first["vs_current"]["any_prize"]["gained"]==136 and first["switches"]==0
    with pytest.raises(FileExistsError):
        model.save(h,"demo",tmp_path/"out")


def test_summary_pairs_and_single_draw_sensitivity():
    h=example(107)
    spread=[r["spread"] for r in h[-3:]]
    current=[r["current"] for r in h[-3:]]
    spread[0]["reference_yen"]=50000
    choice=[spread[0],current[1],spread[2]]
    t=model.summary(choice,current,spread,["spread","current","spread"])
    assert t["switches"]==2 and t["spread"]==2 and t["reference_yen"]==51000
    assert t["capped_yen"]==11000 and t["vs_current"]["drop_min"]==1000
    assert t["vs_spread"]["any_prize"]["lost"]==1
    with pytest.raises(ValueError):
        model.summary(choice,current,spread,["current"])


def test_parents_equal_stage9_before_outcomes():
    rows = read_csv(Path("loto7.csv"))[:127]
    h=model.rebuild(rows,check=True)
    for idx,r in enumerate(h,124):
        _,plans=model.previous.forecast(rows[:idx])
        for side,key in model.PARENTS.items():
            assert r[side]["tickets"]==model.pack(plans[key]["tickets"])
    changed = deepcopy(rows)
    for k in ("本数字","ボーナス数字"):
        changed[124][k]=rows[1][k]
    after = model.rebuild(changed)
    assert all(h[0][side]["tickets"]==after[0][side]["tickets"] for side in model.PARENTS)


def test_forward_requires_stage9_and_valid_commitments(monkeypatch):
    # Isolate the new layer. Stage 9 has its own end-to-end ledger tests.
    earlier=future.previous
    monkeypatch.setattr(model,"FIRST",229)
    monkeypatch.setattr(future.prior,"FIRST",229)
    raw=read_csv(Path("loto7.csv"))[:230]
    prefix,actual=raw[:228],raw[228]
    day=datetime.fromisoformat(actual["抽せん日"]).replace(tzinfo=future.prior.JST)
    _,parents=model.previous.forecast(prefix)
    state,groups=model.forecast(prefix)
    assert state["through"]==228 and state["draw"]==229
    assert all(groups[k]==parents[a]["tickets"] for k,a in model.PARENTS.items())
    monkeypatch.setattr(model,"forecast",lambda p:(state,groups))
    monkeypatch.setattr(model.previous,"forecast",lambda p:({},parents))
    hashes={k:future.prior.digest([model.previous.VERSION,229,k,v]) for k,v in parents.items()}
    baseline=dict(target=229,scheduled=actual["抽せん日"],recorded_at_jst=day.isoformat(),hashes=hashes)
    def prior_grade(record,rows,issued):
        if len(rows)<229:
            return dict(target=229,status="WAIT_FOR_RESULT",scored=False)
        if not issued:
            raise ValueError("no verified ledger")
        scores={k:model.previous.score(k,v,actual) for k,v in parents.items()}
        return dict(target=229,scored=True,results=scores)
    monkeypatch.setattr(earlier,"grade",prior_grade)
    _,proof=future.selections(prefix,baseline)
    record=dict(**future.protocol(),**proof,earlier=baseline,target=229,scheduled=actual["抽せん日"],
                recorded_at_jst=day.isoformat())
    wait=future.progress([record],prefix,[])
    assert wait["pending"]==[229] and wait["totals"] is None
    with pytest.raises(ValueError,match="ledger"):
        future.grade(record,raw,[])
    done=future.progress([json.loads(json.dumps(record))],raw,[True])
    assert done["scored"]==1 and done["missed"]==[230] and not done["complete"]
    assert done["totals"]["balanced"]["spread"]==int(state["balanced"]=="spread")
    with pytest.raises(ValueError,match="duplicate"):
        future.progress([record,record],prefix,[])
    for k,v in (("hashes",{}),("code",{}),("issued",True),("primary","other"),
                ("earlier_digest",""),("prefix_digest",""),("state_digest",""),
                ("recorded_at_jst",day.replace(hour=17).isoformat())):
        with pytest.raises(ValueError):
            future.grade(dict(record,**{k:v}),prefix,[])
    with pytest.raises(ValueError,match="stage 9"):
        future.selections(prefix,dict(baseline,hashes=dict(hashes,current_tail_spread="wrong")))
