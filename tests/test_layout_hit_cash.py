import csv
from io import StringIO
from pathlib import Path

import numpy as np
import pytest

from research import layout_hit_cash as cash

BASE = [tuple(range(i, i+7)) for i in range(1, 36, 7)]
PRIZES = np.array([0, 900, 1400, 8900, 500_000, 7_000_000, 1_200_000_000])


def mask(labels):
    return np.array([n in labels for n in range(1, 38)], dtype=np.int8)


@pytest.mark.parametrize("main,bonus,expected", [
    ((1, 2, 3, 4, 8, 9, 10), (11, 36), 2300),  # fifth and sixth on separate tickets
    ((1, 2, 3, 8, 9, 10, 37), (4, 11), 1800),
    ((1, 2, 3, 4, 5, 6, 37), (7, 36), 7_000_000),
    ((1, 2, 3, 4, 5, 6, 37), (8, 36), 500_000),
    (BASE[0], (36, 37), 1_200_000_000),
])
def test_all_layouts_match_ticket_grades_without_clipping(main, bonus, expected):
    amounts = cash.layout_cash(BASE, mask(main), mask(bonus), PRIZES)
    assert len(amounts) == 4901 and amounts[0] == expected
    for k, amount in enumerate(amounts):
        layout = cash.swaps.apply_move(BASE, k)
        grades = [cash.grade_ticket(ticket, main, bonus)[2] for ticket in layout]
        assert amount == sum(PRIZES[7-int(g[0])] for g in grades if g != "はずれ")


def test_missing_award_blocks_only_if_a_candidate_reaches_it():
    amounts = PRIZES.copy()
    amounts[6] = -1
    cash.layout_cash(BASE, mask((1, 2, 3, 4, 8, 9, 10)), mask((11, 36)), amounts)
    with pytest.raises(ValueError, match="unavailable"):
        cash.layout_cash(BASE, mask(BASE[0]), mask((36, 37)), amounts)
    with pytest.raises(ValueError):
        cash._check_tickets(BASE, {"本数字": "1 2 3 4 5 6 7", "ボーナス数字": "36 37", "1等当選金額": "該当なし"}, 0)


def test_joint_regression_agrees_with_direct_fit_to_capped_target():
    rng = np.random.default_rng(5349)
    model = cash.HitCashFit()
    gram, rhs = np.eye(6)*10, np.zeros(6)
    for _ in range(26):
        x = rng.normal(size=(4901, 6))
        y = rng.integers(0, 4, size=4901)
        yen = PRIZES[y]
        model.learn(x, y, yen)
        joint = .5*(y > 0) + .5*np.minimum(yen/1500, 4.)
        gram += x.T @ x / len(x)
        rhs += x.T @ (joint-joint.mean()) / len(x)
    prior = rng.integers(0, 4, size=(4901, 104))
    choices, x = model.choose(prior)
    scores = np.round(x @ np.linalg.solve(gram, rhs), 12)
    assert choices[5] == scores[:491].argmax()
    assert choices[6] == scores.argmax()
    assert all(choices[j] < 491 for j in (1, 3, 4, 5))
    with pytest.raises(ValueError):
        model.learn(x, np.ones(4901), np.zeros(4901))


def test_choice_precedes_current_numbers_and_payouts(monkeypatch):
    rows = cash.read_csv(Path("loto7.csv"))[:151]
    monkeypatch.setattr(cash, "LAST", 151)

    def layouts(source):
        assert len(source) == 151
        for t in range(125, 152):
            yield t, None, {"bonus": BASE}

    monkeypatch.setattr(cash.swaps, "prepared_layouts", layouts)
    initial = cash.replay(rows + [None])
    assert all(not any(t.choices) for t in initial[:26])
    assert initial[-1].choices[5] > 0
    changed = dict(rows[-1], 本数字="01 02 03 04 05 06 07", ボーナス数字="36 37",
                   **{f"{g}等当選金額": "1,234,500円" for g in range(1, 7)})
    variant = cash.replay(rows[:-1] + [changed])
    assert initial[:-1] == variant[:-1]
    assert initial[-1].choices == variant[-1].choices
    assert initial[-1].amounts != variant[-1].amounts
    assert variant[-1].amounts[0] == 1_234_500


def test_paired_impact_uses_same_draws_for_both_and_counts_shared_wins():
    result = cash.paired([0, 1400, 8900, 1000, 0], [900, 0, 8900, 6000, 0])
    assert result == dict(gained=1, lost=1, new_yen=900, lost_yen=1400, both_yen=5000,
                          delta=4500, best_index=3, worst_index=1, without_best=-500, without_worst=5900)
    with pytest.raises(ValueError):
        cash.paired([1000], [1000, 1000])


def test_csv_keeps_multiple_awards_but_counts_one_cost_per_draw(monkeypatch):
    with pytest.raises(ValueError):
        cash.report([])
    monkeypatch.setattr(cash, "LAST", cash.START)
    n = len(cash.LABELS)
    t = cash.Trial(cash.START, "2015-09-04", (0,)*n, (2300,)*n, ((("6等", 900), ("5等", 1400)),)*n)
    stream = StringIO()
    cash.export_csv([t], stream)
    rows = list(csv.DictReader(StringIO(stream.getvalue())))
    assert len(rows) == n
    assert rows[0]["当せん口数"] == "2" and rows[0]["等級"] == "6等・5等"
    assert rows[0]["比較費用"] == "1500" and rows[0]["参考収支"] == "800"
