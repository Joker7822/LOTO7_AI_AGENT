import numpy as np
import pytest

import recursive_validation as v


def draws():
    rng = np.random.default_rng(719)
    x = np.zeros((160,37), dtype=np.int8)
    for row in x:
        row[rng.choice(37,7,replace=False)] = 1
    return x


def test_future_changes_cannot_change_selected_expression_or_training_score():
    x = draws()
    original = v.fold(x,136,12)
    x[136:] = np.roll(x[136:],1,axis=1)
    changed = v.fold(x,136,12)
    for method in ("evolution","random"):
        assert changed[method]["formula"] == original[method]["formula"]
        assert changed[method]["train"] == original[method]["train"]
    assert original["train"] == [113,136] and original["test"] == [137,144]


def test_disjoint_windows_and_replay_without_any_checkpoint(monkeypatch):
    def forbidden(*args):
        raise AssertionError("live archive or writer accessed")
    monkeypatch.setattr(v.rt,"reload_checkpoint",forbidden)
    monkeypatch.setattr(v.rt,"atomic",forbidden)
    result = v.diagnose(draws(),[],8)
    assert [r["test"] for r in result["folds"]] == [[137,144],[145,152],[153,160]]
    assert result == v.diagnose(draws(),[],8)
    assert result["promotion_authorized"] is False
    assert result["gap"] == pytest.approx(result["train"] - result["test"])


def test_unequal_search_rejected(monkeypatch):
    monkeypatch.setattr(v.rt,"random_expr",lambda rng: "uniform")
    with pytest.raises(ValueError,match="unequal"):
        v.select(draws(),True,4)
    with pytest.raises(ValueError,match="budget"):
        v.select(draws(),True,65)


def test_unstable_or_failed_method_has_no_shortlist(monkeypatch):
    monkeypatch.setattr(v,"screen",lambda *_:[(1,0.01,True),(2,-0.01,False)])
    def result(delta):
        return dict(evolution=dict(train=1,test=delta,gap=1-delta),random=dict(test=0.2))
    monkeypatch.setattr(v,"fold",lambda *args:result(0.1))
    assert v.diagnose(draws(),[])["shortlist"] == []
    monkeypatch.setattr(v,"fold",lambda *args:result(0.3))
    data = v.diagnose(draws(),[])
    assert data["shortlist"] == [1] and not data["promotion_authorized"]


def test_small_or_invalid_windows_fail_closed():
    with pytest.raises(ValueError,match="split"):
        v.fold(draws(),123)
    with pytest.raises(ValueError,match="split"):
        v.fold(draws(),153)


def test_conditional_median_interval():
    assert v.median_band(range(12)) == (2, 5.5, 9)
    for bad in (range(11), [np.nan]*12):
        with pytest.raises(ValueError):
            v.median_band(bad)


def test_seeded_replay_is_prefix_only():
    x = draws()
    prior = v.fold(x, 136, 12, 7)
    x[136:] = np.roll(x[136:], 1, axis=1)
    changed = v.fold(x, 136, 12, 7)
    assert all(prior[k]["formula"] == changed[k]["formula"] for k in ("random", "evolution"))
    assert v.fold(x, 136, 12, 0) == v.fold(x, 136, 12)


def test_positive_block_dependent_on_one_draw_is_rejected():
    values = np.ones(24)
    assert v.robust_blocks(values)
    values[:8] = [-1]*7 + [8]
    assert not v.robust_blocks(values)


def test_null_budgets_share_seven_number_history(monkeypatch):
    seen = []
    def pick(prefix, random_only, budget):
        assert not random_only and np.all(prefix.sum(axis=1) == 7)
        seen.append((prefix.tobytes(), budget))
        return dict(expression="uniform", assessment=dict(mean_log_edge_vs_uniform=0))
    monkeypatch.setattr(v, "select", pick)
    monkeypatch.setattr(v, "NULL_RUNS", 2)
    counts = v.null_panel(160)
    assert seen[0][0] == seen[1][0] != seen[2][0] == seen[3][0]
    assert [b for _, b in seen] == [16, 64]*2
    assert all(len(pairs) == 2 for pairs in counts.values())


def test_seed_gate_overrides_successful_first_replay(monkeypatch):
    monkeypatch.setattr(v, "screen", lambda *_: [(42, 1, True)])
    monkeypatch.setattr(v, "null_panel", lambda *_: {16: [(1, 0)], 64: [(2, 0)]})
    monkeypatch.setattr(v, "edges", lambda *_: np.ones(24))
    def fake(x, end, budget, trial=0):
        e = dict(train=1, test=1 if not trial else -1, gap=0)
        return dict(train=[end-23, end], test=[end+1, end+8], budget=budget,
                    evolution=e, random=dict(test=0), without=dict.fromkeys(v.rt.FAMILIES, 0))
    monkeypatch.setattr(v, "fold", fake)
    monkeypatch.setattr(v, "refit_report", lambda *_: [])
    report = v.reliability(draws(), [dict(generation=42, expression="uniform")])
    assert "Method: HOLD" in report and "generation IDs): []" in report
    assert "1/12 seeds" in report


