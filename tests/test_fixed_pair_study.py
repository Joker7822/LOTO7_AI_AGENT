"""Paired omission analysis must never train on the current draw or on live results."""
from math import comb
from pathlib import Path

import numpy as np
import pytest

from research import bonus_pair_replay as reference
from research import fixed_pair_study as study

ORDER = list(range(1, 38))
BASE = [tuple(range(first, first + 7)) for first in range(1, 36, 7)]


def test_exhaustive_fixed_seats_include_bonus_and_both_substitutions():
    # Only ticket 1 starts with three mains. It needs either 36 or 37,
    # retaining 1, 2, 3 while omitting at least one of 4, 5, 6, 7.
    actual = {"本数字": "1 2 3 8 15 22 29", "ボーナス数字": "36 37"}
    choices = {study.PLAN: (36, 37), "one": (4, 36), "two": (4, 5)}
    selected, labels = study.evaluate(ORDER, {"base": BASE}, choices, actual)
    assert len(set(study.PAIRS)) == len(labels) == 666
    assert sum(labels) == comb(34, 2) - comb(30, 2)
    for pair, label in zip(study.PAIRS, labels, strict=True):
        assert label == (set(pair).isdisjoint({1, 2, 3}) and not set(pair).isdisjoint({4, 5, 6, 7}))
    assert not selected[study.PLAN].won and selected[study.PLAN].avoided
    assert selected["one"].won and selected["two"].won
    assert not selected["two"].fifth


def test_direct_fit_weights_each_draw_once_and_checks_complete_labels():
    learner = study.DirectRidge()
    n = len(study.PAIRS)
    x = np.zeros((n, len(study.ridge.FEATURES)))
    x[:, 0] = np.linspace(-1, 1, n)
    y = (x[:, 0] > 0).astype(float)
    with pytest.raises(ValueError):
        learner.observe(x, y[:-1])
    for _ in range(study.SEED_DRAWS):
        assert learner.choose(x, (1, 2)) == (1, 2)
        learner.observe(x, y)
    assert learner.choose(x, (1, 2)) == (36, 37)
    assert learner.choose(x * 0, (3, 4)) == (3, 4)
    assert np.allclose(learner.gram, np.eye(x.shape[1])*study.ridge.PENALTY +
                       x.T @ x * study.SEED_DRAWS/n)
    assert np.allclose(learner.rhs, x.T @ (y-y.mean()) * study.SEED_DRAWS/n)


def test_controls_match_production_and_lookahead_is_excluded(monkeypatch):
    rows = study.read_csv(Path("loto7.csv"))[:127]
    # Shorten only the warm-up in this fixture to exercise the learner at draw 126.
    monkeypatch.setattr(study, "SEED_DRAWS", 1)
    data = study.replay(rows)
    for trial, (draw, baskets, grades) in zip(data, reference.replay(rows), strict=True):
        assert trial.draw == draw
        for name, arm in [(study.PLAN, "bonus"), (study.PREVIOUS, "previous"), (study.BASE, "base")]:
            r = trial.results[name]
            assert r.pair == study.omitted(baskets[arm])
            assert (r.won, r.fifth, r.fourth) == tuple(grades[arm][k] for k in ("won", "ge4", "ge5"))
    changed = rows[:125] + [dict(rows[125], 本数字="1 2 3 4 5 6 7", ボーナス数字="8 9")]
    before, after = study.replay(changed)
    assert before == data[0]
    assert {k: r.pair for k, r in after.results.items()} == {
        k: r.pair for k, r in data[1].results.items()}
    for name in data[0].results:
        stats = study.compare(data, name)
        assert stats["wins"] == sum(t.results[study.PLAN].won for t in data) + stats["gains"] - stats["losses"]


def test_preproduction_limit_and_order(monkeypatch):
    rows = study.read_csv(Path("loto7.csv"))[:125]
    with pytest.raises(ValueError):
        study.replay(rows[:124])
    with pytest.raises(ValueError):
        study.replay(rows[::-1])
    monkeypatch.setattr(study, "LAST", 125)
    assert study.replay(iter(rows + [{}])) == study.replay(rows)
    monkeypatch.setattr(study, "prepared_layouts", lambda r: iter(()))
    with pytest.raises(ValueError, match="incomplete"):
        study.replay(rows)


def test_report_counts_only_losses_that_cannot_change_and_rejects_bad_totals():
    missed = study.Outcome((36, 37), True, 0, 0, 0)
    hit = study.Outcome((36, 37), True, 1, 0, 0)
    rows = [study.Trial(i, {study.PLAN: missed}, 0) for i in range(125, 709)]
    rows[0] = study.Trial(125, {study.PLAN: hit}, 666)
    rows[1] = study.Trial(126, {study.PLAN: missed}, 1)
    text = study.report(rows)
    assert "全候補が落選したのは582回" in text
    assert "全候補が6等以上に当せんしたのは1回" in text
    assert "候補で当落が分かれたのは1回" in text
    with pytest.raises(ValueError, match="full pre-issuance"):
        study.report(rows[:-1])
    rows[0] = study.Trial(125, {study.PLAN: hit}, 0)
    with pytest.raises(ValueError, match="inconsistent"):
        study.report(rows)
