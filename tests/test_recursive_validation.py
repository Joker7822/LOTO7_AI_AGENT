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