def test_feature_ablation_keeps_formula_and_neutralizes_both_frequency_inputs(monkeypatch):
    monkeypatch.setattr(v, "select", lambda *args: dict(
        expression="hot20", assessment=dict(mean_log_edge_vs_uniform=0)))
    x = draws()
    row = v.fold(x, 136)
    assert abs(row["without"]["frequency20"]) < 1e-12
    assert row["without"]["frequency80"] == row["evolution"]["test"]
    assert row["without"]["frequency20"] != row["evolution"]["test"]
    assert set(row["without"]) == set(v.rt.FAMILIES)


def test_feature_panel_ranking_consistency_and_coverage():
    panel = [[dict(test=[end+1, end+8], evolution=dict(test=0.),
                   without=dict(frequency20=-1, frequency80=-1, recency=1,
                                interval=int(i < 6), cooccurrence=0))
              for end in (136,144,152)] for i in range(12)]
    rows = v.feature_audit(panel, 160)
    assert [a["name"] for a in rows[:2]] == ["frequency20", "frequency80"]
    by_name = {a["name"]: a for a in rows}
    assert rows[0]["status"] == "RETEST"
    assert by_name["recency"]["status"] == "CHECK_REMOVAL"
    assert by_name["interval"]["status"] == "NEGATIVE_MEANS"
    assert by_name["interval"]["losses"] == "6/6/6"
    assert by_name["cooccurrence"]["status"] == "NO_CHANGE"
    assert by_name["recency"]["priority"] == 0
    with pytest.raises(ValueError):
        v.feature_audit(panel[:-1], 160)
    with pytest.raises(ValueError):
        v.feature_audit(panel, 161)
    panel[0][0]["without"]["interval"] = np.nan
    with pytest.raises(ValueError):
        v.feature_audit(panel, 160)


def test_frequency_exclusion_precedes_identity_and_assessment(monkeypatch):
    seen = []
    identity = v.rt.candidate_identity
    def check(expr):
        seen.append(expr)
        return identity(expr)
    monkeypatch.setattr(v.rt, "candidate_identity", check)
    monkeypatch.setattr(v.rt, "alter", lambda *args: "(hot20 + cold20 + hot80 + gap)")
    candidate = v.select(draws(), False, 2, exclude=("frequency20", "frequency80"))
    assert "(uniform + uniform + uniform + gap)" in seen
    assert not any(name in expr for expr in seen+[candidate["expression"]]
                   for name in ("hot20", "cold20", "hot80"))
    with pytest.raises(ValueError):
        v.select(draws(), False, 2, exclude=("unknown",))
    with pytest.raises(ValueError):
        v.rt._search(draws(), {}, None, 1, 0, exclude_families=("frequency20",))


def test_restricted_selection_uses_only_prefix(monkeypatch):
    x = draws()
    def capture(prefix, random_only, budget, trial, *, exclude):
        assert len(prefix) == 136 and not random_only
        assert budget == 64 and trial == 6 and exclude == ("frequency80",)
        return dict(expression="uniform")
    monkeypatch.setattr(v, "select", capture)
    assert abs(v.restricted_score(x, 136, 6, ("frequency80",))) < 1e-12


def test_paired_refit_gain_and_invalid_scores(monkeypatch):
    rows = [dict(train=[end-23, end], evolution=dict(test=-0.5), random=dict(test=0.25),
                 without=dict(frequency20=-0.1, frequency80=0.), both_off=-0.3)
            for end in (136,144,152)]
    monkeypatch.setattr(v, "restricted_score", lambda *args: 0.125)
    lines = v.refit_report(draws(), [rows]*12)
    assert len([line for line in lines if "12/12/12" in line]) == 3
    assert " -0.30000000 | +0.12500000 | +0.62500000 | -0.12500000 " in lines[-1]
    monkeypatch.setattr(v, "restricted_score", lambda *args: np.nan)
    with pytest.raises(ValueError):
        v.refit_report(draws(), [rows]*12)


def test_subset_panel_counts_and_no_future_inputs():
    import production_subset32 as p
    x = np.tile(draws(), (2, 1))
    before = v.subset_scores(x)
    assert before.shape == (32, 15)
    assert len(set(map(p.subset_name, p.MASKS))) == 32
    x[-8:] = np.roll(x[-8:], 1, axis=1)
    np.testing.assert_array_equal(v.subset_scores(x)[:, :-1], before[:, :-1])
    actual = p.probabilities(x)
    for m in p.MASKS[1:]:
        expr = f"({p.subset_name(m)}) / {bin(m).count('1')}"
        expected = v.rt._window_inclusion([v.rt.feature_vectors(x)], expr)[0]
        np.testing.assert_allclose(actual[m], expected, atol=1e-12, rtol=0)
    means = np.zeros(32)
    means[3] = 1.
    pairs = list(v.pair_effects(means))
    assert len(pairs) == 10 and pairs[0] == (3, 1., .125, True)
    assert "Production no20 replay mean" in v.subset_report(x)
    with pytest.raises(ValueError):
        v.subset_scores(draws())
