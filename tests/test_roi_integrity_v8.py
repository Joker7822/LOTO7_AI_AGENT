from math import comb
from research.roi_integrity_v8 import theory,classify,protocol,tail

def test_theory():
    p=theory()
    assert p["7"]==5/comb(37,7)
    assert 0<p["5"]<p["4"]<p["3"]<1

def test_missing():
    assert classify({"1等口数":"該当なし","1等当選金額":"該当なし"},"1等")=="counterfactual_no_public_winner"
    assert classify({},"1等")=="unknown_public_amount"
    assert classify({"1等当選金額":"1,000円"},"1等")=="known"

def test_protocol():
    p=protocol()
    assert p["proposed_last"]-p["proposed_first"]+1==p["fixed_n"]
    assert p["verified_rounds"]==0 and not p["production_promotion"]
    assert abs(tail(1,2,.5)-.75)<1e-12
