"""Matched-control tests. Future outcomes here are synthetic, never issued."""
from copy import deepcopy
from hashlib import sha256
from math import comb
import random

import pytest

from research import block_freeze_forward as f
from research import block_freeze_replay as s

Q, ARM = "c3s2", "auto_c3s2"
A, B, C = s.base.candidates(Q)[:3]


def sample(n, name, hit=0):
    return dict(draw=n, date=str(n), tickets=f"{n}-{name}", selected=name, any_prize=hit,
                main_ge4=hit, main_ge5=hit, main_ge6=0, reference_yen=100*hit)


def history():
    return [{k:sample(n,k) for k in [A,B,C,"current"]} for n in range(229,709)]


def calendar(j=0, names=(A,B,C)):
    return {(n,Q):dict(start=n, train_start=n-120, train_end=n-1, ratio=Q, auto=k, robust=A)
            for n,k in zip(range(349+j,709,120),names,strict=True)}


def controls():
    return {k:dict.fromkeys(s.METRICS,0) for k in ("current","hold")}


def test_protocol_and_checksum(monkeypatch, tmp_path):
    spec = s.protocol()
    assert spec["version"] == s.VERSION and s.TESTS == 1920
    assert spec["history"] == [s.START,s.END] and spec["common"] == [468,708]
    assert spec["primary"] == [ARM,"main_ge5"] and spec["secondary"] == ["auto_c2s3","main_ge4"]
    assert spec["block"] == s.BLOCK and tuple(spec["metrics"]) == s.METRICS
    assert not spec["production_promotion"] and spec["research_only"]
    bad = tmp_path/"bad"
    bad.write_text("{}")
    monkeypatch.setattr(s,"SPEC",bad)
    with pytest.raises(ValueError,match="drift"):
        s.protocol()


@pytest.mark.parametrize("field",["calendar","selections"])
def test_stage21_snapshots_pinned(monkeypatch, field):
    rows = [{"start":1,"ratio":"test","value":"1,2"}]
    expected = sha256('start,ratio,value\r\n1,test,"1,2"\r\n'.encode("utf-8-sig")).hexdigest()
    assert s.table_hash(rows) == expected
    monkeypatch.setattr(s,"protocol",lambda:dict(parent_calendar_sha256=expected,parent_selections_sha256=expected))
    tables = {"calendar.csv":deepcopy(rows),"selections.csv":deepcopy(rows)}
    monkeypatch.setattr(s.prior,"replay",lambda _:({},tables))
    assert s.locked_calendar([])[1,"test"] == rows[0]
    tables[field+".csv"][0]["start"] = 2
    with pytest.raises(ValueError,match=field):
        s.locked_calendar([])


def test_all_boundaries_and_daily_updates():
    h = history()
    for j in s.OFFSETS:
        p = s.path(calendar(j),ARM,j)
        a,b,c,rows = s.evaluate(h,p)
        assert p["eligible"] == 240-j and p["switches"] == 2
        assert len({x["tickets"] for x in a}) == 241
        assert [r["step"] for r in rows] == [0]*(1+j)+[1]*120+[2]*(120-j)
        assert all(r["frozen"] == A and r["draw"] == n for n,r in zip(s.DRAWS,rows,strict=True))
        assert [x["selected"] for x in b] == [A]*(j+1)+[B]*(240-j)
        assert [x["selected"] for x in c] == [A]*(j+1)+[B]*120+[C]*(120-j)
        assert sum(x["different"] for x in rows) == p["eligible"]
        assert s.path(calendar(j),"robust_c3s2",j)["switches"] == 0


@pytest.mark.parametrize("arm,j",[(ARM,-1),(ARM,120),(ARM,False),(ARM,1.0),("auto_unknown",0),("current",1)])
def test_bad_keys(arm,j):
    with pytest.raises(ValueError):
        s.path({},arm,j)


