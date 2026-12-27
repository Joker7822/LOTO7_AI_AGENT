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

def check_issue_coverage(out, predictions, invalid):
    """Never recreate lost forecasts from results or from a derived report."""
    active = {}
    for row in predictions:
        if row["prediction_id"] not in invalid:
            active.setdefault(row["target_round"], []).append(row)
    required = set()
    state_path = out / "weekly_production_prediction_state.json"
    history = out / "prediction_history.csv"
    if history.exists():
        required.update(r["target_round"] for r in ledger_rows(history))
    if state_path.exists():
        state = json.loads(state_path.read_text(encoding="utf-8"))
        if not isinstance(state, dict):
            raise ValueError("malformed publication state")
        if state.get("published") is True:
            target = state["target_round"]
            required.add(target)
            for row in active.get(target, []):
                if (row["prediction_created_at_jst"] != state["published_at_jst"]
                        or row["data_sha256"] != state["data_sha256"]
                        or row["model_version"] != state["model_version"]):
                    raise ValueError(f"issued identity mismatch {target}")
    for target in required:
        group = active.get(target, [])
        if (len(group) != 5 or {r["ticket"] for r in group} != set("12345")
                or len({r["prediction_id"] for r in group if r["prediction_id"]}) != 5):
            raise ValueError(f"missing or incomplete issued ledger {target}")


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
        return not any(r["target_round"] == target for _, name, _ in expected
                       if (out / name).exists() for r in ledger_rows(out / name))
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
    if check_ledger:
        try:
            corrections = ledger_rows(out / "prediction_corrections.csv")
            check_issue_coverage(out, ledger_rows(out / "predictions.csv"),
                                 {r["prediction_id"] for r in corrections if r.get("action") == "invalidate"})
        except (OSError, ValueError, KeyError, TypeError, csv.Error):
            return "BLOCKED_LEDGER"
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
    if status == "BLOCKED_LEDGER":
        print("::error::Issue records missing or inconsistent. Restore original evidence before recovery.")
        return 1
    return int(args.require_current and status!="CURRENT_VERIFIED")

if __name__=="__main__":
    raise SystemExit(main())
