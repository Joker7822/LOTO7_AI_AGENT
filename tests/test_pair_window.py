"""Stage 16 regression tests. No network or actual forecast publication."""
from collections import Counter
from copy import deepcopy
from datetime import datetime
from itertools import combinations
import json
from pathlib import Path
import random

import pytest

from audit_ledger import read_csv
from research import pair_window_replay as study
from research import pair_window_forward as forward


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
    assert p["history"] == [study.START,study.END] and tuple(p["windows"]) == study.WINDOWS
    assert p["omitted_draw"] == study.OMIT and tuple(p["ratios"]) == study.RATIOS
    assert tuple(p["metrics"]) == study.METRICS and study.TESTS == 40
    path = tmp_path/"bad.json"
    path.write_text("{}")
    monkeypatch.setattr(study,"SPEC",path)
    with pytest.raises(ValueError, match="drift"):
        study.protocol()


def test_no_target_lookahead(history):
    rows = deepcopy(history[:229])
    frame = study.old.rebuild(rows,check=True)[-1]
    results, _, trace = study.replay([frame], rows)
    ranks, choices = study.old.allocation.forecast(rows[:-1])
    parents = {c:choices[study.old.PARENTS[c]]["tickets"] for c in "CS"}
    layouts, _, _ = study.plans(parents,ranks["current"],rows[:-1])
    for k in ("本数字","ボーナス数字","5等当選金額"):
        rows[-1][k] = rows[8][k]
    after = study.old.rebuild(rows)[-1]
    assert frame == after
    revised, _, updated_trace = study.replay([after],rows)
    assert trace == updated_trace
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
    plans, _ = study.prior.plans(parents,order,prefix)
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
        return dict(scored=True,results=study.prior.grade(plans,rows[228],parents))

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
def test_unswapped_and_stage15_controls(history,seed):
    parents,order = sample(seed)
    saved = deepcopy(parents)
    result,none,trace = study.plans(parents,order,history)
    previous,spaces = study.prior.plans(parents,order,history)
    assert parents==saved and tuple(result)==study.ARMS and none is None
    assert all(result[k]==previous[v] for k,v in study.CONTROLS.items())
    for q,s in spaces.items():
        base = previous["alternate_"+q]
        for w in study.WINDOWS:
            key = f"w{w}_{q}"
            if s is None:
                assert key not in trace and result[key]==base
                continue
            row=trace[key]
            assert row["start"]==len(history)-w+1 and row["through"]==len(history)
            assert row["split"]==row["omitted_split"] and not row["includes_307"]
            tickets=result[key]["tickets"]
            assert study.prior.partition(s,row["split"]-1)==tickets
            assert len(set().union(*tickets))==35 and set().union(*tickets)==set().union(*base["tickets"])
            assert sum(t==u for t,u in zip(tickets,base["tickets"]))>=3


@pytest.mark.parametrize("end",[306,307,358,359,410,411,462,463])
def test_replacement_boundary(end):
    prefix = read_csv(Path("loto7.csv"))[:end]
    parents,order = sample()
    result,removed,trace = study.plans(parents,order,prefix,sensitivity=True)
    assert trace
    for arm,t in trace.items():
        w=t["window"]
        assert bool(t["includes_307"]) == (307<=end<=306+w)
        if not t["includes_307"]:
            assert result[arm]==removed[arm]
        for group,rows,col in ((result,prefix,"score"),
                               (removed,[r for r in prefix if r["回別"]!="第307回"],"omitted_score")):
            times=[set(map(int,x["本数字"].split())) for x in rows[-w:]]
            edited=[i for i,n in enumerate(result["alternate_"+t["ratio"]]["edits"]) if n]
            count=0
            for k in edited:
                for pair in combinations(group[arm]["tickets"][k],2):
                    count+=sum(set(pair)<=hits for hits in times)
            assert count==t[col]


def test_all_1716_objectives_without_using_score_matrix(history):
    parents,order=sample()
    _,_,trace=study.plans(parents,order,history)
    _,spaces=study.prior.plans(parents,order,history)
    for q,s in spaces.items():
        for w in study.WINDOWS:
            counts=Counter(p for r in history[-w:] for p in combinations(sorted(study.old.nums(r["本数字"])),2))
            candidates=[]
            for z in range(study.prior.COUNT):
                t=study.prior.partition(s,z)
                pairs=[p for i in (s["i"],s["j"]) for p in combinations(t[i],2)]
                candidates.append((-sum(counts[p] for p in pairs),s["moved"][z],z+1))
            best=min(candidates)
            t=trace[f"w{w}_{q}"]
            assert (-t["score"],t["moved"],t["split"])==best
            assert t["tied"]==sum(x[0]==best[0] for x in candidates)


def fake(draw,win=False):
    return dict(draw=draw,any_prize=int(win),main_ge4=int(win),main_ge5=int(win),
                main_ge6=0,eligible=1,changed=0,moved=0,winning_tickets=int(win),
                ticket_grades="4等" if win else "はずれ",tickets=str(win),reference_yen=1000*int(win))


def test_block_selection_uses_prior_block_and_fixed_boundaries():
    rows=[{k:fake(d) for k in study.ARMS} for d in range(229,709)]
    assert study.winner(rows,"c3s2")==104
    rows[307-229]["w156_c3s2"]=fake(307,True)
    rows[349-229]["w52_c3s2"]=fake(349,True)
    folds=study.block_audit(rows,"c3s2")
    assert [f["selected"] for f in folds["folds"]]==[156,52,104]
    assert folds["totals"]["lagged"]["n"]==360 and folds["totals"]["lagged"]["main_ge5"]==0
    assert folds["totals"]["retrospective"]["main_ge5"]==1
    excluded=study.block_audit([r for r in rows if r[study.PRIMARY]["draw"]!=307],"c3s2")
    assert excluded["folds"][0]["training_n"]==119 and excluded["folds"][0]["selected"]==104
    assert all(f["train_end"]+1==f["start"] for f in excluded["folds"])


def test_matched_and_missing_cash():
    seq=[fake(i,True) for i in range(10)]
    alt=[fake(i) for i in range(10)]
    c=study.compare(seq,alt,test=True)
    assert c["main_ge5"]["paired_p"]==2/1024 and c["main_ge5"]["adjusted"]==80/1024
    assert c["main_ge6"]["paired_p"]==1 and c["drop_best"]==9000
    seq[0]["reference_yen"]=None
    assert study.compare(seq,alt)["delta_yen"] is None and study.totals(seq)["reference_yen"] is None
    with pytest.raises(ValueError):
        study.compare(seq,list(reversed(alt)))
    with pytest.raises(ValueError):
        study.compare(seq,alt[:-1])


def test_invalid_or_outside_history(history):
    p,o=sample()
    rows=deepcopy(history)
    _,spaces=study.prior.plans(p,o,rows)
    pool=spaces["c3s2"]["pool"]
    m=study.contributions(pool,rows)
    rows[-158]["本数字"]="bad"
    rows[-1]["ボーナス数字"]="bad"
    assert (m==study.contributions(pool,rows)).all()
    with pytest.raises(ValueError):
        study.contributions(pool,history[:156])
    rows[-1]["回別"]="第1回"
    with pytest.raises(ValueError):
        study.contributions(pool,rows)
    with pytest.raises(ValueError):
        study.grade({},history[-1],p)
    with pytest.raises(ValueError):
        study.winner([],"c3s2")
