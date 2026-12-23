from copy import deepcopy
from datetime import datetime
from itertools import product
import json
from pathlib import Path
import random

import pytest

from audit_ledger import read_csv
from research import dual_anchor_forward as forward
from research import dual_anchor_replay as study


def example(seed):
    order = list(range(1, 38))
    rng = random.Random(seed)
    def partition():
        values = rng.sample(order, 35)
        return [tuple(sorted(values[i:i+7])) for i in range(0, 35, 7)]
    return {"C": partition(), "S": partition()}, order


@pytest.mark.parametrize("seed", (0, 3, 7, 11, 42, 51))
def test_portfolios_disjoint_locked_and_minimax(seed):
    parents, order = example(seed)
    original = deepcopy(parents)
    plans = study.plans(parents, order)
    assert parents == original and tuple(plans) == study.ARMS and len(plans) == 10
    assert plans == study.plans(dict(reversed(list(parents.items()))), order)
    for p in plans.values():
        study.old.validate_portfolio(p["tickets"])
        raw = set().union(*p["original"])
        assert raw <= set().union(*p["tickets"]) and len(set(p["original"])) == 5
        assert sum(p["edits"]) == 35-len(raw)
        assert all(len(set(a)-set(b)) == n for a, b, n in zip(p["original"], p["tickets"], p["edits"]))
    for q in study.RATIOS:
        p = plans["pair_"+q]
        available = any(not set(c) & set(s) for c, s in product(parents["C"], parents["S"]))
        assert available != p["fallback"]
        if not available:
            continue
        assert {label[0] for label in p["anchors"]} == {"C", "S"}
        for label in p["anchors"]:
            i = p["labels"].index(label)
            assert p["tickets"][i] == p["original"][i]
        locations = [[i for i, t in enumerate(p["original"]) if n in t] for n in order]
        # Independent test: enumerate all ownerships, then require untouched tickets on both sides.
        costs = []
        for losses in product(*(v for v in locations if len(v) == 2)):
            e = [losses.count(i) for i in range(5)]
            if 0 in e[:3] and 0 in e[3:]:
                costs.append((max(e), sum(d*d for d in e)))
        assert min(costs) == (max(p["edits"]), sum(d*d for d in p["edits"]))
        assert max(plans["balance_"+q]["edits"]) <= max(plans["priority_"+q]["edits"])
        assert set().union(*plans[q]["tickets"]) == set().union(*plans["balance_"+q]["tickets"])


def test_can_only_restore_by_reselection():
    parents, order = example(174)
    p = study.plans(parents, order)
    a = p["pair_c3s2"]
    assert a["reselected"]
    assert p["balance_c3s2"]["fallback"]
    assert p["priority_c3s2"]["tickets"] == p["c3s2"]["tickets"]
    assert len(a["anchors"]) == 2 and a["labels"] != p["c3s2"]["labels"]
    catalog = study.catalog_for(parents, order)
    candidates = list(study.candidates(catalog, "c3s2"))
    eligible = [x for x in candidates if any(not set(catalog[i]) & set(catalog[j])
                for i, j in product(x[:3], x[3:]))]
    assert sum(a["edits"]) == min(35-len(set().union(*(catalog[i] for i in t))) for t in eligible)


def test_all_25_pairs_in_conflict():
    order = list(range(1, 38))
    c = [tuple(order[i:i+7]) for i in range(0, 35, 7)]
    s = [tuple(order[i:35:5]) for i in range(5)]
    p = study.plans({"C": c, "S": s}, order)
    for q in study.RATIOS:
        for step in study.STEPS:
            a = p[step+"_"+q]
            assert a["fallback"] and not a["anchors"] and not a["reselected"]
            assert a["tickets"] == p[q]["tickets"]


def test_equal_parents_retain_distinct_sources_no_edits():
    parents, order = example(1)
    parents["S"] = parents["C"]
    s = study.plans(parents, order)
    for q in study.RATIOS:
        assert len(s["pair_"+q]["anchors"]) == 2
        assert not any(s["pair_"+q]["edits"])


@pytest.mark.parametrize("problem", ("overlap", "rank", "missing"))
def test_reject_bad_inputs(problem):
    parents, order = example(2)
    if problem == "overlap":
        parents["C"][1] = parents["C"][0]
    elif problem == "rank":
        order[-1] = order[0]
    else:
        del parents["S"]
    with pytest.raises(ValueError):
        study.plans(parents, order)


