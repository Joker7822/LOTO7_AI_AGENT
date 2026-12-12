import csv
import json
from pathlib import Path
from public_recovered_prediction import preview, REASON


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as handle:
        w=csv.DictWriter(handle, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def fixture(root):
    out=root/"loto7_agent_output"
    out.mkdir()
    made="2026-12-11T17:15:18+09:00"
    archived="2026-12-11T18:06:49+09:00"
    registered="2026-12-11T18:12:07+09:00"
    date="2026-12-11"
    digest="a"*64
    model="baseline-test+production-ai-ranked35-roi-cooccurrence-v4"
    ids=[f"recovered-{i}" for i in range(1,6)]
    tickets=[{"ticket":i+1,"numbers":list(range(i*7+1,i*7+8))} for i in range(5)]
    flags=dict(schema="production-publication-recovery-ledger-v1", target_round=707,
        canonical_publication_status="not_committed",official_publication_at_jst=None,
        excluded_from_formal_issued_roi=True,excluded_from_prospective_oos=True)
    events=[dict(flags,event_id="archive",event_type="archive_failed_publication",base_round=706,
         draw_date=date,generated_at_jst=made,archive_recorded_at_jst=archived,workflow_conclusion="failure",
         purchase_verified=False,distinct_numbers=35,source_data_sha256=digest,model_version=model,tickets=tickets),
        dict(flags,event_id="reg",event_type="register_actual_generated_predictions",source_event_id="archive",
         archive_recorded_at_jst=registered,prediction_ids=ids,actual_prediction_result=True,
         separate_result_reconciliation=True,reason=REASON)]
    (out/"production_publication_recovery_ledger.jsonl").write_text("".join(json.dumps(e)+"\n" for e in events))
    rows=[dict(prediction_id=ids[i],prediction_created_at_jst=made,base_round="第706回",
        target_round="第707回",target_draw_date_estimate=date,ticket=t["ticket"],
        predicted_numbers=" ".join(map(str,t["numbers"])),model_version=model,data_sha256=digest) for i,t in enumerate(tickets)]
    write_csv(out/"predictions.csv",rows)
    write_csv(out/"prediction_corrections.csv",[dict(prediction_id=p,corrected_at_jst=registered,action="invalidate",
        reason=REASON,observed_data_sha256=digest,expected_data_sha256=digest) for p in ids])
    actual=dict(result_id="actual",round="第707回",draw_date=date,main_numbers="1 2 3 4 8 15 22",
         bonus_numbers="36 37",source_status="ok",source_verification="verified_two_result_sources")
    actual["5等当選金額"]="1,500円"
    write_csv(out/"actual_results.csv",[actual])
    recon=[dict(target_round="第707回",ticket=r["ticket"],predicted_numbers=r["predicted_numbers"],
        prediction_id=r["prediction_id"],actual_draw_date=date,actual_main_numbers=actual["main_numbers"],
        actual_bonus_numbers=actual["bonus_numbers"],result_id="actual",model_version=model,
        main_hits=[4,1,1,1,0][i],bonus_hits=0,grade="5等" if i==0 else "はずれ",
        prize_amount="1,500円" if i==0 else "0円",purchase_cost="",net_result="") for i,r in enumerate(rows)]
    write_csv(out/"recovered_prediction_reconciliation.csv",recon)
    source=dict(status="ok",verification="verified_two_result_sources",latest=dict(round=707,date=date,
        main=[1,2,3,4,8,15,22],bonus=[36,37]))
    return out,source,events,recon


def test_recovered_archive_is_separate_and_read_only(tmp_path):
    out,source,_,_=fixture(tmp_path)
    before={p:p.read_bytes() for p in out.iterdir()}
    view,hashes=preview(tmp_path,source)
    assert view["status"]=="verified_recovered_unissued"
    assert view["reference_payout_yen"]==1500
    assert view["reference_cost_yen"]==1500
    assert view["officially_issued"] is False
    assert view["excluded_from_formal_issued_roi"] is True
    assert view["excluded_from_prospective_oos"] is True
    assert len(view["tickets"])==5 and len(hashes)==5
    assert before=={p:p.read_bytes() for p in out.iterdir()}


def test_future_or_untrusted_archive_is_never_exposed(tmp_path):
    out,source,_,_=fixture(tmp_path)
    source["latest"]["round"]=706
    assert preview(tmp_path,source)[0]["tickets"]==[]
    source["latest"]["round"]=707
    source["verification"]="unverified"
    assert preview(tmp_path,source)[0]["tickets"]==[]


def test_tampered_payout_or_issued_claim_is_hidden(tmp_path):
    out,source,events,recon=fixture(tmp_path)
    recon[0]["prize_amount"]="2,000円"
    write_csv(out/"recovered_prediction_reconciliation.csv",recon)
    assert preview(tmp_path,source)[0]["status"]=="inconsistent"
    recon[0]["prize_amount"]="1,500円"
    write_csv(out/"recovered_prediction_reconciliation.csv",recon)
    events[1]["official_publication_at_jst"]="2026-12-11T16:50:00+09:00"
    (out/"production_publication_recovery_ledger.jsonl").write_text("".join(json.dumps(e)+"\n" for e in events))
    assert preview(tmp_path,source)[0]["tickets"]==[]


def test_missing_archive_compatible_with_old_snapshot(tmp_path):
    assert preview(tmp_path,{})==({"version":"recovered-unissued-result-public-v1","status":"not_available","tickets":[]},{})


def test_actual_recovery_archive_when_present():
    """Pinned historical fixtures predate recovery; live CI checks all five real files."""
    import pytest
    root=Path(".")
    out=root/"loto7_agent_output"
    if not (out/"production_publication_recovery_ledger.jsonl").exists():
        pytest.skip("no recovery archive in historical fixture")
    source=json.loads((out/"source_validation.json").read_text(encoding="utf-8"))
    if source["latest"]["round"]<707 or source.get("verification")!="verified_two_result_sources":
        pytest.skip("current result not independently verified")
    view,_=preview(root,source)
    assert view["status"]=="verified_recovered_unissued"
    assert view["officially_issued"] is False
    if view["round"]==707:
        assert view["reference_payout_yen"]==1500
        assert [t["grade"] for t in view["tickets"]]==["はずれ","はずれ","5等","はずれ","はずれ"]
