"""Tests for frozen 120-draw choices. Forward fixtures do not issue any predictions."""
from copy import deepcopy
from pathlib import Path
import random

import pytest

from audit_ledger import read_csv
from research import block_choice_replay as s
from research import block_choice_forward as f


Q = "c3s2"
HOLD, GAIN, RANK = s.candidates(Q)[:3]


def item(n, hit=0, ticket="base"):
    return dict(draw=n, date=str(n), tickets=ticket, any_prize=int(hit > 0), main_ge4=int(hit >= 4),
                main_ge5=int(hit >= 5), main_ge6=int(hit >= 6), ticket_grades="はずれ|"*4+"はずれ",
                reference_yen=0, winning_tickets=int(hit > 0), selected="sample")


def block(n=229, size=120):
    names = ["current", *(a for q in s.RATIOS for a in s.candidates(q))]
    return [{a: item(i) for a in names} for i in range(n, n+size)]


def test_protocol_and_order(monkeypatch, tmp_path):
    v = s.protocol()
    assert v["version"] == s.VERSION and (v["primary"], v["reference"]) == (s.PRIMARY, s.REFERENCE)
    assert v["history"] == [s.START,s.END] and v["forward"] == [s.FIRST,s.LAST]
    assert v["next_lock"] == [s.FIRST, s.FIRST+s.BLOCK-1] and v["block"] == s.BLOCK
    assert tuple(v["ratios"]) == s.RATIOS and tuple(v["metrics"]) == s.METRICS
    assert len(set(s.candidates(Q))) == 14 and len(s.ARMS) == 4 and s.TESTS == 48
    assert not v["production_promotion"] and v["research_only"]
    bad = tmp_path/"spec"
    bad.write_text("{}")
    monkeypatch.setattr(s,"SPEC",bad)
    with pytest.raises(ValueError, match="drift"):
        s.protocol()


@pytest.mark.parametrize("left,right,winner", [
    ((1,1,1,119),(0,120,120,0),GAIN), ((1,2,3,4),(1,3,3,5),RANK),
    ((2,4,4,2),(2,4,5,90),RANK), ((1,1,2,11),(1,1,2,12),GAIN),
    ((1,1,2,11),(1,1,2,11),GAIN), ((0,0,0,0),(0,0,0,0),HOLD)])
def test_ranking_priority_and_stable_tie_order(left, right, winner):
    scores = {RANK:right, GAIN:left, HOLD:(0,0,0,0)}
    assert s.ranking(scores,(HOLD,GAIN,RANK))[0] == winner


def test_single_rare_event_reverses_robust_choice():
    train = block()
    train[37][GAIN] = item(266,5,"other")
    choice = s.choose(train,Q,349)
    assert (choice["auto"],choice["robust"],choice["influential"]) == (GAIN,HOLD,[266])
    assert choice["omissions"][37] == dict(omitted=266, winner=HOLD, changed=1)
    train[0][GAIN] = item(229,5,"other")
    choice = s.choose(train,Q,349)
    assert choice["robust"] == GAIN and choice["influential"] == []


@pytest.mark.parametrize("seed", [1, 3, 19, 57])
def test_all_omissions_against_independent_recount(seed):
    rng = random.Random(seed)
    train = block()
    names = s.candidates(Q)
    for r in train:
        for a in names:
            r[a] = item(r[a]["draw"],rng.choice([0,0,0,3,4,5,6]),rng.choice(["t1","t2"]))
    def winner(seq):
        return max(names, key=lambda a: (
            sum(r[a]["main_ge5"] for r in seq), sum(r[a]["main_ge4"] for r in seq),
            sum(r[a]["any_prize"] for r in seq), sum(r[a]["tickets"] == r[HOLD]["tickets"] for r in seq)))
    x = s.choose(train,Q,349)
    assert x["auto"] == winner(train)
    assert [z["winner"] for z in x["omissions"]] == [winner(train[:i]+train[i+1:]) for i in range(120)]


@pytest.mark.parametrize("n,count,target", [(228,120,349),(230,120,349),(229,119,349),(229,121,349),
                                            (229,120,350),(229,120,469),(709,120,829)])
def test_incorrect_training_boundaries(n, count, target):
    with pytest.raises(ValueError):
        s.choose(block(n,count),Q,target)


@pytest.mark.parametrize("kind", ["missing", "time", "nested", "nonbinary", "duplicate"])
def test_bad_input(kind):
    rows = block()
    if kind == "missing":
        del rows[10][RANK]
    if kind == "time":
        rows[119][RANK]["draw"] = 349
    if kind == "nested":
        rows[3][HOLD]["main_ge5"] = 1
    if kind == "nonbinary":
        rows[3][HOLD]["any_prize"] = 2
    if kind == "duplicate":
        rows[64] = rows[63]
    with pytest.raises(ValueError):
        s.choose(rows,Q,349)


def test_cannot_look_at_future_winner_or_money():
    h = block(size=480)
    before = deepcopy(h)
    p,sections,pooled = s.replay(h)
    assert before == h
    assert [r["current"]["draw"] for r in pooled] == list(range(349,709))
    assert list(sections) == ["349","469","589","all"]
    assert all(v["n"] == 360 for v in sections["all"].values())
    for i in range(120,240):
        h[i][GAIN] = item(229+i,5,"new")
        h[i][GAIN]["reference_yen"] = 9900000
    h[22][RANK]["reference_yen"] = 10**12
    altered,_,test = s.replay(h)
    assert p[:2] == altered[:2] and p[4:] == altered[4:]
    assert altered[2]["auto"] == altered[2]["robust"] == GAIN
    assert all(r[s.PRIMARY]["method"] == HOLD for r in test[:120])
    assert all(r[s.PRIMARY]["method"] == GAIN for r in test[120:240])
    assert all(r[s.PRIMARY]["method"] == HOLD for r in test[240:])
    assert all("paired_p" not in sections["349"][s.PRIMARY]["vs_hold"][k] for k in s.METRICS)


