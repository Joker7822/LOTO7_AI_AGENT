"""Read-only all-round ledger reconciliation audit; no new forecasts or historical regrading.

Checks the recorded history, not independent verification of every historical draw.
The active ledger is not proof that tickets were purchased or formally issued.
"""
from __future__ import annotations
import argparse
import csv
import json
import os
import re
from collections import Counter
from pathlib import Path

from production_disjoint35_policy import validate_issued_rows
from result_recovery_status import RECOVERY_REASON, TRUST, cash, check_issue_coverage
from fetch_validate import read_rows


def rows(path, *, optional=False):
    if optional and not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        if not reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames):
            raise ValueError("missing or duplicate CSV header: " + path.name)
        result = list(reader)
        if any(None in r or any(v is None for v in r.values()) for r in result):
            raise ValueError("malformed CSV row: " + path.name)
        return result


def rnd(value):
    if not re.fullmatch(r"第[1-9][0-9]*回", value or ""):
        raise ValueError("malformed round")
    return int(value[1:-1])


def numbers(value, size):
    ns = list(map(int, value.split()))
    if len(ns) != size or len(set(ns)) != size or not all(1 <= n <= 37 for n in ns):
        raise ValueError("invalid lottery number vector")
    return sorted(ns)


def score(ticket, main, bonus):
    mh, bh = len(set(ticket)&set(main)), len(set(ticket)&set(bonus))
    grade = ("1等" if mh == 7 else "2等" if mh == 6 and bh else "3等" if mh == 6
             else "4等" if mh == 5 else "5等" if mh == 4 else "6等" if mh == 3 and bh else "はずれ")
    return str(mh), str(bh), grade


