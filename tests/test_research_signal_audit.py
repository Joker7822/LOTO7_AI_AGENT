import numpy as np
import pytest
from research_signal_audit import forecasts, replay, NAMES

def history(n):
    rng=np.random.default_rng(13)
    x=np.zeros((n,37),dtype=np.int64)
    for row in x:
        row[rng.choice(37,7,replace=False)]=1
    return x

def test_prefix_invariance_and_warmup():
    x=history(85)
    a=replay(x[:70])
    b=replay(x)
    assert a["rows"]==b["rows"][:69]
    assert b["first_round"]==2 and b["last_round"]==85
    assert all(r["selected"]=="uniform" for r in b["rows"][:52])
    assert all(r["training_rows"]==r["round"]-1 for r in b["rows"])
    assert not b["production_promotion"] and not b["independent_prospective_evidence"]

def test_probability_constraints_and_int64():
    x=np.tile(history(1),(706,1))
    p=forecasts(x)
    assert p.shape==(len(NAMES),37)
    np.testing.assert_allclose(p.sum(axis=1),7)
    assert np.all((p>0)&(p<1))
    assert p[-1].max()>0.8

def test_uniform_edge_and_invalid_data():
    x=history(4)
    r=replay(x)
    assert r["overall"]["mean_log_edge"]["uniform"]==pytest.approx(0)
    assert r["overall"]["mean_brier_improvement"]["uniform"]==pytest.approx(0)
    x[1]=0
    with pytest.raises(ValueError):
        replay(x)
