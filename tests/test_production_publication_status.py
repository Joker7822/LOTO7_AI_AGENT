import csv
import hashlib
import json
from datetime import datetime
from production_publication_status import inspect, JST

def setup(root,published=False):
    out=root/"loto7_agent_output"
    out.mkdir()
    (root/"loto7.csv").write_bytes(b"fixture")
    digest=hashlib.sha256(b"fixture").hexdigest()
    def write(name,obj):
        (out/name).write_text(json.dumps(obj),encoding="utf-8")
    write("source_validation.json",dict(status="ok",verification="verified_two_result_sources",
        latest={"round":707,"date":"2026-12-11"},verification_provenance={"draw_csv_sha256":digest},sources={"official_schedule":{"round":708,"date":"2026-12-18"}}))
    model="baseline-5fdb8dc2ad+production-ai-ranked35-roi-cooccurrence-v4"
    state=dict(published=published,target_round="第708回" if published else "第706回",
        published_at_jst="2026-12-18T13:05:00+09:00" if published else "2026-12-04T16:55:00+09:00",
        ticket_policy="production-ai-ranked35-roi-cooccurrence-v4",model_version=model,data_sha256=digest)
    write("weekly_production_prediction_state.json",state)
    columns="prediction_id,prediction_created_at_jst,base_round,target_round,target_draw_date_estimate,ticket,predicted_numbers,model_version,data_sha256".split(",")
    with (out/"predictions.csv").open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=columns)
        w.writeheader()
        if published:
            for i in range(5):
                w.writerow(dict(prediction_id=str(i),prediction_created_at_jst=state["published_at_jst"],
                    base_round="第707回",target_round="第708回",target_draw_date_estimate="2026-12-18",
                    ticket=i+1,predicted_numbers=" ".join(str(n) for n in range(i*7+1,i*7+8)),
                    model_version=model,data_sha256=digest))
    (out/"prediction_corrections.csv").write_text("prediction_id,action\n",encoding="utf-8")
    return out

def clock(h,m=0,day=18):
    return datetime(2026,12,day,h,m,tzinfo=JST)

def test_schedule_and_cutoff(tmp_path):
    setup(tmp_path)
    assert inspect(tmp_path,clock(12,59))["status"]=="SKIPPED_OUTSIDE_WINDOW"
    assert inspect(tmp_path,clock(13))["status"]=="NEEDS_PUBLICATION"
    assert inspect(tmp_path,clock(16,45))["status"]=="NEEDS_PUBLICATION"
    assert inspect(tmp_path,clock(17))["status"]=="MISSED_DEADLINE"
    assert inspect(tmp_path,clock(14,day=19))["status"]=="SKIPPED_OUTSIDE_WINDOW"

def test_verified_and_invalidated(tmp_path):
    out=setup(tmp_path,True)
    assert inspect(tmp_path,clock(13,10))["status"]=="VERIFIED_PUBLISHED"
    assert inspect(tmp_path,clock(17,1))["ticket_count"]==5
    (out/"prediction_corrections.csv").write_text("prediction_id,action\n1,invalidate\n")
    assert inspect(tmp_path,clock(14))["status"]=="BLOCKED_INCONSISTENT"

def test_state_only_and_orphan_ledger_fail_closed(tmp_path):
    out=setup(tmp_path,True)
    p=out/"weekly_production_prediction_state.json"
    s=json.loads(p.read_text())
    s["published"]=False
    p.write_text(json.dumps(s))
    assert inspect(tmp_path,clock(14))["status"]=="BLOCKED_INCONSISTENT"
    s["published"]=True
    p.write_text(json.dumps(s))
    p=out/"predictions.csv"
    p.write_text(p.read_text().splitlines()[0]+"\n")
    assert inspect(tmp_path,clock(14))["status"]=="BLOCKED_INCONSISTENT"

def test_mismatched_source_and_late_timestamp(tmp_path):
    out=setup(tmp_path,True)
    p=out/"weekly_production_prediction_state.json"
    s=json.loads(p.read_text())
    s["data_sha256"]="b"*64
    p.write_text(json.dumps(s))
    assert inspect(tmp_path,clock(14))["status"]=="BLOCKED_INCONSISTENT"
    s["data_sha256"]=hashlib.sha256(b"fixture").hexdigest()
    s["published_at_jst"]="2026-12-18T17:10:00+09:00"
    p.write_text(json.dumps(s))
    assert inspect(tmp_path,clock(17,20))["status"]=="BLOCKED_INCONSISTENT"


