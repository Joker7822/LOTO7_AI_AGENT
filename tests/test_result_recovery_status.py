import hashlib
import json
from datetime import datetime
from result_recovery_status import inspect
from fetch_validate import JST, validate_row

def test_result_gate_tracks_unretrieved_round(tmp_path):
    out=tmp_path/"loto7_agent_output"
    out.mkdir()
    row={"回別":"第706回","抽せん日":"2026-12-04","本数字":"01 02 03 04 05 06 07","ボーナス数字":"08 09"}
    data=("抽せん日,本数字,ボーナス数字,回別\n2026-12-04,01 02 03 04 05 06 07,08 09,第706回\n").encode()
    (tmp_path/"loto7.csv").write_bytes(data)
    src={"status":"ok","verification":"verified_two_result_sources","latest":validate_row(row),
         "verification_provenance":{"draw_csv_sha256":hashlib.sha256(data).hexdigest()},
         "sources":{"official_schedule":{"round":708,"date":"2026-12-18"}}}
    (out/"source_validation.json").write_text(json.dumps(src))
    assert inspect(tmp_path,datetime(2026,12,11,19,59,tzinfo=JST))=="CURRENT_VERIFIED"
    assert inspect(tmp_path,datetime(2026,12,11,20,0,tzinfo=JST))=="NEEDS_RESULT_RECOVERY"
    assert inspect(tmp_path,datetime(2026,12,12,9,0,tzinfo=JST))=="NEEDS_RESULT_RECOVERY"
    for malformed in ([], {**src, "sources": ["invalid"]}, {**src, "verification_provenance": 5}):
        (out/"source_validation.json").write_text(json.dumps(malformed))
        assert inspect(tmp_path,datetime(2026,12,11,13,0,tzinfo=JST))=="NEEDS_RESULT_RECOVERY"
    (out/"source_validation.json").write_text(json.dumps(src))
    (tmp_path/"loto7.csv").write_bytes(data+b"tamper")
    assert inspect(tmp_path,datetime(2026,12,11,13,0,tzinfo=JST))=="NEEDS_RESULT_RECOVERY"


def test_verified_source_without_settled_ledger_is_not_current(tmp_path):
    from audit_ledger import (write_csv, append_actual_snapshots, reconcile,
                              PRED_FIELDS, ACTUAL_FIELDS, CORRECTION_FIELDS)
    out=tmp_path/"loto7_agent_output"
    out.mkdir()
    row={"回別":"第707回","抽せん日":"2026-12-11","本数字":"01 02 03 04 05 06 07","ボーナス数字":"08 09","1等当選金額":"100円"}
    data=("抽せん日,本数字,ボーナス数字,回別,1等当選金額\n2026-12-11,01 02 03 04 05 06 07,08 09,第707回,100円\n").encode()
    (tmp_path/"loto7.csv").write_bytes(data)
    source=out/"source_validation.json"
    source.write_text(json.dumps({"status":"ok","verification":"verified_two_result_sources","latest":validate_row(row),
       "verification_provenance":{"draw_csv_sha256":hashlib.sha256(data).hexdigest()},
       "sources":{"official_schedule":{"round":708,"date":"2026-12-18"}}}))
    preds=out/"predictions.csv"
    corrections=out/"prediction_corrections.csv"
    actuals=out/"actual_results.csv"
    formal=out/"reconciliation.csv"
    write_csv(preds,[dict(prediction_id="p",target_round="第707回",ticket="1",predicted_numbers=row["本数字"],model_version="legacy")],PRED_FIELDS)
    write_csv(corrections,[],CORRECTION_FIELDS)
    now=datetime(2026,12,13,9,tzinfo=JST)
    assert inspect(tmp_path,now,check_ledger=True)=="NEEDS_RECONCILIATION"
    append_actual_snapshots([row],preds,actuals,source,corrections)
    assert inspect(tmp_path,now,check_ledger=True)=="NEEDS_RECONCILIATION"
    reconcile(preds,actuals,formal,corrections)
    assert inspect(tmp_path,now,check_ledger=True)=="CURRENT_VERIFIED"
    import csv
    with formal.open(encoding="utf-8-sig") as stream:
        original = next(csv.DictReader(stream))
    for field in ("purchase_cost", "net_result"):
        write_csv(formal, [dict(original, **{field: "999円"})], list(original))
        assert inspect(tmp_path,now,check_ledger=True)=="NEEDS_RECONCILIATION"
    write_csv(formal, [original], list(original))
    formal.write_text(formal.read_text(encoding="utf-8-sig").replace("1等","5等"))
    assert inspect(tmp_path,now,check_ledger=True)=="NEEDS_RECONCILIATION"

def test_recovery_retries_fresh_main_and_requires_remote_current():
    from pathlib import Path
    w=Path(".github/workflows/friday_result_check_watchdog.yml").read_text()
    assert "for ATTEMPT in 1 2 3" in w
    assert "git pull --rebase" not in w
    assert w.count("result_recovery_status.py --require-current")==2
    assert "NEEDS_RECONCILIATION" in w
