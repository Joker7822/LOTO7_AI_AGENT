"""Read-only canonical publication verification (standard library only)."""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
import os
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from production_disjoint35_policy import validate_issued_rows, issued_policy

JST = timezone(timedelta(hours=9))
TRUST = "verified_two_result_sources"

def round_no(value):
    if not isinstance(value,str) or not value.startswith("第") or not value.endswith("回"):
        return None
    token=value[1:-1]
    return int(token) if token.isdecimal() else None

def read_json(path):
    obj=json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(obj,dict):
        raise ValueError("expected JSON object")
    return obj

def rows(path):
    with path.open(encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f))

def stamp(value):
    d=datetime.fromisoformat(value)
    if d.tzinfo is None:
        raise ValueError("timezone required")
    return d.astimezone(JST)

def inspect(root,now,*,skip_after_cutoff=False):
    if now.tzinfo is None:
        raise ValueError("timezone required")
    local=now.astimezone(JST)
    today=local.date().isoformat()
    def result(status,detail,target=None):
        return dict(status=status,detail=detail,target_round=target,checked_at_jst=local.isoformat(),
                    ticket_count=5 if status=="VERIFIED_PUBLISHED" else 0)
    if local.weekday()!=4 or local.time()<time(13):
        return result("SKIPPED_OUTSIDE_WINDOW","Outside Friday publication window")
    if skip_after_cutoff and local.time()>=time(17):
        return result("SKIPPED_OUTSIDE_WINDOW","After 17:00 JST; final scheduled audit is responsible for missed-deadline alert")
    out=root/"loto7_agent_output"
    try:
        src=read_json(out/"source_validation.json")
        state=read_json(out/"weekly_production_prediction_state.json")
        invalid={r["prediction_id"] for r in rows(out/"prediction_corrections.csv") if r.get("action")=="invalidate"}
        active=[r for r in rows(out/"predictions.csv") if r["prediction_id"] not in invalid]
        latest=src.get("latest", {})
        sources=src.get("sources", {})
        if not isinstance(latest, dict) or not isinstance(sources, dict):
            raise ValueError("malformed result or source metadata")
        schedule=sources.get("official_schedule", {})
        if not isinstance(schedule, dict):
            raise ValueError("malformed official schedule")
        target=None
        if latest.get("date")==today and type(latest.get("round")) is int:
            target=latest["round"]
        elif schedule.get("date")==today and type(schedule.get("round")) is int and type(latest.get("round")) is int and schedule["round"]==latest["round"]+1:
            target=schedule["round"]
        # A later sales listing cannot establish the intervening draw date.
        # A validated prior issue can still be audited after the listing advances.
        if (target is None and type(latest.get("round")) is int
                and type(schedule.get("round")) is int and schedule["round"] > latest["round"] + 1):
            if (state.get("published") is True and round_no(state.get("target_round")) == latest["round"] + 1
                    and stamp(state["published_at_jst"]).date() == local.date()):
                target = latest["round"] + 1
            else:
                raise ValueError("missing next draw schedule; refusing to infer a date")
        published_today=False
        if state.get("published") is True:
            published=stamp(state["published_at_jst"])
            published_today=published.date().isoformat()==today
        current=[r for r in active if r.get("target_draw_date_estimate")==today
                 or (target is not None and round_no(r.get("target_round"))==target)]
        if published_today or current:
            if not published_today or target is None or round_no(state.get("target_round"))!=target:
                raise ValueError("state/ledger/official schedule disagree")
            if src.get("status")!="ok" or src.get("verification")!=TRUST:
                raise ValueError("source not independently verified")
            if not time(13)<=published.time()<time(17) or published>local:
                raise ValueError("publication timestamp outside regular window")
            validate_issued_rows(current,target)
            from production_pair_evidence import verify_frozen
            verify_frozen(current, state, target)
            if len({r["prediction_id"] for r in current})!=5 or any(not r["prediction_id"] for r in current):
                raise ValueError("invalid ledger identity")
            if issued_policy(current,target)!=state.get("ticket_policy"):
                raise ValueError("issued policy mismatch")
            made={stamp(r["prediction_created_at_jst"]) for r in current}
            if len(made)!=1:
                raise ValueError("inconsistent generation timestamp")
            made=made.pop()
            if made.date()!=local.date() or not time(13)<=made.time()<time(17) or made>published:
                raise ValueError("generation timestamp mismatch")
            digest=state.get("data_sha256")
            if not isinstance(digest,str) or len(digest)!=64 or any(c not in "0123456789abcdef" for c in digest):
                raise ValueError("invalid source digest")
            if latest.get("round")==target-1:
                csv_sha=hashlib.sha256((root/"loto7.csv").read_bytes()).hexdigest()
                if (src.get("verification_provenance") or {}).get("draw_csv_sha256")!=digest or csv_sha!=digest:
                    raise ValueError("verified source CSV fingerprint mismatch")
            if not state.get("model_version") or any(
                round_no(r.get("target_round"))!=target or round_no(r.get("base_round"))!=target-1
                or r.get("target_draw_date_estimate")!=today
                or r.get("model_version")!=state["model_version"]
                or r.get("data_sha256")!=digest for r in current):
                raise ValueError("model/source/target mismatch")
            return result("VERIFIED_PUBLISHED","State and five active canonical tickets match",target)
        # A Friday between consecutive official rounds can be a non-draw day.
        # Check for conflicting tickets above before allowing any skip.
        if (target is None and type(latest.get("round")) is int
                and type(schedule.get("round")) is int and schedule["round"] == latest["round"] + 1
                and latest.get("date", "") < today < schedule.get("date", "")):
            previous = date.fromisoformat(latest["date"])
            upcoming = date.fromisoformat(schedule["date"])
            history = root / "loto7.csv"
            proof = src.get("verification_provenance")
            if (previous.weekday() != 4 or upcoming.weekday() != 4
                    or src.get("status") != "ok" or src.get("verification") != TRUST
                    or not isinstance(proof, dict)
                    or proof.get("draw_csv_sha256") != hashlib.sha256(history.read_bytes()).hexdigest()):
                raise ValueError("unverified gap between draw dates")
            draws = rows(history)
            if (not draws or round_no(draws[-1].get("回別")) != latest["round"]
                    or draws[-1].get("抽せん日") != latest["date"]):
                raise ValueError("draw history does not match schedule anchor")
            return result("SKIPPED_NO_DRAW", f"No draw today. Next scheduled draw: {upcoming}")
        if local.time()>=time(17) or latest.get("date")==today:
            return result("MISSED_DEADLINE","No canonical publication; never create a late forecast",target)
        return result("NEEDS_PUBLICATION","No issued tickets; publisher must refresh trusted source",target)
    except (OSError,ValueError,KeyError,TypeError) as exc:
        return result("BLOCKED_INCONSISTENT","Publication evidence unavailable or inconsistent: "+str(exc))

