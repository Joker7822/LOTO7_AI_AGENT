from itertools import chain, combinations_with_replacement
from pathlib import Path

import numpy as np
import pytest

from pair_layout_probability import random_layout_rate
from research import multi_swap_study as study

BASE = [tuple(range(i, i+7)) for i in range(1, 36, 7)]


def test_every_exchange_preserves_the_pool_and_reproduces_official_grades():
    # Include a three-match with/without a bonus and a winning unmodified fifth ticket.
    draws = [((1, 2, 3, 8, 15, 22, 29), b) for b in [(36, 37), (4, 37)]]
    draws += [((1, 8, 29, 30, 31, 32, 33), (3, 4)), ((5, 6, 7, 8, 9, 10, 36), (4, 11))]
    main, bonus = (np.array([[n in d[i] for n in range(1, 38)] for d in draws])
                   for i in (0, 1))
    levels = study.levels(BASE, main, bonus)
    assert levels.shape == (4901, len(draws))
    assert levels[0].tolist() == [0, 1, 3, 1]
    seen = set()
    for index in range(4901):
        layout = study.apply_move(BASE, index)
        assert sorted(chain.from_iterable(layout)) == list(range(1, 36))
        changed = sum(len(set(a) - set(b)) for a, b in zip(BASE, layout))
        assert changed == (0 if not index else 2 if index <= 490 else 4)
        seen.add(tuple(layout))
        expected = [min(3, 7-study.outcome(layout, m, b)[0]) for m, b in draws]
        assert levels[index].tolist() == expected
    assert len(seen) == 4901
    assert BASE[0] == tuple(range(1, 8))


@pytest.mark.parametrize("bonus", range(3))
def test_loss_patterns_exhaust_the_dynamic_programming_probability(bonus):
    patterns = [p for p in combinations_with_replacement(range(8), 5) if sum(p) == 7]
    total = sum(study.loss_probability(p, bonus) for p in patterns)
    assert total == pytest.approx(1-random_layout_rate(7, bonus), abs=1e-14)
    with pytest.raises(ValueError):
        study.loss_probability((2, 1, 1, 1, 1), bonus)


def test_no_current_or_future_outcome_in_learned_choices(monkeypatch):
    rows = study.read_csv(Path("loto7.csv"))[:151]

    def fixed_layouts(history):
        for target in range(study.START, len(history)+1):
            yield target, None, {"bonus": BASE}

    monkeypatch.setattr(study, "prepared_layouts", fixed_layouts)
    monkeypatch.setattr(study, "LAST", 151)
    seed = {}
    trials = study.replay(rows + [None], seed_output=seed)
    assert seed["n"] == 27
    assert all(t.choices[5:] == (0, 0, 0) for t in trials[:26])
    assert any(trials[-1].choices[5:])
    changed = rows[:-1]+[dict(rows[-1], 本数字="01 02 03 04 05 06 07", ボーナス数字="36 37")]
    variant = study.replay(changed)
    assert trials[:-1] == variant[:-1]
    assert trials[-1].choices == variant[-1].choices
    assert trials[-1].pattern != variant[-1].pattern


def test_tie_favors_unchanged_and_rejects_partial_observations():
    fit = study.RollingFit()
    fit.n = 26
    past = np.zeros((4901, 104), dtype=np.int8)
    choices, x, restricted = fit.choose(past)
    assert choices == (0,)*8 and restricted == (0,)*3
    assert not x.any()
    with pytest.raises(ValueError):
        fit.choose(past[:, 1:])
    with pytest.raises(ValueError):
        fit.learn(x, past[:-1, 0])
    with pytest.raises(ValueError):
        study.report([])


def test_paired_diagnostic_counts_discordant_draws_only():
    assert study.paired_p(0, 0) == 1.
    assert study.paired_p(0, 6) == study.paired_p(6, 0) == 1/32
    assert study.paired_p(35, 24) == pytest.approx(.192526, abs=1e-6)
