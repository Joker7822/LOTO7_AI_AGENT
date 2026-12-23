"""Stage 17 regression tests. No network or actual forecast publication."""
from collections import Counter
from copy import deepcopy
from datetime import datetime
from itertools import combinations
import json
from pathlib import Path
import random

import pytest

from audit_ledger import read_csv
from research import ticket_pair_replay as study
from research import ticket_pair_forward as forward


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
    plans, _, _ = study.prior.plans(parents,order,prefix)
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


def test_protocol(tmp_path, monkeypatch):
    p = study.protocol()
    assert p["version"] == study.VERSION and p["reference"] == study.REFERENCE
    assert p["primary"] == study.PRIMARY and p["window"] == study.WINDOW == 104
    assert tuple(p["pairs"]) == tuple(study.PAIRS)
    assert tuple(p["groups"]) == study.GROUPS and tuple(p["metrics"]) == study.METRICS
    assert tuple(p["selectors"]) == study.SELECTORS
    assert list(study.REFS.values()) == p["references"] and list(study.BASES.values()) == p["bases"]
    assert p["history"] == [study.START, study.END] and p["forward"] == [study.FIRST, study.LAST]
    assert study.TESTS == 144 and len(study.ARMS) == 42 and not p["production_promotion"]
    bad = tmp_path/"changed.json"
    bad.write_text("{}")
    monkeypatch.setattr(study, "SPEC", bad)
    with pytest.raises(ValueError, match="drift"):
        study.protocol()


def test_no_target_leakage(history):
    rows = deepcopy(history[:229])
    frame = study.old.rebuild(rows, check=True)[-1]
    base, traces = study.replay([frame], rows)
    orders, options = study.old.allocation.forecast(rows[:-1])
    parents = {c: options[study.old.PARENTS[c]]["tickets"] for c in "CS"}
    expected = study.plans(parents, orders["current"], rows[:-1])
    for k in ("本数字", "ボーナス数字", "6等当選金額"):
        rows[-1][k] = rows[7][k]
    after = study.old.rebuild(rows)[-1]
    result, revised = study.replay([after], rows)
    assert frame == after
    for a in study.ARMS:
        assert base[0][a]["tickets"] == result[0][a]["tickets"] == study.old.pack(expected[a]["tickets"])
    for a, b in zip(traces, revised, strict=True):
        assert all(a[k] == b[k] for k in ("split", "gain", "score", "before", "pick_rank", "pick_gain"))
    with pytest.raises(ValueError, match="incomplete"):
        study.replay([], rows)
    with pytest.raises(ValueError, match="target"):
        study.replay([dict(frame, draw=230)], rows)
    with pytest.raises(ValueError, match="incomplete"):
        study.summarize(result, revised, "")


@pytest.mark.parametrize("seed", [0, 2, 3, 4, 8, 26, 38, 138, 174, 211])
def test_all_pairs_and_controls(history, seed):
    parents, order = sample(seed)
    saved = deepcopy(parents)
    layouts = study.plans(parents, order, history)
    previous, _, _ = study.prior.plans(parents, order, history)
    scores = study.grade(layouts, history[-1])
    prior = study.prior.grade(previous, history[-1], parents)
    assert parents == saved and tuple(layouts) == study.ARMS
    for a in study.CONTROLS:
        assert layouts[a] == previous[a]
        assert all(prior[a][k] == v for k, v in scores[a].items())
    for q in study.GROUPS:
        t = layouts[study.BASES[q]]["tickets"]
        for tag, (i, j) in study.PAIRS.items():
            opt = layouts["p"+tag+"_"+q]
            u = opt["tickets"]
            assert set(u[i]+u[j]) == set(t[i]+t[j])
            assert all(u[k] == t[k] for k in range(5) if k not in (i, j))
            assert len(set().union(*u)) == 35 and opt["gain"] >= 0
            assert len(set(t[i]) & set(u[i])) >= 4
            assert opt["moved"] == study.split.third.distance(opt, layouts[study.BASES[q]])
        for rule in study.SELECTORS:
            pick = layouts[rule+"_"+q]
            assert pick == layouts["p"+pick["pair"]+"_"+q]
    trace = study.diagnosis(layouts, scores, history[-1], 231)
    group = {a: dict(draw=231, **v) for a, v in scores.items()}
    diagnostics = study.diagnostics(trace, [group])
    assert len(trace) == 30 and len(diagnostics) == 3
    for v in diagnostics.values():
        for m in study.THRESHOLDS:
            assert all(sum(c.values()) == 1 for c in v[f"main_ge{m}"]["outcomes"].values())


