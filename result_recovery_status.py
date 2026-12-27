"""Lightweight result-recovery gate; never generates a forecast."""
import argparse
import csv
import hashlib
import json
import os
import re
from pathlib import Path
from fetch_validate import now_jst, expected_new_round, read_rows, latest_row, validate_row

TRUST = "verified_two_result_sources"
RECOVERY_REASON = "publication_failed_recovered_from_predraw_log_not_formally_issued"

def cash(value):
    if not re.fullmatch(r"(?:0|[1-9][0-9]*|[1-9][0-9]{0,2}(?:,[0-9]{3})+)円", value or ""):
        return None
    return int(value[:-1].replace(",", ""))


def ledger_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))

def reconciliation_current(out, latest):
    """Check latest settled tickets in both ledgers, without generating tickets."""
    target = latest["回別"]
    predictions = ledger_rows(out/"predictions.csv")
    corrections = ledger_rows(out/"prediction_corrections.csv")
    invalid = {r["prediction_id"] for r in corrections if r.get("action")=="invalidate"}
    recovered = {r["prediction_id"] for r in corrections if r.get("action")=="invalidate"
                 and r.get("reason")==RECOVERY_REASON}
    expected = [
        ([r for r in predictions if r["target_round"]==target and r["prediction_id"] not in invalid],
         "reconciliation.csv", False),
        ([r for r in predictions if r["target_round"]==target and r["prediction_id"] in recovered],
         "recovered_prediction_reconciliation.csv", True),
    ]
    if not any(group for group, _, _ in expected):
        return True
    actuals = [r for r in ledger_rows(out/"actual_results.csv") if r["round"]==target]
    if not actuals:
        return False
    actual=actuals[-1]
    main,bonus = [sorted(map(int,latest[k].split())) for k in ("本数字","ボーナス数字")]
    if (actual.get("source_status")!="ok" or actual.get("source_verification")!=TRUST
            or actual["draw_date"]!=latest["抽せん日"]
            or sorted(map(int,actual["main_numbers"].split()))!=main
            or sorted(map(int,actual["bonus_numbers"].split()))!=bonus
            or not actual.get("result_id")
            or any(actual.get(f"{i}等当選金額","")!=latest.get(f"{i}等当選金額","") for i in range(1,7))):
        return False
    for group,name,is_recovered in expected:
        path=out/name
        stored=[r for r in ledger_rows(path) if r["target_round"]==target] if path.exists() else []
        by_id={r["prediction_id"]:r for r in stored}
        if len(stored)!=len(group) or len(by_id)!=len(group) or set(by_id)!={r["prediction_id"] for r in group}:
            return False
        for ticket in group:
            row=by_id[ticket["prediction_id"]]
            numbers=set(map(int,ticket["predicted_numbers"].split()))
            if len(numbers)!=7 or not numbers<=set(range(1,38)):
                return False
            mh,bh=len(numbers.intersection(main)),len(numbers.intersection(bonus))
            grade=("1等" if mh==7 else "2等" if mh==6 and bh else "3等" if mh==6
                   else "4等" if mh==5 else "5等" if mh==4 else "6等" if mh==3 and bh else "はずれ")
            prize="0円" if grade=="はずれ" else actual.get(grade+"当選金額") or "確認できません"
            payout = cash(prize)
            expected_net = f"{payout - 300}円" if payout is not None else "確認できません"
            if (row["ticket"]!=ticket["ticket"] or row["predicted_numbers"]!=ticket["predicted_numbers"]
                    or row["model_version"]!=ticket["model_version"] or row["result_id"]!=actual["result_id"]
                    or row["actual_draw_date"]!=actual["draw_date"]
                    or row["actual_main_numbers"]!=actual["main_numbers"]
                    or row["actual_bonus_numbers"]!=actual["bonus_numbers"]
                    or row["main_hits"]!=str(mh) or row["bonus_hits"]!=str(bh)
                    or row["grade"]!=grade or row["prize_amount"]!=prize
                    or row["purchase_cost"] != ("" if is_recovered else "300円")
                    or row["net_result"] != ("" if is_recovered else expected_net)):
                return False
    return True

def inspect(root, now, *, check_ledger=False):
    out=root/"loto7_agent_output"
    try:
        latest=latest_row(read_rows(root/"loto7.csv"))
        if latest is None:
            return "NEEDS_RESULT_RECOVERY"
        source=json.loads((out/"source_validation.json").read_text(encoding="utf-8"))
        if not isinstance(source, dict) or not isinstance(source.get("verification_provenance"), dict):
            return "NEEDS_RESULT_RECOVERY"
        if not isinstance(source.get("sources", {}), dict):
            return "NEEDS_RESULT_RECOVERY"
        valid=(source.get("status")=="ok" and source.get("verification")=="verified_two_result_sources"
               and source.get("latest")==validate_row(latest)
               and (source.get("verification_provenance") or {}).get("draw_csv_sha256")==
                   hashlib.sha256((root/"loto7.csv").read_bytes()).hexdigest())
        schedule=(source.get("sources") or {}).get("official_schedule") if valid else None
        if not valid or expected_new_round(latest,now,schedule):
            return "NEEDS_RESULT_RECOVERY"
        if check_ledger:
            try:
                if not reconciliation_current(out,latest):
                    return "NEEDS_RECONCILIATION"
            except (OSError,ValueError,KeyError,TypeError):
                return "NEEDS_RECONCILIATION"
        return "CURRENT_VERIFIED"
    except (OSError,ValueError,KeyError,TypeError):
        return "NEEDS_RESULT_RECOVERY"

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--require-current",action="store_true")
    parser.add_argument("--repo-root",type=Path,default=Path("."))
    args=parser.parse_args()
    status=inspect(args.repo_root,now_jst(),check_ledger=True)
    print(status)
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"],"a",encoding="utf-8") as f:
            f.write("status="+status+"\n")
            f.write("recover="+("false" if status=="CURRENT_VERIFIED" else "true")+"\n")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a",encoding="utf-8") as f:
            f.write("Result recovery status: **"+status+"**\n")
    return int(args.require_current and status!="CURRENT_VERIFIED")

if __name__=="__main__":
    raise SystemExit(main())
