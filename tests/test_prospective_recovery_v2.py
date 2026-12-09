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

def test_initial_persistence(tmp_path, monkeypatch):
    import json
    from research import science_recovery_v2 as science
    (tmp_path / "loto7_agent_output").mkdir()
    payload = {"target_round": 707, "research_only": True}
    record = dict(payload, sha256=science.digest(payload))
    monkeypatch.setattr(science, "INITIAL_SHA", record["sha256"])
    monkeypatch.setattr(science, "prepare", lambda root, now: record)
    assert science.persist_initial(tmp_path, None) == record
    path = tmp_path / "loto7_agent_output" / "science_recovery_v2_initial.json"
    original = path.read_bytes()
    assert json.loads(original) == record
    monkeypatch.setattr(science, "prepare", lambda *args: pytest.fail("must not regenerate"))
    assert science.persist_initial(tmp_path, None) == record
    assert path.read_bytes() == original
    path.write_text("{}")
    with pytest.raises((ValueError, KeyError)):
        science.persist_initial(tmp_path, None)

def test_successor_requires_verified_grade(tmp_path, monkeypatch):
    from research import science_recovery_v2 as science
    monkeypatch.setattr(science, "grade_initial", lambda root: {"status": "waiting_for_result"})
    with pytest.raises(ValueError, match="first result not verified"):
        science.prepare_successor(tmp_path, datetime.now(JST))

def test_successor_links_original(tmp_path, monkeypatch):
    from research import science_recovery_v2 as science
    first = {"record_sha": "a"*64, "manifest_sha": "b"*64}
    monkeypatch.setattr(science, "grade_initial", lambda root: {"status": "graded", "grade": {"target": 707}})
    monkeypatch.setattr(science, "persist_initial", lambda *args: {"sequential_freeze": first})
    def prepare(root, now, previous_sha):
        assert previous_sha == first["record_sha"]
        return {"target_round": 708, "sequential_freeze": {"manifest_sha": first["manifest_sha"]}}
    monkeypatch.setattr(science, "prepare", prepare)
    assert science.prepare_successor(tmp_path, datetime.now(JST))["next_freeze"]["target_round"] == 708
