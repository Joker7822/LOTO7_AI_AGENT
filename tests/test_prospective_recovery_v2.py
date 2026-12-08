from datetime import date, datetime
import pytest
from research.prospective_recovery_v2 import seal, monitor, JST

def frozen():
    return seal(707,706,date(2026,12,11),datetime(2026,12,9,tzinfo=JST),[7/37]*37,"a"*64,"b"*64,"0"*64)

def grade(f):
    return dict(target=707,freeze_sha=f["record_sha"],verification="verified_two_result_sources",actual=list(range(1,8)))

def test_neutral():
    f=frozen()
    assert monitor(707,[(f,grade(f))],"a"*64)["current_e_value"] == pytest.approx(1)
    assert not monitor(707,[(f,grade(f))],"a"*64)["production_promotion"]

def test_late():
    with pytest.raises(ValueError):
        seal(707,706,date(2026,12,11),datetime(2026,12,11,tzinfo=JST),[7/37]*37,"a"*64,"b"*64,"0"*64)

def test_tamper_and_gap():
    f=frozen()
    with pytest.raises(ValueError):
        monitor(708,[(f,grade(f))],"a"*64)
    g=grade(f)
    g["verification"]="untrusted"
    with pytest.raises(ValueError):
        monitor(707,[(f,g)],"a"*64)
    f["inclusion"][0]=0.5
    with pytest.raises(ValueError):
        monitor(707,[(f,grade(f))],"a"*64)