def test_no_lookahead_and_prefix_reproduction():
    rows = read_csv(Path("loto7.csv"))[:229]
    first = study.old.rebuild(rows, check=True)[-1]
    orders, options = study.old.allocation.forecast(rows[:-1])
    parent = {k: options[study.old.PARENTS[k]]["tickets"] for k in "CS"}
    base = study.replay([first], rows)[0]
    plans = study.plans(parent, orders["current"])
    for field in ("本数字", "ボーナス数字"):
        rows[-1][field] = rows[5][field]
    rebuilt = study.old.rebuild(rows)[-1]
    after = study.replay([rebuilt], rows)[0]
    assert first == rebuilt
    for a in study.ARMS:
        assert base[a]["tickets"] == after[a]["tickets"] == study.old.pack(plans[a]["tickets"])
    with pytest.raises(ValueError):
        study.replay([dict(first, draw=230)], rows)
    with pytest.raises(ValueError):
        study.replay([], rows)


def test_missing_cash_and_paired_counts():
    parents, order = example(1)
    plans = study.plans(parents, order)
    t = parents["C"][0]
    rest = [n for n in order if n not in t]
    row = {"本数字": " ".join(map(str, t[:3]+tuple(rest[:4]))), "ボーナス数字": f"{t[3]} {t[4]}"}
    score = study.grade(plans, row, parents)
    assert "6等" in score["current"]["ticket_grades"] and score["current"]["reference_yen"] is None
    stats = study.summary([score], diagnostics=True)
    assert stats["current"]["reference_yen"] is None
    assert stats[study.PRIMARY]["vs_current"]["delta_yen"] is None
    assert all(v["n"] == 1 and v["vs_current"]["any_prize"]["delta"] == v["any_prize"]-1
               for v in stats.values())
    with pytest.raises(ValueError):
        study.summary([{}])
    with pytest.raises(ValueError):
        study.grade({}, row, parents)


def registration(monkeypatch):
    rows = read_csv(Path("loto7.csv"))[:230]
    prefix = rows[:228]
    for obj in (forward.prior, study):
        monkeypatch.setattr(obj, "FIRST", 229)
    parents, order = example(1)
    layouts = study.plans(parents, order)
    options = {study.old.PARENTS[k]: {"tickets": parents[k]} for k in "CS"}
    monkeypatch.setattr(study.old.allocation, "forecast", lambda _: ({"current": order}, options))
    controls = ("current", "spread", *study.RATIOS)
    hashes = {a: forward.prior.digest([study.old.VERSION, 229, a, layouts[a]]) for a in controls}
    day = rows[228]["抽せん日"]
    stamp = datetime.fromisoformat(day).replace(tzinfo=forward.prior.JST)
    previous = dict(target=229, prefix_digest=forward.prior.digest(prefix), scheduled=day,
                    recorded_at_jst=stamp.isoformat(), hashes=hashes)
    def validate(record, history, issued):
        if len(history) < 229:
            return dict(status="WAIT_FOR_RESULT", scored=False)
        if not issued:
            raise ValueError("no production ledger")
        return dict(scored=True, results={a: study.old.score(layouts[a], rows[228], parents) for a in controls})
    monkeypatch.setattr(forward.previous, "grade", validate)
    _, proof = forward.selections(prefix, previous)
    rec = dict(**forward.protocol(), **proof, earlier=previous, target=229, scheduled=day,
               recorded_at_jst=stamp.isoformat())
    return json.loads(json.dumps(rec)), rows


def test_forward_pending_scored_and_duplicate(monkeypatch):
    rec, rows = registration(monkeypatch)
    state = forward.progress([rec], rows[:228], [])
    assert state["pending"] == [229] and not state["scored"] and state["totals"] is None
    with pytest.raises(ValueError, match="ledger"):
        forward.grade(rec, rows, [])
    done = forward.progress([rec], rows, [True])
    assert done["scored"] == 1 and done["missed"] == [230] and not done["complete"]
    assert done["totals"][study.PRIMARY]["n"] == 1
    with pytest.raises(ValueError, match="duplicate"):
        forward.progress([rec, rec], rows, [True])


@pytest.mark.parametrize("key,value", (("hashes", {}), ("issued", True), ("code", {}),
                                       ("recorded_at_jst", "2017-09-08T17:00:00+09:00"),
                                       ("earlier_digest", ""), ("prefix_digest", ""), ("target", 230)))
def test_reject_corrupted_registration_and_late_records(monkeypatch, key, value):
    rec, rows = registration(monkeypatch)
    rec[key] = value
    with pytest.raises(ValueError):
        forward.grade(rec, rows[:228], [])


def test_reject_control_mismatch_or_altered_actual(monkeypatch):
    rec, rows = registration(monkeypatch)
    rec["earlier"]["hashes"]["current"] = "invalid"
    rec["earlier_digest"] = forward.prior.digest(rec["earlier"])
    with pytest.raises(ValueError, match="control"):
        forward.grade(rec, rows, [True])
    rec, rows = registration(monkeypatch)
    rows[228]["抽せん日"] = rows[227]["抽せん日"]
    with pytest.raises(ValueError, match="result"):
        forward.grade(rec, rows, [True])
    rows = rows[:228]
    rows[0]["本数字"] = "changed"
    with pytest.raises(ValueError, match="history"):
        forward.grade(rec, rows, [])
