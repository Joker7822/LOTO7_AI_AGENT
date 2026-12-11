"""Lightweight result-recovery gate; never generates a forecast."""
import hashlib
import json
import os
from pathlib import Path
from fetch_validate import now_jst, expected_new_round, read_rows, latest_row, validate_row

def inspect(root, now):
    out=root/"loto7_agent_output"
    try:
        latest=latest_row(read_rows(root/"loto7.csv"))
        if latest is None:
            return "NEEDS_RESULT_RECOVERY"
        source=json.loads((out/"source_validation.json").read_text(encoding="utf-8"))
        valid=(source.get("status")=="ok" and source.get("verification")=="verified_two_result_sources"
               and source.get("latest")==validate_row(latest)
               and (source.get("verification_provenance") or {}).get("draw_csv_sha256")==
                   hashlib.sha256((root/"loto7.csv").read_bytes()).hexdigest())
        schedule=(source.get("sources") or {}).get("official_schedule") if valid else None
        if not valid or expected_new_round(latest,now,schedule):
            return "NEEDS_RESULT_RECOVERY"
        return "CURRENT_VERIFIED"
    except (OSError,ValueError,KeyError,TypeError):
        return "NEEDS_RESULT_RECOVERY"

if __name__=="__main__":
    status=inspect(Path("."),now_jst())
    print(status)
    with open(os.environ["GITHUB_OUTPUT"],"a",encoding="utf-8") as f:
        f.write("recover="+("true" if status=="NEEDS_RESULT_RECOVERY" else "false")+"\n")
    with open(os.environ["GITHUB_STEP_SUMMARY"],"a",encoding="utf-8") as f:
        f.write("Result recovery status: **"+status+"**\n")