def final_audit(root, now):
    """Audit the most recent Friday cutoff, even after a delayed schedule.

    This entrypoint is read-only and must never return NEEDS_PUBLICATION.
    Preserve real check time separately from the historical audit deadline.
    A late scheduled invocation cannot reopen the publication window.
    """
    if now.tzinfo is None:
        raise ValueError("timezone required")
    local=now.astimezone(JST)
    friday=local.date()-timedelta(days=(local.weekday()-4)%7)
    cutoff=datetime.combine(friday,time(17,1),JST)
    if local<cutoff:
        return {"status":"BLOCKED_INCONSISTENT",
                "detail":"Final audit invoked before the intended Friday cutoff",
                "target_round":None,"ticket_count":0,"checked_at_jst":local.isoformat(),
                "audited_draw_date":friday.isoformat()}
    report=inspect(root,cutoff)
    report["checked_at_jst"]=local.isoformat()
    report["audited_draw_date"]=friday.isoformat()
    report["audit_cutoff_jst"]=cutoff.isoformat()
    if report["status"] not in ("VERIFIED_PUBLISHED","MISSED_DEADLINE","BLOCKED_INCONSISTENT","SKIPPED_NO_DRAW"):
        report.update(status="BLOCKED_INCONSISTENT",ticket_count=0,
                      detail="Final audit did not resolve the canonical publication status")
    # An unknown target is not proof that a draw was due. Keep the failure
    # explicit rather than incorrectly asserting that a known issue was missed.
    if report["status"]=="MISSED_DEADLINE" and report["target_round"] is None:
        report.update(status="BLOCKED_INCONSISTENT",
                      detail="Cannot identify the audited Friday draw from recorded schedule/results")
    return report


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--repo-root",type=Path,default=Path("."))
    p.add_argument("--require-published",action="store_true")
    p.add_argument("--expected-target",type=int)
    p.add_argument("--github-output",action="store_true")
    p.add_argument("--skip-after-cutoff",action="store_true")
    p.add_argument("--final-audit",action="store_true",help="Read-only final audit of the most recent Friday cutoff")
    p.add_argument("--summary-label",default="Publication check")
    args=p.parse_args()
    if args.final_audit and (args.skip_after_cutoff or args.require_published):
        p.error("--final-audit cannot be combined with publication gate flags")
    now=datetime.now(JST)
    report=final_audit(args.repo_root,now) if args.final_audit else inspect(args.repo_root,now,skip_after_cutoff=args.skip_after_cutoff and not args.require_published)
    status=report["status"]
    print(json.dumps(report,ensure_ascii=False,sort_keys=True))
    if args.github_output:
        with open(os.environ["GITHUB_OUTPUT"],"a",encoding="utf-8") as f:
            f.write("status="+status+"\n")
            f.write("publish="+("true" if status=="NEEDS_PUBLICATION" else "false")+"\n")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a",encoding="utf-8") as f:
            f.write("### "+args.summary_label+"\n\n- Status: **"+status+"**\n- Target: "+str(report["target_round"])+"\n- "+report["detail"]+"\n\n")
            if args.final_audit:
                f.write("- Audited draw date: "+report["audited_draw_date"]+"\n- Actual check: "+report["checked_at_jst"]+"\n\n")
    if args.require_published:
        return 0 if status=="VERIFIED_PUBLISHED" and (args.expected_target is None or report["target_round"]==args.expected_target) else 1
    return 1 if status in ("MISSED_DEADLINE","BLOCKED_INCONSISTENT") else 0

if __name__=="__main__":
    raise SystemExit(main())