def test_actual_csv_fingerprint_and_post_draw_result(tmp_path):
    out=setup(tmp_path,True)
    (tmp_path/"loto7.csv").write_bytes(b"tampered")
    assert inspect(tmp_path,clock(14))["status"]=="BLOCKED_INCONSISTENT"
    source=out/"source_validation.json"
    data=json.loads(source.read_text())
    data["latest"]={"round":708,"date":"2026-12-18"}
    source.write_text(json.dumps(data))
    # The historical issuance fingerprint is not the newer result CSV hash.
    assert inspect(tmp_path,clock(20))["status"]=="VERIFIED_PUBLISHED"


def test_after_cutoff_research_wakeup_is_benign_but_final_audit_fails(tmp_path):
    out=setup(tmp_path)
    assert inspect(tmp_path,clock(17,1),skip_after_cutoff=True)["status"]=="SKIPPED_OUTSIDE_WINDOW"
    assert inspect(tmp_path,clock(17,1))["status"]=="MISSED_DEADLINE"
    p=out/"source_validation.json"
    s=json.loads(p.read_text())
    s["sources"]["official_schedule"]={"round":709,"date":"2026-12-25"}
    p.write_text(json.dumps(s))
    assert inspect(tmp_path,clock(20))["status"]=="BLOCKED_INCONSISTENT"
    assert inspect(tmp_path,clock(20))["target_round"] is None


def test_delayed_final_audit_checks_friday_without_reopening_window(tmp_path):
    from production_publication_status import final_audit
    setup(tmp_path)
    delayed=final_audit(tmp_path,clock(9,day=19))
    assert delayed["status"]=="MISSED_DEADLINE"
    assert delayed["target_round"]==708
    assert delayed["audited_draw_date"]=="2026-12-18"
    assert delayed["checked_at_jst"].startswith("2026-12-19T09:")
    assert delayed["audit_cutoff_jst"].startswith("2026-12-18T17:01")
    assert inspect(tmp_path,clock(9,day=19))["status"]=="SKIPPED_OUTSIDE_WINDOW"


def test_delayed_final_audit_verifies_published_tickets(tmp_path):
    from production_publication_status import final_audit
    out=setup(tmp_path,True)
    path=out/"source_validation.json"
    data=json.loads(path.read_text())
    data["latest"]={"round":708,"date":"2026-12-18"}
    data["sources"]["official_schedule"]={"round":709,"date":"2026-12-25"}
    path.write_text(json.dumps(data))
    before={p:p.read_bytes() for p in out.iterdir()}
    result=final_audit(tmp_path,clock(8,day=20))
    assert result["status"]=="VERIFIED_PUBLISHED"
    assert result["ticket_count"]==5
    assert result["target_round"]==708
    assert before=={p:p.read_bytes() for p in out.iterdir()}


def test_final_audit_never_dispatches_before_cutoff_or_unknown_target(tmp_path):
    from production_publication_status import final_audit
    out=setup(tmp_path)
    assert final_audit(tmp_path,clock(16,45))["status"]=="BLOCKED_INCONSISTENT"
    path=out/"source_validation.json"
    data=json.loads(path.read_text())
    data["sources"]["official_schedule"]={"round":710,"date":"2027-01-08"}
    path.write_text(json.dumps(data))
    assert final_audit(tmp_path,clock(9,day=19))["status"]=="BLOCKED_INCONSISTENT"


def test_no_draw_friday_requires_trusted_consecutive_schedule(tmp_path):
    from production_publication_status import final_audit
    out = setup(tmp_path)
    history = tmp_path / "loto7.csv"
    history.write_text("回別,抽せん日\n第709回,2026-12-25\n", encoding="utf-8")
    path = out / "source_validation.json"
    data = json.loads(path.read_text())
    data["latest"] = {"round": 709, "date": "2026-12-25"}
    data["sources"]["official_schedule"] = {"round": 710, "date": "2027-01-08"}
    data["verification_provenance"]["draw_csv_sha256"] = hashlib.sha256(history.read_bytes()).hexdigest()
    path.write_text(json.dumps(data))
    holiday = datetime(2027, 1, 1, 13, tzinfo=JST)
    assert inspect(tmp_path, holiday)["status"] == "SKIPPED_NO_DRAW"
    audit = final_audit(tmp_path, holiday.replace(hour=17, minute=1))
    assert audit["status"] == "SKIPPED_NO_DRAW" and audit["ticket_count"] == 0
    assert inspect(tmp_path, holiday.replace(day=8))["status"] == "NEEDS_PUBLICATION"
    history.write_bytes(b"changed")
    assert inspect(tmp_path, holiday)["status"] == "BLOCKED_INCONSISTENT"
    data["verification_provenance"]["draw_csv_sha256"] = hashlib.sha256(history.read_bytes()).hexdigest()
    path.write_text(json.dumps(data))
    assert inspect(tmp_path, holiday)["status"] == "BLOCKED_INCONSISTENT"
