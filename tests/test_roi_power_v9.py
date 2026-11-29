from research.roi_power_v9 import critical,power,P0,digest,verify_manifest,verify_commitment,randomization,required

def test_power():
    assert critical(104)==13
    assert power(104,P0)<=.05
    assert power(104,P0,12)>.05
    n=required(.15,.8)
    assert power(n,.15)>=.8
    assert all(power(i,.15)<.8 for i in range(1,n))

def test_hash():
    x={"a":1,"b":2}; h=digest(x)
    assert verify_manifest({"b":2,"a":1},h)
    assert not verify_manifest({"a":2,"b":2},h)
    t="2026-01-01T00:00:00+00:00"; d="2026-01-02T00:00:00+00:00"
    assert verify_commitment(x,h,t,t,d)
    assert not verify_commitment(x,h,t,d,d)

def test_randomization():
    r=randomization([1,0],[[1,1],[0,0]],100)
    assert r["one_sided_p"]==1 and r["difference"]==0
