import numpy as np
from research.roi_statistical_v7 import adjust,nested,null_tests

def history():
    rng=np.random.default_rng(7)
    h=np.zeros((270,37),dtype=np.int8)
    for row in h: row[rng.choice(37,7,replace=False)]=1
    return h

def test_adjust():
    h,b=adjust([.01,.04,.03])
    assert np.allclose(h,[.03,.06,.06])
    assert np.allclose(b,[.03,.04,.04])

def test_nested_future_isolation():
    h=history()
    a,_=nested(h)
    h[-1]=np.roll(h[-1],1)
    b,_=nested(h)
    assert a[:-1]==b[:-1]
    assert a[-1][:2]==b[-1][:2]

def test_null():
    r=null_tests(history(),reps=9)
    assert [x["tests"] for x in r["families"]]==[37,666,7770]
    assert .1<=r["global_mc_p"]<=1


def test_exact_binomial():
    from research.roi_statistical_v7 import binomial_pvalues
    assert np.allclose(binomial_pvalues(4,.5),[.125,.625,1,.625,.125])
    assert np.allclose(binomial_pvalues(2,.2),[1,.36,.04])
