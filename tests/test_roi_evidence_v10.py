import numpy as np
from research.roi_evidence_v10 import evidence,stopping,complexity,P0,HORIZON

def test_martingale():
    for a in ([],[1,0,1],[0]*20):
        e=np.exp(evidence(a)[-1])
        assert np.isclose(e,P0*np.exp(evidence(a+[1])[-1])+(1-P0)*np.exp(evidence(a+[0])[-1]))
    assert evidence([])[0]==0

def test_stopping():
    assert stopping([1]*20)["first_crossing"] is not None
    assert stopping([0]*HORIZON)["decision"]=="stop_no_superiority"
    assert stopping([])["decision"]=="continue_if_registered"

def test_complexity(tmp_path):
    p=tmp_path/"x.py";p.write_text("def f(x):\n    if x: return 1\n    return 0\n")
    r=complexity(p)
    assert r["functions"]==1 and r["branch_nodes"]==1