@pytest.mark.parametrize("attr,value",[("ratio","c2s3"),("start",350),("train_start",230),
                                       ("train_end",349),("auto","w104_c2s3")])
def test_unmatched_calendar(attr,value):
    plans = calendar()
    plans[349,Q][attr] = value
    with pytest.raises(ValueError):
        s.path(plans,ARM,0)


def test_method_changes_are_not_layout_changes():
    p = s.path(calendar(names=(A,B,A)),ARM,0)
    h = history()
    for r in h:
        r[B] = dict(r[A])
    seqs = s.evaluate(h,p)
    r = s.compare(p,seqs,"main_ge5",controls())
    assert (r["switches"],r["method_days"],r["different"]) == (2,120,0)
    assert r["delta"] == r["effect1"] == r["effect2"] == 0
    h[300][B]["main_ge5"] = 1
    with pytest.raises(ValueError,match="outcome"):
        s.evaluate(h,p)


def test_cancellation_and_restoring_initial_policy():
    p = s.path(calendar(names=(A,B,A)),ARM,0)
    h = history()
    for n in [469,588,589,708]:
        h[n-229][B] = sample(n,B,1)
    seqs = s.evaluate(h,p)
    r = s.compare(p,seqs,"main_ge5",controls())
    assert (r["effect1"],r["effect2"],r["delta"]) == (4,-2,2)
    assert r["gain_draws"] == "469 588"
    assert (r["first"],r["last"],r["without_best"]) == (1,1,1)
    seqs[1][0] = sample(469,A)
    with pytest.raises(ValueError,match="one-change"):
        s.compare(p,seqs,"main_ge5",controls())


@pytest.mark.parametrize("offset",[0,1,31,67,118,119])
def test_three_paths_and_independent_paired_recount(offset):
    rng = random.Random(25+offset)
    p = s.path(calendar(offset),ARM,offset)
    h = [{k:sample(n,k,rng.randrange(2)) for k in (A,B,C,"current")} for n in range(229,709)]
    seqs = s.evaluate(h,p)
    cs = controls()
    for k in s.METRICS:
        cs["current"][k] = 76
        cs["hold"][k] = 112
        r = s.compare(p,seqs,k,cs)
        def score(n,limit):
            step = (n>=469+offset)+(n>=589+offset)
            return h[n-229][(A,B,C)[min(step,limit)]][k]
        scores = [sum(score(n,l) for n in s.DRAWS) for l in range(3)]
        d = [score(n,2)-score(n,0) for n in s.DRAWS]
        assert [r["reference"],r["once"],r["total"]] == scores
        assert (r["effect1"],r["effect2"]) == (scores[1]-scores[0],scores[2]-scores[1])
        assert r["initial_vs_current"]+sum(d) == r["rolling_vs_current"] == scores[2]-76
        assert r["initial_vs_hold"]+sum(d) == r["rolling_vs_hold"] == scores[2]-112
        assert r["first"] == sum(d[:120]) and r["last"] == sum(d[120:])
        assert r["without_best"] == sum(d)-max(0,max(d))
        if k == "reference_yen":
            assert r["paired_p"] is r["adjusted"] is None
        else:
            t = sum(x!=0 for x in d)
            v = sum(comb(t,i) for i in range(t+1) if abs(t-2*i)>=abs(sum(d)))/2**t
            assert r["paired_p"] == v and r["adjusted"] == min(1.,v*1920)


@pytest.mark.parametrize("key,bad",[("draw",400),("date","bad"),("reference_yen",-1),
                                     ("main_ge4",True),("any_prize",2),("main_ge5",None)])
def test_daily_data_guard(key,bad):
    h = history()
    h[-1][A][key] = bad
    with pytest.raises(ValueError):
        s.evaluate(h,s.path(calendar(),ARM,0))


