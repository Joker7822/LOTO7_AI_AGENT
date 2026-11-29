import numpy as np
from research.roi_probability_v6 import weights, select

def test_shrinkage():
    h=np.zeros((208,37))
    h[:,:7]=1
    s,p=weights(h)
    assert np.isclose(s.sum(),7)
    assert np.all(s>0)
    assert np.all(p>0)
    assert np.allclose(p,p.T)

def test_portfolio():
    rng=np.random.default_rng(42)
    h=np.zeros((208,37))
    for row in h:
        row[rng.choice(37,7,replace=False)]=1
    start=np.arange(1,36).reshape(5,7).tolist()
    a,changed=select(h,start)
    assert len(a)==5 and all(len(t)==7 for t in a)
    assert sorted(n for t in a for n in t)==list(range(1,36))
    assert (a,changed)==select(h.copy(),start)
