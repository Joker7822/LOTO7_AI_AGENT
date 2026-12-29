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
    monkeypatch.setattr(study, "optimize_fifth", lambda base, past: observe(base, past, 5))
    assert list(study.replay(history[::-1])) == [105, 106]
    assert calls[0] == calls[1] == calls[2] and calls[3] == calls[4] == calls[5]
    assert calls[0][1] == [BASE[0]]*104
    assert calls[3][1] == [BASE[0]]*103 + [BASE[1]]
    assert not study.replay(history[1:105])
    with pytest.raises(ValueError):
        study.replay(history + history[:1])


def test_official_report_filters_overlaps_and_checks_grades():
    history = [dict(回別=f"第{i}回", 本数字="1 2 3 4 5 6 7", ボーナス数字="36 37")
               for i in range(1, 106)]
    rows = [dict(predicted_numbers=" ".join(map(str, ticket)), actual_main_numbers="1 2 3 4 5 6 7",
                 actual_bonus_numbers="36 37", grade="1等" if i == 0 else "はずれ")
            for i, ticket in enumerate(BASE)]
    assert study.replay(history, {105: rows}) == {105: [(1, 7)]*4}
    assert not study.replay(history, {105: [rows[0]]*5})
    rows[0]["grade"] = "はずれ"
    assert "集計保留" in study.official_report({105: rows}, history)[0]


def test_fifth_matches_exhaustive_draw_scoring():
    from itertools import combinations
    from random import Random

    rng = Random(710)
    past = [set(rng.sample(range(1, 38), 7)) for _ in range(104)]

    def score(layout):
        return sum(any(len(draw.intersection(ticket)) >= 4 for ticket in layout) for draw in past)

    candidates = [BASE]
    for i, j in combinations(range(5), 2):
        for x in BASE[i]:
            for y in BASE[j]:
                layout = list(BASE)
                layout[i] = tuple(sorted(y if n == x else n for n in BASE[i]))
                layout[j] = tuple(sorted(x if n == y else n for n in BASE[j]))
                candidates.append(tuple(layout))
    assert len(candidates) == 491
    result = study.optimize_fifth(BASE, past)
    assert result == tuple(max(candidates, key=score))
    assert score(result) > score(BASE)
    assert sorted(chain.from_iterable(result)) == list(range(1, 36))


def test_fifth_no_extra_weight_for_five_or_more_hits():
    past = [(1, 2, 3, 4, 8, 15, 22)] * 104
    assert study.optimize_fifth(BASE, past) == tuple(BASE)
    with pytest.raises(ValueError):
        study.optimize_fifth(BASE, past[:-1])
    with pytest.raises(ValueError):
        study.optimize_fifth([BASE[0]] * 5, past)


def test_fifth_paired_counts_ignore_changes_within_grade_band():
    rows = {i: [(before, 0)] * 3 + [(after, 0)]
            for i, (before, after) in enumerate([(7, 5), (6, 4), (5, 6), (5, 1)])}
    assert "特化のみ 2回・元のみ 1回・差 +25.00ポイント" in study.summarize(rows)[-1]


def ranks(*values):
    return [(v, 0) for v in values]


def test_policy_uses_prior_only_and_rebuilds_after_correction():
    rows = {t: ranks(7, 7, 7, 7) for t in range(1, 26)}
    rows[26] = ranks(7, 5, 7, 7)
    assert study.layout_policy(rows)[1] == 1
    rows[27] = ranks(5, 7, 5, 5)
    decisions, next_arm, counts = study.layout_policy(dict(reversed(rows.items())))
    assert decisions[26] == 0 and decisions[27] == 1 and next_arm == 0
    assert counts[1]["loss5"] == counts[1]["gain5"] == 1
    assert study.layout_policy(rows) == (decisions, next_arm, counts)
    rows[26] = ranks(7, 7, 7, 7)
    assert study.layout_policy(rows)[0][27] == 0


def test_policy_guards_total_wins_and_breaks_ties():
    rows = {t: ranks(7, 7, 7, 7) for t in range(1, 25)}
    rows[25] = ranks(6, 5, 5, 5)
    assert study.layout_policy(rows)[1] == 0
    rows[26] = ranks(6, 7, 6, 6)
    assert study.layout_policy(rows)[1] == 2
    rows[27] = ranks(7, 7, 7, 6)
    assert study.layout_policy(rows)[1] == 3
    assert "5等以上特化" in study.policy_report(rows)[-1]


def test_policy_prioritizes_lost_fifth_prizes_and_keeps_thresholds_separate():
    rows = {701: ranks(5, 6, 5, 5), 702: ranks(6, 6, 6, 7)}
    choices, candidate, counts = study.layout_policy(rows)
    assert candidate == 0 and not any(choices.values())
    assert counts[1]["loss5"] == 1 and counts[1]["loss6"] == 0
    assert counts[3]["loss6"] == 1 and counts[3]["loss5"] == 0
    assert "3数字" in study.policy_report(rows)[-1]
    assert "対象なし" in study.policy_report({})[0]


def test_policy_reviews_selector_when_it_trails_baseline():
    rows = {t: ranks(7, 5, 7, 7) for t in range(1, 27)}
    rows[27] = ranks(5, 6, 5, 5)
    assert study.layout_policy(rows)[1] == 1
    assert "自動選択の見直し（5等以上が" in study.policy_report(rows)[-1]
