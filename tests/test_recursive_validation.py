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
                    evolution=e, random=dict(test=0))
    monkeypatch.setattr(v, "fold", fake)
    report = v.reliability(draws(), [dict(generation=42, expression="uniform")])
    assert "Method: HOLD" in report and "generation IDs): []" in report
    assert "1/12 seeds" in report
