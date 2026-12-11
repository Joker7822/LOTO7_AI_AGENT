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
    (tmp_path/"loto7.csv").write_bytes(data+b"tamper")
    assert inspect(tmp_path,datetime(2026,12,11,13,0,tzinfo=JST))=="NEEDS_RESULT_RECOVERY"
