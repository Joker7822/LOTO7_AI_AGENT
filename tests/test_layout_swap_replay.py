from itertools import chain

import pytest

from research import layout_swap_replay as study

BASE = [tuple(range(i, i+7)) for i in range(1, 36, 7)]


@pytest.mark.parametrize("size", [3, 4])
def test_best_swap_preserves_pool_and_does_not_mutate(size):
    target = (1, 2, 3, 4, 5, 6, 8)
    result = study.optimize(BASE, [target]*104, size)
    assert result[0] == target
    assert result[1] == (7, 9, 10, 11, 12, 13, 14)
    assert sorted(chain.from_iterable(result)) == list(range(1, 36))
    assert BASE[0][-1] == 7
    assert study.optimize(BASE, [BASE[0]]*104, size) == tuple(BASE)
    with pytest.raises(ValueError):
        study.optimize([BASE[0]]*5, [target]*104, size)


def test_outcome_bonus_rule():
    main = (1, 2, 3, 8, 15, 22, 29)
    assert study.outcome(BASE, main, (36, 37)) == (7, 3)
    assert study.outcome(BASE, main, (4, 37)) == (6, 3)


def test_only_prior_draws_in_both_models(monkeypatch):
    history = [dict(回別=f"第{i}回", 本数字="1 2 3 4 5 6 7", ボーナス数字="36 37")
               for i in range(1, 107)]
    history[104]["本数字"] = "8 9 10 11 12 13 14"
    calls = []

    def observe(base, past, size):
        calls.append((base, past))
        return base

    monkeypatch.setattr(study, "optimize", observe)
    assert list(study.replay(history[::-1])) == [105, 106]
    assert calls[0] == calls[1] and calls[2] == calls[3]
    assert calls[0][1] == [BASE[0]]*104
    assert calls[2][1] == [BASE[0]]*103 + [BASE[1]]
    assert not study.replay(history[1:105])
    with pytest.raises(ValueError):
        study.replay(history + history[:1])


def test_official_report_filters_overlaps_and_checks_grades():
    history = [dict(回別=f"第{i}回", 本数字="1 2 3 4 5 6 7", ボーナス数字="36 37")
               for i in range(1, 106)]
    rows = [dict(predicted_numbers=" ".join(map(str, ticket)), actual_main_numbers="1 2 3 4 5 6 7",
                 actual_bonus_numbers="36 37", grade="1等" if i == 0 else "はずれ")
            for i, ticket in enumerate(BASE)]
    assert study.replay(history, {105: rows}) == {105: [(1, 7)]*3}
    assert not study.replay(history, {105: [rows[0]]*5})
    rows[0]["grade"] = "はずれ"
    assert "集計保留" in study.official_report({105: rows}, history)[0]