def test_paired_baseline_varies_with_offset():
    p = s.path(calendar(),ARM,0)
    x = s.compare(p,s.evaluate(history(),p),"main_ge4",controls())
    rows = [dict(x,offset=j,reference=j%4,total=j%4+1,delta=1) for j in s.OFFSETS]
    report = s.summary(rows)
    assert report["reference"]["median"] == 1.5 and report["delta"]["positive"] == 120
    for bad in (rows[:-1],rows[::-1],rows[:-1]+[dict(rows[-1],current=1)]):
        with pytest.raises(ValueError):
            s.summary(bad)


def test_forward_registration_scope_and_parent(tmp_path):
    spec = f.protocol()
    assert spec["target"] == 709 and not spec["issued"] and spec["research_only"]
    assert not spec["production_promotion"]
    with pytest.raises(ValueError,match="stage 21"):
        f.links([],{"choices":[]})
    target = tmp_path/"block_freeze_709.json"
    target.write_text("keep")
    with pytest.raises(FileExistsError):
        f.commit(tmp_path,None,None)
    assert target.read_text() == "keep"


@pytest.fixture
def fixture(monkeypatch):
    pair = dict(offset=0,arm=ARM,frozen=A,rolling=B,start=349,binding="mock")
    monkeypatch.setattr(f,"links",lambda *args:[dict(pair)])
    p = dict(scheduled="2026-12-25",recorded_at_jst="2026-12-23T20:00:00+09:00",
             earlier=dict(earlier=dict(earlier={},hashes={"key":"mock"})))
    reg = dict(**f.protocol(),scheduled=p["scheduled"],recorded_at_jst="2026-12-23T21:00:00+09:00",
               earlier=p,pairs=[pair])
    def prior(parent,rows,issued,history):
        if len(rows)==708:
            return dict(status="WAIT_FOR_RESULT",scored=0)
        if not issued:
            raise ValueError("ledger")
        return dict(scored=1,results=[dict(sample(709,B,1),method=B,arm=ARM,offset=0)])
    monkeypatch.setattr(f.previous,"grade",prior)
    monkeypatch.setattr(f.direct,"selections",lambda *args:({},dict(hashes={"key":"mock"})))
    monkeypatch.setattr(f.direct.study,"grade",lambda *args:{A:sample(709,A),B:sample(709,B,1)})
    return reg,[{} for _ in range(708)]


@pytest.mark.parametrize("k,v",[("pairs",[]),("code",{}),("production_promotion",True),
                                 ("target",710),("issued",True),("scheduled","2026-12-24"),
                                 ("recorded_at_jst","2026-12-25T17:00:00+09:00"),
                                 ("recorded_at_jst","2026-12-23T19:00:00+09:00"),
                                 ("parent_sha256","wrong")])
def test_invalid_record(fixture,k,v):
    reg,rows = fixture
    with pytest.raises(ValueError):
        f.grade(dict(reg,**{k:v}),rows,[],[])


def test_future_score_and_wait(fixture,monkeypatch):
    reg,rows = fixture
    assert f.grade(reg,rows,[],[])["status"] == "WAIT_FOR_RESULT"
    rows.append({"回別":"第709回","抽せん日":"2026-12-25"})
    with pytest.raises(ValueError,match="ledger"):
        f.grade(reg,rows,[],[])
    report = f.grade(reg,rows,[True],[])
    assert report["scored"] == 1 and not report["issued"]
    assert report["results"][0]["metrics"]["main_ge5"] == dict(frozen=0,rolling=1,delta=1)
    rows[-1]["回別"] = "第710回"
    with pytest.raises(ValueError,match="result"):
        f.grade(reg,rows,[True],[])
    rows[-1]["回別"] = "第709回"
    monkeypatch.setattr(f.direct.study,"grade",lambda *args:{A:sample(709,A),B:sample(709,B)})
    with pytest.raises(ValueError,match="stage 21 score"):
        f.grade(reg,rows,[True],[])
    reg["earlier"]["earlier"]["earlier"]["hashes"] = {}
    with pytest.raises(ValueError,match="stage 19 binding"):
        f.grade(reg,rows,[True],[])
