import json
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from dashboard_snapshot_freshness import refresh_required, equivalent_recent


def test_heartbeat_threshold_and_bad_timestamp(tmp_path):
    path = tmp_path / "snapshot.json"
    now = datetime(2026, 11, 26, 6, tzinfo=timezone.utc)
    assert refresh_required(path, now)
    for age, expected in [(0, False), (59, False), (60, True), (180, True), (-6, True)]:
        path.write_text(json.dumps({"version":"loto7-ops-snapshot-v1",
                                    "generated_at_jst":(now-timedelta(minutes=age)).isoformat()}))
        assert refresh_required(path, now) is expected
    for content in ["{}", "not-json", "null",
                    '{"version":"loto7-ops-snapshot-v1","generated_at_jst":"2026-11-26T06:00:00"}']:
        path.write_text(content)
        assert refresh_required(path, now)


def test_exact_evidence_dedup_only_ignores_snapshot_creation_metadata(tmp_path):
    old = tmp_path / "old.json"
    new = tmp_path / "new.json"
    now = datetime(2026, 12, 16, 12, tzinfo=timezone.utc)
    def sample(at, commit):
        return {"version":"loto7-ops-snapshot-v1","generated_at_jst":at.isoformat(),
                "source_commit":commit,"state_hashes_sha256":"a"*64,
                "sources":{"source":{"latest":{"round":707}}},
                "workflows":[{"health":"ok","run_id":1}],
                "r25_oos":{"frozen":0,"graded":0},
                "latest_prediction":{"status":"not_published"},
                "operations_plan":{"source_commit":commit,"snapshot_generated_at_jst":at.isoformat(),
                                   "computed_at_jst":at.isoformat(),"tasks":[]}}
    def save(path,value):
        path.write_text(json.dumps(value))
    prev=sample(now-timedelta(minutes=10),"a"*40)
    candidate=sample(now,"b"*40)
    save(old,prev)
    save(new,candidate)
    assert equivalent_recent(old,new,now)
    for key, value in (
        ("state_hashes_sha256","b"*64),
        ("workflows",[{"health":"block","run_id":2}]),
        ("r25_oos",{"frozen":1,"graded":0}),
        ("latest_prediction",{"status":"published"}),
        ("sources",{"source":{"latest":{"round":708}}}),
    ):
        changed=deepcopy(candidate)
        changed[key]=value
        save(new,changed)
        assert not equivalent_recent(old,new,now)
    changed=deepcopy(candidate)
    changed["operations_plan"]["tasks"]=[{"priority":"block"}]
    save(new,changed)
    assert not equivalent_recent(old,new,now)
    changed=deepcopy(candidate)
    changed["operations_plan"]["source_commit"]="c"*40
    save(new,changed)
    assert not equivalent_recent(old,new,now)
    save(new,candidate)
    assert not equivalent_recent(old,new,now+timedelta(minutes=20))
    assert not equivalent_recent(old,new,now-timedelta(seconds=1))
    new.write_text("not-json")
    assert not equivalent_recent(old,new,now)


def test_recent_snapshot_with_pending_recursive_replay_retries(tmp_path):
    now = datetime(2026, 12, 19, 9, 30, tzinfo=timezone.utc)
    path = tmp_path/"snapshot.json"
    for replay, expected in [(None, True), ({"historical_only": True, "pairs": 72}, False)]:
        path.write_text(json.dumps({"version": "loto7-ops-snapshot-v1",
                                    "generated_at_jst": now.isoformat(),
                                    "method_review": {"recursive": replay}}))
        assert refresh_required(path, now) is expected