def audit(root):
    out = root / "loto7_agent_output"
    errors = []
    def check(ok, label):
        if not ok:
            errors.append(label)
    draws = {}
    for row in read_rows(root / "loto7.csv"):
        target = rnd(row["回別"])
        check(target not in draws, f"duplicate draw {target}")
        draws[target] = row
    if not draws:
        raise ValueError("empty draw history")
    latest = max(draws)
    predictions = rows(out/"predictions.csv")
    corrections = rows(out/"prediction_corrections.csv")
    actuals = rows(out/"actual_results.csv")
    by_id = {}
    for p in predictions:
        pid = p["prediction_id"]
        check(bool(pid) and pid not in by_id, "duplicate or empty prediction identity")
        by_id[pid] = p
    invalid, recovered = set(), set()
    for c in corrections:
        pid = c["prediction_id"]
        check(pid in by_id, "orphan prediction correction")
        if c["action"] == "invalidate":
            check(pid not in invalid, "duplicate invalidation")
            invalid.add(pid)
            if c["reason"] == RECOVERY_REASON:
                recovered.add(pid)
    try:
        check_issue_coverage(out, predictions, invalid)
    except (ValueError, OSError, TypeError, KeyError, csv.Error) as exc:
        errors.append(f"issue coverage: {exc}")
    active = set(by_id) - invalid
    for group in (active, recovered):
        grouped = {}
        for pid in sorted(group):
            p = by_id[pid]
            target = rnd(p["target_round"])
            numbers(p["predicted_numbers"], 7)
            check(rnd(p["base_round"]) == target-1, f"wrong base round {target}")
            check(target <= latest+1, f"unexpected future target {target}")
            grouped.setdefault(target, []).append(p)
        for target, tickets in grouped.items():
            check(len(tickets) == 5 and {p["ticket"] for p in tickets} == set("12345"),
                  f"ticket group identity/count mismatch {target}")
            if target >= 702:
                try:
                    validate_issued_rows(tickets, target)
                except (ValueError, TypeError, KeyError):
                    errors.append(f"issued geometry mismatch {target}")
    # Append-only actual snapshots may contain a provenance upgrade with the
    # same result identity. Use the latest row, not an arbitrary historical row.
    actual = {}
    for a in actuals:
        target = rnd(a["round"])
        check(target in draws, f"actual without draw {target}")
        check(bool(a["result_id"]), f"missing result identity {target}")
        numbers(a["main_numbers"], 7)
        numbers(a["bonus_numbers"], 2)
        check(not set(numbers(a["main_numbers"], 7))&set(numbers(a["bonus_numbers"], 2)),
              f"overlapping draw numbers {target}")
        actual[target] = a
    result = {}
    for name, ids, is_recovered in (("active", active, False), ("recovered", recovered, True)):
        ledger = rows(out/("recovered_prediction_reconciliation.csv" if is_recovered else "reconciliation.csv"), optional=is_recovered and not ids)
        expected = {pid for pid in ids if rnd(by_id[pid]["target_round"]) in draws}
        stored = {}
        totals = {"settled_tickets":0, "trusted_tickets":0, "unverified_tickets":0,
                  "unknown_payout_tickets":0, "reference_payout_yen":0, "reference_cost_yen":0,
                  "trusted_reference_payout_yen":0, "trusted_reference_cost_yen":0}
        grades = Counter()
        for r in ledger:
            pid = r["prediction_id"]
            check(pid not in stored, f"{name}: duplicate reconciliation identity")
            stored[pid] = r
            if pid not in expected:
                errors.append(f"{name}: orphan, invalidated or unsettled reconciliation")
                continue
            p = by_id[pid]
            target = rnd(p["target_round"])
            d, a = draws[target], actual.get(target)
            if a is None:
                errors.append(f"{name}: missing actual snapshot {target}")
                continue
            main, bonus = numbers(d["本数字"], 7), numbers(d["ボーナス数字"], 2)
            check(a["draw_date"] == d["抽せん日"] and numbers(a["main_numbers"], 7) == main
                  and numbers(a["bonus_numbers"], 2) == bonus
                  and all(a.get(f"{i}等当選金額","") == d.get(f"{i}等当選金額","") for i in range(1,7)),
                  f"{name}: actual differs from draw CSV {target}")
            mh,bh,g = score(numbers(p["predicted_numbers"],7),main,bonus)
            amount = "0円" if g=="はずれ" else d.get(g+"当選金額") or "確認できません"
            value = cash(amount)
            trusted = a.get("source_status")=="ok" and a.get("source_verification")==TRUST
            check(not is_recovered or trusted, f"recovered result unverified {target}")
            check(all(r[k]==p[k] for k in ("target_round","ticket","predicted_numbers","model_version"))
                  and r["result_id"]==a["result_id"] and r["actual_draw_date"]==d["抽せん日"]
                  and numbers(r["actual_main_numbers"],7)==main and numbers(r["actual_bonus_numbers"],2)==bonus
                  and (r["main_hits"],r["bonus_hits"],r["grade"])==(mh,bh,g)
                  and r["prize_amount"]==amount, f"{name}: grade or identity mismatch {target}")
            if is_recovered:
                check(r["purchase_cost"]==r["net_result"]=="", f"recovered financial ledger leakage {target}")
            else:
                check(r["purchase_cost"]=="300円" and r["net_result"]==(f"{value-300}円" if value is not None else "確認できません"),
                      f"active cost/net mismatch {target}")
            totals["settled_tickets"]+=1
            totals["trusted_tickets" if trusted else "unverified_tickets"]+=1
            totals["reference_cost_yen"]+=300
            if trusted:
                totals["trusted_reference_cost_yen"]+=300
            if value is None:
                totals["unknown_payout_tickets"]+=1
            else:
                totals["reference_payout_yen"]+=value
                if trusted:
                    totals["trusted_reference_payout_yen"]+=value
            grades[g]+=1
        check(set(stored)==expected, f"{name}: settled ticket coverage mismatch")
        totals["grades"]=dict(sorted(grades.items()))
        totals["pending_tickets"]=len(ids-expected)
        result[name]=totals
    return {"status":"INCONSISTENT" if errors else "CONSISTENT",
            "scope":"all recorded prediction rows; historical source trust not upgraded",
            "latest_round":latest,"prediction_rows":len(predictions),
            "invalidated_rows":len(invalid),"recovered_rows":len(recovered),
            "excluded_non_recovered_rows":len(invalid-recovered),
            "unverified_actual_rounds":sorted(n for n,a in actual.items()
                if a.get("source_status")!="ok" or a.get("source_verification")!=TRUST),
            "purchase_verified":False,"ledgers":result,"errors":sorted(set(errors))}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--repo-root",type=Path,default=Path("."))
    parser.add_argument("--summary",action="store_true")
    args=parser.parse_args()
    try:
        result=audit(args.repo_root)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        result={"status":"INCONSISTENT","errors":[str(exc)]}
    print(json.dumps(result,ensure_ascii=False,sort_keys=True))
    if args.summary and os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a",encoding="utf-8") as file:
            file.write("\n## All-round ledger integrity (read only)\n\n")
            file.write("Status: **"+result["status"]+"**\n\n")
            file.write("Historical source limitations and hypothetical costs are retained.\n")
            file.write("\n```json\n"+json.dumps(result,ensure_ascii=False,indent=2)+"\n```\n")
    return int(result["status"]!="CONSISTENT")


if __name__=="__main__":
    raise SystemExit(main())
