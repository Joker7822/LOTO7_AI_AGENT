import json
from pathlib import Path
from advisory_report_dedup import publish, retain, SPECS


def report(time="2026-12-14T08:00:00+09:00"):
    return {"checked_at_jst":time,"overall":"watch","input_snapshot_sha256":"a"*64,
            "roles":{"risk":{"status":"watch"}},"handoff_tasks":[{"priority":"watch"}]}


def watch(time="2026-12-14T08:00:00+09:00"):
    return {"checked_at_utc":time,"council_checked_at_jst":time,
            "council_report_sha256":"a"*64,"council_semantic_sha256":"b"*64,
            "source_files_sha256":{"guard":"c"*64},"status":"watch","production_modified":False}


def test_council_retains_only_exact_semantics_within_heartbeat():
    old=report()
    assert retain(old,report("2026-12-14T13:59:59+09:00"),"council")
    assert not retain(old,report("2026-12-14T14:00:00+09:00"),"council")
    assert not retain(old,report("2026-12-14T07:59:59+09:00"),"council")
    for changes in ({"overall":"block"},{"input_snapshot_sha256":"d"*64},
                    {"handoff_tasks":[]},{"roles":{"risk":{"status":"ok"}}}):
        assert not retain(old,{**report(),**changes},"council")


def test_watch_requires_complete_semantic_and_raw_council_hashes():
    old=watch()
    fresh={**watch("2026-12-14T08:15:00+09:00"),"council_report_sha256":"f"*64}
    assert retain(old,fresh,"watch")
    for changes in ({"council_semantic_sha256":"e"*64},{"council_semantic_sha256":""},
                    {"source_files_sha256":{}},{"production_modified":True},{"council_report_sha256":""}):
        assert not retain(old,{**fresh,**changes},"watch")


def test_persisted_pair_keeps_old_timestamp_and_repairs_missing_markdown(tmp_path):
    fresh=tmp_path/"fresh"
    saved=tmp_path/"saved"
    fresh.mkdir()
    json_name,md_name,_=SPECS["council"]
    def render(r):
        return json.dumps(r,sort_keys=True)+"\n"
    def put(r):
        (fresh/json_name).write_text(json.dumps(r))
        (fresh/md_name).write_text(render(r))
    put(report())
    assert publish("council",fresh,saved,render)["status"]=="REFRESHED_REPORT"
    before={p:p.read_bytes() for p in saved.iterdir()}
    put(report("2026-12-14T09:00:00+09:00"))
    r=publish("council",fresh,saved,render)
    assert r["status"]=="UNCHANGED_EVIDENCE_RETAINED"
    assert r["actual_check_time"]!=r["saved_report_time"]
    assert before=={p:p.read_bytes() for p in saved.iterdir()}
    (saved/md_name).unlink()
    assert publish("council",fresh,saved,render)["status"]=="REFRESHED_REPORT"


def test_workflows_evaluate_before_dedup_and_preserve_fresh_watch_artifact():
    for name in ("agent_role_council","watch_auto_improvement"):
        w=Path(f".github/workflows/{name}.yml").read_text()
        assert '--out-dir "$FRESH"' in w
        assert w.index('--out-dir "$FRESH"')<w.index("python advisory_report_dedup.py")
        assert w.index("python advisory_report_dedup.py")<w.index("git add --")
    w=Path(".github/workflows/watch_auto_improvement.yml").read_text()
    assert "runner.temp }}/watch-fresh-evidence/watch_auto_improvement_report.json" in w