def test_method_is_fixed_but_ticket_numbers_can_change():
    train = block()
    for i in range(2):
        train[i][GAIN] = item(229+i,5,"other")
    choices = {q:s.choose(train,q,349) for q in s.RATIOS}
    test = block(349)
    for i, r in enumerate(test):
        r[GAIN] = item(349+i,0,str(i))
    out = s.decision_rows(test, choices)
    assert len({r[s.PRIMARY]["tickets"] for r in out}) == 120
    assert {r[s.PRIMARY]["method"] for r in out} == {GAIN}
    choices[Q]["auto"] = "direct_gain_c2s3"
    with pytest.raises(ValueError):
        s.decision_rows(test,choices)


def test_exact_paired_comparisons_and_missing_cash():
    rows = block(size=480)
    for i in range(130):
        rows[i][GAIN] = item(229+i,5,"offer")
    _,sections,test = s.replay(rows)
    d = sections["all"][s.PRIMARY]["vs_hold"]["main_ge5"]
    assert d["gain_draws"] == list(range(349,359)) and not d["loss_draws"]
    assert d["paired_p"] == 2/1024 and d["adjusted"] == 96/1024
    test[0][s.PRIMARY]["reference_yen"] = None
    assert s.compare_rows(test)[s.PRIMARY]["vs_hold"]["delta_yen"] is None
    with pytest.raises(ValueError):
        s.compare_rows(test[1:],test=True)
    with pytest.raises(ValueError):
        s.compare_rows([test[0]]*2)
    with pytest.raises(ValueError):
        s.replay(rows[:-1])


def test_locked_input_integrity(tmp_path):
    (tmp_path/"layouts.csv").write_text("draw\n1\n")
    with pytest.raises(ValueError, match="input changed"):
        s.load(tmp_path)
    with pytest.raises(ValueError, match="source"):
        s.history_check([{}]*708)


@pytest.fixture(scope="module")
def linked():
    rows = read_csv(Path("loto7.csv"))[:708]
    choices = s.lock(block(589))
    earlier = dict(target=709, scheduled="2026-12-25", recorded_at_jst="2026-12-23T10:00:00+09:00",
                   prefix_digest=f.prior.digest(rows), hashes={a:f.prior.digest(a) for a in s.previous.ARMS})
    reg = dict(**f.protocol(), **f.proof(choices,earlier), earlier=earlier, target=709,
               scheduled=earlier["scheduled"], recorded_at_jst="2026-12-23T11:00:00+09:00")
    return reg, rows, choices


@pytest.mark.parametrize("field,bad", [("issued", True), ("primary", "current"), ("production_promotion",True),
    ("choice_digest",""), ("hashes",{}), ("target",709.0), ("target",710), ("methods",{}), ("code",{}),
    ("prefix_digest",""), ("block",[709,734]), ("recorded_at_jst","2026-12-25T17:00:00+09:00"),
    ("recorded_at_jst","2026-12-23T09:00:00+09:00")])
def test_reject_drift_and_cutoff(linked, field, bad):
    reg, rows, choices = linked
    with pytest.raises(ValueError):
        f.grade(dict(reg,**{field:bad}),rows,[],choices)


def test_invalid_earlier_or_lock(linked):
    reg,rows,choices = linked
    for key in ("target","prefix_digest","hashes"):
        changed = deepcopy(reg)
        changed["earlier"][key] = {} if key == "hashes" else ""
        with pytest.raises(ValueError):
            f.grade(changed,rows,[],choices)
    other = deepcopy(choices)
    other[Q]["auto"] = GAIN
    with pytest.raises(ValueError):
        f.grade(reg,rows,[],other)
    other[Q]["start"] = 710
    with pytest.raises(ValueError):
        f.proof(other,reg["earlier"])


def test_no_scoring_until_verified_result_and_ledger(linked, monkeypatch):
    reg,rows,choices = linked
    monkeypatch.setattr(f, "locked", lambda _:choices)
    def verify(record,history,issued):
        if len(history) < 709:
            return dict(status="WAIT_FOR_RESULT",scored=False)
        if not issued:
            raise ValueError("ledger missing")
        return dict(scored=True,results={k:item(709,5) for k in s.previous.ARMS})
    monkeypatch.setattr(f.previous,"grade",verify)
    state = f.progress([reg],rows,[],None)
    assert state["pending"] == [709] and state["scored"] == 0 and state["totals"] is None
    with pytest.raises(ValueError, match="duplicate"):
        f.progress([reg,reg],rows,[],None)
    result = rows+[{"回別":"第709回","抽せん日":"2026-12-25"}]
    with pytest.raises(ValueError, match="ledger"):
        f.progress([reg],result,[],None)
    done = f.progress([reg],result,[True],None)
    assert done["scored"] == 1 and not done["complete"]
    assert done["totals"][s.PRIMARY]["main_ge5"] == 1
    assert done["results"][0]["results"][s.PRIMARY]["method"] == HOLD
    result[-1]["回別"] = "第710回"
    with pytest.raises(ValueError, match="draw result"):
        f.progress([reg],result,[True],None)
