import json
from pathlib import Path

import pytest
import observation_priorities as obs
from priority_binding import observation_matches


@pytest.fixture
def root(tmp_path, monkeypatch):
    out = tmp_path / "loto7_agent_output"
    out.mkdir()
    (tmp_path / "loto7.csv").write_bytes(b"draw")
    (out / "source_validation.json").write_text("{}")
    (out / "research_cycle_guard.json").write_text("{}")
    (out / "research_verified_publications.json").write_text(json.dumps(
        dict(automatic_adoption=False, production_changed=False, future_registry_changed=False)))
    sha = obs.digest(b"draw")
    monkeypatch.setattr(obs, "check", lambda root: dict(
        latest_resolved_round=707, research_mode="WAIT_FOR_NEW_DATA", status=obs.BLOCK,
        source_trusted=True, draw_csv_sha256=sha, guard_data_sha256=sha,
        new_optimizer_trials_authorized=False))
    monkeypatch.setattr(obs, "audit", lambda root: (dict(
        legacy_status=obs.BLOCK, latest=707, status="WAITING_FOR_RESULT", pending_target=708), None))
    return tmp_path


@pytest.mark.parametrize("name", ["source_validation.json", "research_verified_publications.json",
                                  "research_cycle_guard.json", "loto7.csv"])
def test_input_drift(root, name):
    out = root / "loto7_agent_output"
    obs.run(root)
    q = json.loads((out / obs.QUEUE).read_bytes())
    assert observation_matches(root, q)
    p = (root if name == "loto7.csv" else out) / name
    p.write_bytes(p.read_bytes()+b" ")
    assert not observation_matches(root, q)


def test_sync_is_idempotent_and_refreshes_only_queue(root):
    out = root / "loto7_agent_output"
    assert obs.run(root, after_bibliography=True) == "UPDATED"
    queue = out / obs.QUEUE
    before = queue.read_bytes()
    assert obs.run(root) == "UNCHANGED"
    assert queue.read_bytes() == before
    pub = out / "research_verified_publications.json"
    pub.write_bytes(pub.read_bytes()+b"\n")
    protected = {p:p.read_bytes() for p in root.rglob("*") if p.is_file() and p.name not in (obs.QUEUE,obs.REPORT)}
    assert obs.run(root, after_bibliography=True) == "UPDATED"
    assert queue.read_bytes() != before
    assert observation_matches(root, json.loads(queue.read_bytes()))
    assert all(p.read_bytes()==v for p,v in protected.items())


def test_ineligible_does_not_replace_queue(root, monkeypatch):
    obs.run(root)
    p = root / "loto7_agent_output" / obs.QUEUE
    old = p.read_bytes()
    monkeypatch.setattr(obs, "check", lambda root: {"status":"WAIT_FOR_INDEPENDENT_SOURCE"})
    assert obs.run(root, after_bibliography=True) == "DEFERRED"
    assert p.read_bytes() == old
    with pytest.raises(ValueError):
        obs.run(root)


def test_no_reverse_trigger():
    w = (Path(__file__).resolve().parents[1]/".github/workflows/online_literature_auto_verify.yml").read_text()
    triggers = w.split("permissions:",1)[0]
    assert "research_autonomy_priority_queue.json" not in triggers
    assert "workflow_run:" not in triggers
    assert "gh workflow run" not in w
    assert w.index("after_bibliography=True") < w.index("git push origin HEAD:main")


def test_grade_invalidates_same_draw_queue(root, monkeypatch):
    out = root / "loto7_agent_output"
    forward = dict(legacy_status=obs.BLOCK, latest=707, status="READY_TO_GRADE", pending_target=707)
    monkeypatch.setattr(obs, "audit", lambda root: (forward, None))
    obs.run(root)
    old = json.loads((out / obs.QUEUE).read_bytes())
    path = out / "science_recovery_v2_708.json"
    path.write_text("{}")
    assert not observation_matches(root, old)
    forward.update(status="WAITING_FOR_RESULT", pending_target=708)
    assert obs.run(root) == "UPDATED"
    fresh = json.loads((out / obs.QUEUE).read_bytes())
    assert observation_matches(root, fresh)
    assert "第708回" in fresh["tasks"][1]["title"]
    path.write_text("{ }")
    assert not observation_matches(root, fresh)
    path.unlink()
    assert not observation_matches(root, fresh)
