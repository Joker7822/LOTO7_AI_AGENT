import csv
from collections import Counter
from io import StringIO
from itertools import combinations, product
from math import comb
from pathlib import Path
from random import Random

import pytest

from pair_layout_probability import fair_win_rate, random_layout_rate
from research import overlap_probability as prob
from research import overlap_study as study

BASE = [tuple(range(i, i+7)) for i in range(1, 36, 7)]


def test_same_plan_a_pool_with_exact_multiplicities_and_unique_tickets():
    ranking = list(range(1, 38))
    Random(17).shuffle(ranking)
    prior = ranking.copy()
    for arm in prob.ARMS:
        tickets = study.make_layout(BASE, ranking, arm)
        counts = Counter(x for t in tickets for x in t)
        selected = [x for x in ranking if x <= 35][:arm[1]]
        assert set(counts) == set(selected)
        assert len(set(tickets)) == 5 and all(len(set(t)) == 7 for t in tickets)
        if arm[0] == "base":
            assert tickets == tuple(BASE)
        elif arm[0] == "pairs":
            assert [counts[x] for x in selected].count(2) == 35-arm[1]
            assert all(len(set(a).intersection(b)) <= 2 for a, b in combinations(tickets, 2))
        else:
            shared = {32: [4], 30: [5, 2], 25: [5, 5, 3], 20: [5, 5, 5, 4]}
            assert [counts[x] for x in selected if counts[x] > 1] == shared[arm[1]]
    assert ranking == prior and BASE[0] == tuple(range(1, 8))
    with pytest.raises(ValueError):
        study.make_layout(BASE, ranking[1:], ("base", 35))
    with pytest.raises(ValueError):
        study.make_layout([BASE[0]]*5, ranking, ("pairs", 32))
    with pytest.raises(ValueError):
        study.make_layout(BASE, ranking, ("pairs", 21))


def test_baseline_matches_independent_conditional_dp_including_bonuses():
    for m, b in prob.RETAINED:
        c = prob.conditional(("base", 35), m, b)
        assert c.total == comb(35, m)*comb(35-m, b)
        assert c.any_win/c.total == pytest.approx(random_layout_rate(m, b), abs=1e-15)
    baseline = prob.exact(("base", 35))
    assert baseline.any_win / baseline.total == pytest.approx(fair_win_rate(), abs=1e-15)
    assert baseline.multiple == 7_203_000
    with pytest.raises(ValueError):
        prob.conditional(("base", 35), 5, 0)


def test_exact_mass_upper_tail_and_invariant_number_of_winning_tickets():
    # Count one fixed ticket independently, then use linearity of expectation.
    one = sum(comb(7, m)*comb(30, 7-m)*435 for m in range(4, 8))
    one += comb(7, 3)*comb(30, 4)*(435-comb(26, 2))
    baseline = prob.exact(("base", 35))
    for arm in prob.ARMS:
        a = prob.exact(arm)
        assert a.total == comb(37, 7)*435 == 4_478_530_320
        assert sum(i*n for i, n in enumerate(a.winners)) == 5*one
        assert a.upper[0] == 5*435
        assert a.upper[1] == 5*(435+7*30*29)
        assert a.upper[2] == 5*(1+7*30)*435
        assert a.any_win <= baseline.any_win
        assert all(x<=y for x, y in zip(a.upper, baseline.upper))
        assert list(a.upper) == sorted(a.upper)
        if arm[0] == "pairs":
            assert a.upper[3] == baseline.upper[3]
    # Independent direct enumeration of all 10,295,472 main sets for the extreme design.
    assert prob.exact(("shared", 20)).winners == (
        3_834_973_506, 491_869_488, 105_753_936, 33_602_904, 8_897_202, 3_433_284)


def test_one_shared_bonus_can_award_two_tickets_but_never_twice_per_ticket():
    # Main counts are already known. Two of four bonus slots have mask 3 (both tickets).
    assert prob._bonus_histogram((0, 3), (2, 2), 3, 2) == {0: 1, 2: 5}
    assert prob._bonus_histogram((1, 2), (1, 1), 3, 2)[2] == 1
    main = (1, 2, 3, 8, 9, 10, 36)
    bonus = (4, 37)
    tickets = [BASE[0], (4, 8, 9, 10, 11, 12, 13), *BASE[2:]]
    payouts = [0, 1000, 1500, 6000, 500000, 6000000, 100000000]
    assert study.score(tickets, main, bonus, payouts) == study.Result((6, 6), 2000)
    payouts[1] = -1
    with pytest.raises(ValueError, match="missing"):
        study.score(tickets, main, bonus, payouts)


def test_disjoint_upper_bound_monotonicity_and_exchange_identity():
    main, bonus = tuple(range(1, 8)), (8, 9)
    for m, b in product(range(7), range(3)):
        if m+b > 6:
            continue
        fixed = main[:m] + bonus[:b] + tuple(range(10, 16-m-b))
        ranks = []
        for x in [37] + ([9] if b < 2 else []) + [7]:
            grade = study.grade_ticket(fixed+(x,), main, bonus)[2]
            ranks.append(7 if grade == "はずれ" else int(grade[0]))
        assert ranks == sorted(ranks, reverse=True)
    for (a, A), (b, B) in product(((0, 0), (0, 1), (1, 1)), repeat=2):
        change = (A | b) + (a | B) - (A | B) - (a | b)
        assert change == (A-a)*(B-b) >= 0


def test_real_plan_prefix_choices_do_not_use_target_or_future(monkeypatch):
    rows = study.read_csv(Path("loto7.csv"))[:125]
    monkeypatch.setattr(study, "LAST", 125)
    seen = []
    original = study.make_layout

    def capture(*args):
        layout = original(*args)
        seen.append(layout)
        return layout

    monkeypatch.setattr(study, "make_layout", capture)
    first = study.replay(rows + [None])
    alternate = dict(rows[-1], 本数字="01 02 03 04 05 06 07", ボーナス数字="08 09",
                     **{f"{g}等当選金額": "900円" for g in range(1, 7)})
    study.replay(rows[:-1] + [alternate])
    assert len(seen) == 18 and seen[:9] == seen[9:]
    stream = StringIO()
    study.export_csv(first, stream)
    records = list(csv.DictReader(StringIO(stream.getvalue())))
    assert len(records) == 9 and all(row["比較費用"] == "1500" for row in records)
    with pytest.raises(ValueError, match="full paired"):
        study.tables([])
