from research.roi_final_audit_v11 import sequential_power,P0
def test_power():
    a=sequential_power((52,104))
    for r in a:
        assert r["crossing_probability"][str(P0)]<=.05
    for k in a[0]["crossing_probability"]:
        assert a[0]["crossing_probability"][k]<=a[1]["crossing_probability"][k]
def test_no_crossing_first_draw():
    assert all(x==0 for x in sequential_power((1,))[0]["crossing_probability"].values())
