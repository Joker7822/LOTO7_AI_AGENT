from itertools import chain
from pathlib import Path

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


def test_same_final_plan_a_seats_and_prior_only(monkeypatch):
    from research import bonus_pair_replay as paired
    history = [dict(回別=f"第{i}回", 本数字="1 2 3 4 5 6 7", ボーナス数字="36 37")
               for i in range(1, 127)]
    history[124]["本数字"] = "8 9 10 11 12 13 14"
    calls = []

    def fixture(rows):
        assert len(rows) == 126
        for target in (125, 126):
            yield target, {"bonus": BASE, "base": None}, {"bonus": dict(won=1, ge4=1, ge5=1)}

    def observe(base, past, size):
        calls.append((base, past))
        return base

    monkeypatch.setattr(paired, "replay", fixture)
    monkeypatch.setattr(study, "optimize", observe)
    monkeypatch.setattr(study, "optimize_fifth", lambda base, past: observe(base, past, 5))
    assert list(study.replay(history)) == [125, 126]
    assert calls[0] == calls[1] == calls[2] == (BASE, [BASE[0]]*104)
    assert calls[3] == calls[4] == calls[5] == (BASE, [BASE[0]]*103 + [BASE[1]])
    assert not study.replay(history, {})
    with pytest.raises(ValueError):
        study.replay(history[::-1])
    with pytest.raises(ValueError):
        study.replay(history + history[:1])


def test_real_prefix_uses_bonus_pair_and_control_only_on_request(monkeypatch):
    from research import bonus_pair_replay as paired
    from random import Random
    rows = study.read_csv(Path("loto7.csv"))[:125]
    _, arms, _ = next(paired.replay(rows))
    assert arms["bonus"] != arms["base"]
    observed = []
    compare = study._compare

    def record(base, *args):
        observed.append(base)
        return compare(base, *args)

    monkeypatch.setattr(study, "_compare", record)
    original, rates = study.historical_study(rows)
    assert observed == [arms["bonus"]]
    main, bonus = study._draws(rows)[125]
    pool = set().union(*observed[0])
    assert rates == {125: study.random_layout_rate(len(pool.intersection(main)), len(pool.intersection(bonus)))}
    changed = rows[:-1] + [dict(rows[-1], 本数字="01 02 03 04 05 06 07", ボーナス数字="36 37")]
    study.historical_study(changed)
    assert observed[1] == observed[0]
    monkeypatch.setattr(paired, "replay", lambda rows: iter(()))
    with pytest.raises(ValueError, match="incomplete"):
        study.replay(rows)
    control, _ = study.historical_study(rows, random_control=True)
    assert list(control) == list(original) == [125]
    assert list(chain.from_iterable(observed[-1])) == Random(125).sample(range(1, 38), 35)


def test_historical_limit_and_pool_integrity(monkeypatch):
    from research import bonus_pair_replay as paired
    # Exercise the 708/709 boundary even in CI's pinned 699-draw checkout.
    rows = [dict(回別=f"第{i}回", 本数字="1 2 3 4 5 6 7", ボーナス数字="36 37")
            for i in range(1, 709)]
    rows.append({})  # Any attempt to parse the first live draw must fail.
    called = []

    def stop_after_check(prefix):
        called.append(len(prefix))
        return iter(())

    monkeypatch.setattr(paired, "replay", stop_after_check)
    with pytest.raises(ValueError, match="incomplete"):
        study.replay(rows)
    assert called == [708]
    monkeypatch.setattr(study, "optimize_fifth", lambda base, prior: [(*base[0][:-1], 36), *base[1:]])
    with pytest.raises(ValueError, match="changed"):
        study._compare(BASE, BASE[:1]*104, BASE[0], (36, 37))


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
    rows = {t: ranks(7, 7, 7, 7) for t in range(1, 17)}
    rows.update({t: ranks(7, 5, 7, 7) for t in range(17, 27)})
    assert study.layout_policy(rows)[1] == 1
    rows[27] = ranks(5, 7, 5, 5)
    decisions, next_arm, counts = study.layout_policy(dict(reversed(rows.items())))
    assert decisions[26] == 0 and decisions[27] == 1 and next_arm == 0
    assert counts[1]["loss6"] == 1 and counts[1]["gain6"] == 10
    assert study.layout_policy(rows) == (decisions, next_arm, counts)
    rows[26] = ranks(7, 7, 7, 7)
    assert study.layout_policy(rows)[0][27] == 0


def test_one_win_or_a_grade_upgrade_cannot_trigger_switch():
    rows = {t: ranks(7, 7, 7, 7) for t in range(1, 26)}
    rows[26] = ranks(7, 5, 7, 7)
    assert study.layout_policy(rows)[1] == 0
    rows.update({t: ranks(6, 5, 6, 6) for t in range(27, 80)})
    assert study.layout_policy(rows)[1] == 0
    assert "元の配置を維持" in study.policy_report(rows)[-1]
    with pytest.raises(ValueError):
        study.layout_policy({1: ranks(7, 5, 7)})


def test_policy_prioritizes_any_prize_then_fifth_then_declared_order():
    rows = {t: ranks(7, 6, 5, 5) for t in range(1, 26)}
    assert study.layout_policy(rows)[1] == 0
    rows[26] = ranks(7, 6, 5, 5)
    assert study.layout_policy(rows)[1] == 2
    rows[27] = ranks(7, 6, 7, 7)
    assert study.layout_policy(rows)[1] == 1
    assert "3数字" in study.policy_report(rows)[-1]


@pytest.mark.parametrize("grade", [4, 5])
def test_policy_guards_higher_grades(grade):
    rows = {t: ranks(7, 6, 7, 7) for t in range(1, 27)}
    rows[27] = ranks(grade, grade+1, grade, grade)
    _, candidate, counts = study.layout_policy(rows)
    assert counts[1]["gain6"] == 26 and counts[1]["loss6"] == 0
    assert counts[1][f"loss{grade}"] == 1
    assert candidate == 0


@pytest.mark.parametrize("window", [26, 52, 104])
@pytest.mark.parametrize("original,alternative", [(6, 7), (5, 6)])
def test_window_regression_veto_even_with_strong_cumulative_record(window, original, alternative):
    rows = {t: ranks(7, 5, 7, 7) for t in range(1, 40)}
    rows[40] = ranks(original, alternative, original, original)
    rows.update({t: ranks(7, 7, 7, 7) for t in range(41, 40+window)})
    _, candidate, counts = study.layout_policy(rows)
    assert study._supported(counts[1]) and candidate == 0
    rows[40+window] = ranks(7, 7, 7, 7)
    assert study.layout_policy(rows)[1] == 1


def test_policy_separates_losses_and_reports_actual_choice_regressions():
    rows = {701: ranks(5, 6, 5, 5), 702: ranks(6, 6, 6, 7)}
    choices, candidate, counts = study.layout_policy(rows)
    assert candidate == 0 and not any(choices.values())
    assert counts[1]["loss5"] == 1 and counts[1]["loss6"] == 0
    assert counts[3]["loss6"] == 1 and counts[3]["loss5"] == 0
    assert "あと24回" in study.policy_report(rows)[-1]
    assert "対象なし" in study.policy_report({})[0]
    rows = {t: ranks(7, 5, 7, 7) for t in range(1, 27)}
    rows[27] = ranks(5, 6, 5, 5)
    assert study.layout_policy(rows)[1] == 1
    assert "自動選択の見直し（5等以上が" in study.policy_report(rows)[-1]