def test_brute_force_every_pair(history):
    parents, order = sample()
    plans = study.plans(parents, order, history)
    weights = Counter(pair for row in history[-104:]
                      for pair in combinations(sorted(study.old.nums(row["本数字"])), 2))
    def score(a, b):
        return sum(weights[p] for x in (a, b) for p in combinations(sorted(x), 2))
    for q in study.GROUPS:
        base = plans[study.BASES[q]]["tickets"]
        for tag, (i, j) in study.PAIRS.items():
            opt = plans[f"p{tag}_{q}"]
            pool = sorted(base[i]+base[j])
            assert opt["rank_sum"] == sum(order.index(n)+1 for n in pool)
            assert opt["before"] == score(base[i], base[j])
            costs = []
            for pos, tail in enumerate(combinations(pool[1:], 6), 1):
                left = {pool[0], *tail}
                right = set(pool)-left
                moves = min(len(set(base[i]) ^ t) for t in (left, right))
                costs.append((-score(left, right), moves, pos))
            assert min(costs) == (-opt["score"], opt["moved"], opt["split"])
            assert opt["tied"] == sum(v[0] == -opt["score"] for v in costs)


@pytest.mark.parametrize("n", range(8))
def test_exact_combinatorial_bounds(n):
    hits = set(range(n))
    for m in study.THRESHOLDS:
        total = 0
        for tail in combinations(range(1, 14), 6):
            count = len({0, *tail} & hits)
            total += max(count, n-count) >= m
        assert total == study.successful_splits(n, m)


def test_selection_and_unchanged_ties():
    menu = {p: dict(gain=5, moved=2, rank_sum=150) for p in study.PAIRS}
    assert study.select(menu) == dict(gain="12", rank="12")
    menu["23"].update(gain=6, moved=4)
    menu["24"].update(gain=6, moved=2)
    menu["45"].update(rank_sum=135)
    assert study.select(menu) == dict(gain="24", rank="45")
    del menu["35"]
    with pytest.raises(ValueError, match="menu"):
        study.select(menu)
    parents, order = sample()
    t = parents["C"]
    x = study.candidate(t, "45", {k: i for i, k in enumerate(order)}, Counter())
    assert x["moved"] == 0 and x["tied"] == 1716 and x["tickets"] == tuple(t)


def test_five_reasons_and_bounds():
    rows = []
    for n, (kept, pool, rebuilt) in enumerate([(0, 2, 1), (0, 2, 1), (1, 5, 4), (5, 1, 1), (0, 6, 5)]):
        menu = []
        for p in study.PAIRS:
            h = 5 if n == 1 and p == "13" else pool
            menu.append(dict(draw=n, pair=p, kept_max=kept, pool_hits=h, rebuilt_max=rebuilt,
                             all_ge5=1716 if kept >= 5 else study.successful_splits(h, 5),
                             pick_gain=p == "12", pick_rank=p == "13"))
        rows.append(menu)
    v = study.opportunities(rows, 5)
    assert v["any_split_draws"] == [1, 2, 3, 4]
    assert v["any_preselected_draws"] == [3, 4]
    assert v["outcomes"]["gain"] == dict.fromkeys(study.REASONS, 1)
    with pytest.raises(ValueError, match="coverage"):
        study.opportunities([rows[0][:-1]], 5)


def test_exact_p_and_missing_cash(history):
    plans = study.plans(*sample(), history)
    scores = study.grade(plans, history[-1])
    rows = [{a: dict(r, draw=i, main_ge5=int(a == study.PRIMARY), reference_yen=None)
             for a, r in scores.items()} for i in range(14)]
    t = study.summary(rows, test=True)[study.PRIMARY]["vs_reference"]
    assert t["main_ge5"]["paired_p"] == 2/2**14
    assert t["main_ge5"]["adjusted"] == 144*2/2**14
    assert t["delta_yen"] is None
    with pytest.raises(ValueError, match="incomplete"):
        study.summary([{}])


def test_bad_inputs(history):
    parents, order = sample()
    with pytest.raises(ValueError):
        study.plans(parents, order, history[:104])
    malformed = deepcopy(history)
    malformed[-1]["回別"] = "第2回"
    with pytest.raises(ValueError):
        study.plans(parents, order, malformed)
    with pytest.raises(ValueError):
        study.successful_splits(8, 5)
    with pytest.raises(ValueError):
        study.successful_splits(5, 3)
    with pytest.raises(ValueError):
        study.grade({}, history[-1])
    layouts = study.plans(parents, order, history)
    with pytest.raises(ValueError):
        study.grade(layouts, dict(history[-1], 本数字="1 2 3 4 5 6 7 7"))
