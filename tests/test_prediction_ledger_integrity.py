import csv
from prediction_ledger_integrity import audit
from result_recovery_status import RECOVERY_REASON


def write(path, fields, records):
    with path.open("w",encoding="utf-8",newline="") as file:
        w=csv.DictWriter(file,fieldnames=fields)
        w.writeheader()
        w.writerows(records)


def fixture(tmp_path):
    from audit_ledger import PRED_FIELDS, ACTUAL_FIELDS, CORRECTION_FIELDS, RECON_FIELDS, reconcile
    out=tmp_path/"loto7_agent_output"
    out.mkdir()
    draw={"回別":"第691回","抽せん日":"2026-08-21","本数字":"01 02 03 04 05 06 07",
          "ボーナス数字":"36 37","1等当選金額":"100円"}
    write(tmp_path/"loto7.csv",list(draw),[draw])
    predictions=[dict(prediction_id=f"p{i}",base_round="第690回",target_round="第691回",
        ticket=str(i+1),predicted_numbers=" ".join(f"{n:02d}" for n in range(i*7+1,i*7+8)),
        model_version="legacy-unknown") for i in range(5)]
    write(out/"predictions.csv",PRED_FIELDS,predictions)
    write(out/"prediction_corrections.csv",CORRECTION_FIELDS,[])
    write(out/"actual_results.csv",ACTUAL_FIELDS,[dict(result_id="result",round="第691回",
        draw_date=draw["抽せん日"],main_numbers=draw["本数字"],bonus_numbers=draw["ボーナス数字"],
        source_status="degraded",source_verification="degraded_single_result_source",
        **{"1等当選金額":"100円"})])
    reconcile(out/"predictions.csv",out/"actual_results.csv",out/"reconciliation.csv",out/"prediction_corrections.csv")
    return out


def test_all_round_audit_preserves_unverified_scope_and_bytes(tmp_path):
    out=fixture(tmp_path)
    before={p:p.read_bytes() for p in out.iterdir()}
    r=audit(tmp_path)
    assert r["status"]=="CONSISTENT"
    assert r["unverified_actual_rounds"]==[691]
    assert r["ledgers"]["active"]["settled_tickets"]==5
    assert r["ledgers"]["active"]["trusted_tickets"]==0
    assert r["ledgers"]["active"]["reference_cost_yen"]==1500
    assert r["ledgers"]["active"]["reference_payout_yen"]==100
    assert r["purchase_verified"] is False
    assert before=={p:p.read_bytes() for p in out.iterdir()}


def test_audit_detects_missing_duplicate_and_wrong_cost(tmp_path):
    out=fixture(tmp_path)
    p=out/"reconciliation.csv"
    original=p.read_text(encoding="utf-8-sig")
    lines=original.splitlines()
    for changed in ("\n".join(lines[:-1])+"\n",original+lines[-1]+"\n",original.replace("300円","301円")):
        p.write_text(changed,encoding="utf-8")
        assert audit(tmp_path)["status"]=="INCONSISTENT"


def test_recovery_exclusion_cannot_leak_into_active_ledger(tmp_path):
    from audit_ledger import CORRECTION_FIELDS, RECON_FIELDS
    out=fixture(tmp_path)
    write(out/"prediction_corrections.csv",CORRECTION_FIELDS,[
        dict(prediction_id=f"p{i}",action="invalidate",reason=RECOVERY_REASON) for i in range(5)])
    write(out/"recovered_prediction_reconciliation.csv",RECON_FIELDS,[])
    assert audit(tmp_path)["status"]=="INCONSISTENT"
