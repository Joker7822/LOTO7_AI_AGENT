#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import argparse
from collections import Counter
import csv
import datetime as dt
import hashlib
import json
import re
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

import production_ticket_geometry35 as geometry35

JST = dt.timezone(dt.timedelta(hours=9))
PRED_FIELDS = [
    "prediction_id","prediction_created_at_jst","base_round","base_draw_date","target_round","target_draw_date_estimate",
    "ticket","predicted_numbers","model_version","git_sha","data_sha256","strategy_weights_json"
]
ACTUAL_FIELDS = [
    "result_id","recorded_at_jst","round","draw_date","main_numbers","bonus_numbers",
    "1等当選金額","2等当選金額","3等当選金額","4等当選金額","5等当選金額","6等当選金額",
    "carryover","source_verification","source_status","source_report_sha256"
]
RECON_FIELDS = [
    "target_round","ticket","predicted_numbers","actual_draw_date","actual_main_numbers","actual_bonus_numbers",
    "main_hits","bonus_hits","grade","prize_amount","purchase_cost","net_result","model_version","prediction_id","result_id"
]
CORRECTION_FIELDS = [
    "prediction_id","corrected_at_jst","action","reason","observed_data_sha256","expected_data_sha256"
]
LEGACY_HISTORY_FIELDS = [
    "prediction_created_at_jst","base_round","base_draw_date","target_round","target_draw_date_estimate",
    "ticket","predicted_numbers","status","actual_draw_date","actual_main_numbers","actual_bonus_numbers",
    "main_hits","bonus_hits","grade","prize_amount","checked_at_jst"
]


def now_jst() -> str:
    return dt.datetime.now(JST).isoformat(timespec="seconds")


def read_csv(path: Path) -> List[Dict[str,str]]:
    if not path.exists():
        return []
    for enc in ("utf-8-sig","utf-8","cp932","shift_jis"):
        try:
            with path.open(encoding=enc,newline="") as f:
                return [{str(k):str(v or "").strip() for k,v in r.items()} for r in csv.DictReader(f)]
        except UnicodeDecodeError:
            pass
    raise RuntimeError(f"cannot decode {path}")


def append_csv(path: Path, rows: Iterable[Dict[str,str]], fields: List[str]) -> None:
    rows=list(rows)
    if not rows:
        return
    path.parent.mkdir(parents=True,exist_ok=True)
    exists=path.exists() and path.stat().st_size>0
    with path.open("a",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields)
        if not exists:
            w.writeheader()
        for r in rows:
            w.writerow({k:r.get(k,"") for k in fields})


def write_csv(path: Path, rows: Iterable[Dict[str,str]], fields: List[str]) -> None:
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({k:r.get(k,"") for k in fields})


def rno(v:str)->Optional[int]:
    m=re.search(r"\d+",str(v or ""))
    return int(m.group()) if m else None


def nums(v:str)->Tuple[int,...]:
    return tuple(int(x) for x in re.findall(r"\d+",str(v or "")))


def fmt(ns:Iterable[int])->str:
    return " ".join(f"{x:02d}" for x in sorted(ns))


def sha_text(s:str)->str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def sha_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def money(v:str)->Optional[int]:
    m=re.search(r"([0-9,]+)\s*円",str(v or ""))
    return int(m.group(1).replace(",","")) if m else None


def grade_ticket(pred:Tuple[int,...], main:Tuple[int,...], bonus:Tuple[int,...])->Tuple[int,int,str]:
    mh=len(set(pred)&set(main))
    bh=len(set(pred)&set(bonus))
    if mh==7:g="1等"
    elif mh==6 and bh>=1:g="2等"
    elif mh==6:g="3等"
    elif mh==5:g="4等"
    elif mh==4:g="5等"
    elif mh==3 and bh>=1:g="6等"
    else:g="はずれ"
    return mh,bh,g


def invalidated_prediction_ids(corrections: Optional[Path]) -> set[str]:
    if corrections is None:
        return set()
    return {
        r.get("prediction_id","")
        for r in read_csv(corrections)
        if r.get("action")=="invalidate" and r.get("prediction_id")
    }


def active_prediction_rows(preds: Path, corrections: Optional[Path]=None) -> List[Dict[str,str]]:
    invalid=invalidated_prediction_ids(corrections)
    return [r for r in read_csv(preds) if r.get("prediction_id","") not in invalid]


def migrate_legacy(legacy:Path,preds:Path,state:Dict[str,object])->int:
    if preds.exists() or not legacy.exists():
        return 0
    out=[]
    for r in read_csv(legacy):
        target=r.get("target_round","")
        ticket=r.get("ticket","")
        pn=r.get("predicted_numbers","")
        pid=sha_text(f"{target}|{ticket}|{pn}|legacy")[:20]
        out.append({
            "prediction_id":pid,"prediction_created_at_jst":r.get("prediction_created_at_jst",""),"base_round":r.get("base_round",""),
            "base_draw_date":r.get("base_draw_date",""),"target_round":target,"target_draw_date_estimate":r.get("target_draw_date_estimate",""),
            "ticket":ticket,"predicted_numbers":pn,"model_version":"legacy-unknown",
            "git_sha":"","data_sha256":"","strategy_weights_json":"{}"
        })
    append_csv(preds,out,PRED_FIELDS)
    return len(out)


def append_prediction_invalidations(
    loto_rows: List[Dict[str,str]], preds: Path, corrections: Path, current_data_sha: str
) -> int:
    """Invalidate only provably stale non-legacy predictions; never delete frozen audit rows."""
    if not loto_rows:
        return 0
    latest=max(loto_rows,key=lambda r:rno(r.get("回別","")) or -1)
    latest_round=rno(latest.get("回別",""))
    if latest_round is None:
        return 0
    already=invalidated_prediction_ids(corrections)
    add=[]
    for p in read_csv(preds):
        pid=p.get("prediction_id","")
        if not pid or pid in already or p.get("model_version")=="legacy-unknown":
            continue
        if rno(p.get("base_round","")) != latest_round or rno(p.get("target_round","")) != latest_round+1:
            continue
        observed=p.get("data_sha256","")
        if observed and current_data_sha and observed != current_data_sha:
            add.append({
                "prediction_id":pid,
                "corrected_at_jst":now_jst(),
                "action":"invalidate",
                "reason":"base_round_current_but_data_sha_mismatch",
                "observed_data_sha256":observed,
                "expected_data_sha256":current_data_sha,
            })
    append_csv(corrections,add,CORRECTION_FIELDS)
    return len(add)


def _validated_ticket_rows(ticket_rows: List[Dict[str,str]]) -> List[Dict[str,str]]:
    if len(ticket_rows)!=5:
        raise RuntimeError(f"expected exactly 5 Production tickets, got {len(ticket_rows)}")
    out=[]
    seen=set()
    for i,tr in enumerate(ticket_rows,1):
        ns=tuple(sorted(nums(tr.get("numbers",""))))
        if len(ns)!=7 or len(set(ns))!=7 or any(n<1 or n>37 for n in ns):
            raise RuntimeError(f"invalid Production ticket {i}: {tr.get('numbers','')}")
        ticket=str(tr.get("ticket") or i)
        if ticket in seen:
            raise RuntimeError(f"duplicate ticket id: {ticket}")
        seen.add(ticket)
        out.append({"ticket":ticket,"numbers":fmt(ns)})
    return out


def append_current_predictions(
    loto_rows, ticket_rows, preds:Path, state:Dict[str,object],
    current_data_sha: Optional[str]=None, corrections: Optional[Path]=None,
    created_at: Optional[str]=None
)->int:
    """Freeze a Production prediction. This is publisher-only; audit checkpoints must not call it."""
    if not loto_rows:
        raise RuntimeError("cannot freeze Production without LOTO7 history")
    latest=max(loto_rows,key=lambda r:rno(r.get("回別","")) or -1)
    base=rno(latest.get("回別",""))
    if base is None:
        raise RuntimeError("latest round is missing")
    target=base+1

    existing=[
        r for r in active_prediction_rows(preds,corrections)
        if rno(r.get("target_round",""))==target
    ]
    if existing:
        if len(existing)!=5:
            raise RuntimeError(f"frozen target 第{target}回 has {len(existing)} active tickets, expected 5")
        if target >= geometry35.MIN_TARGET_ROUND:
            geometry35.validate_issued_rows(existing, target)
        return 0

    if current_data_sha is not None and str(state.get("data_sha256","")) != current_data_sha:
        raise RuntimeError("refusing Production freeze: agent_state data SHA does not match loto7.csv")
    if rno(state.get("latest_round","")) != base:
        raise RuntimeError("refusing Production freeze: agent_state latest_round does not match loto7.csv")
    if rno(state.get("target_round","")) != target:
        raise RuntimeError("refusing Production freeze: agent_state target_round is not next draw")

    tickets=_validated_ticket_rows(list(ticket_rows))
    if target >= geometry35.MIN_TARGET_ROUND:
        expected_policy = geometry35.publication_policy_for_target(target)
        if (state.get("production_ticket_policy_version") != expected_policy
                or not str(state.get("model_version", "")).endswith("+" + expected_policy)):
            raise RuntimeError("refusing Production freeze without disjoint35 policy (expected target-specific version)")
        if expected_policy in (geometry35.RANKED_VERSION, geometry35.COMBINATION_VERSION, geometry35.ROI_CASH_VERSION, geometry35.ROI_COOCCURRENCE_VERSION):
            ranked = state.get("production_rank_order")
            if (not isinstance(ranked, list)
                    or len(ranked) != 37 or
                    any(type(n) is not int for n in ranked)
                    or sorted(ranked) != list(range(1, 38))
                    or state.get("production_rank_base_data_sha256") != current_data_sha
                    or state.get("production_rank_model_version") != str(
                        state.get("model_version", "")
                    ).split("+", 1)[0]):
                raise RuntimeError("refusing ranked Production without valid Champion ranking")
            expected_tickets = [
                tuple(sorted(ranked[i:i + 7])) for i in range(0, 35, 7)
            ]
            if expected_policy == geometry35.COMBINATION_VERSION:
                if (state.get("production_roi_primary_kpi") !=
                        "public_historical_payout_yen_divided_by_1500_yen_per_round"
                        or state.get("production_roi_prediction_skill_confirmed") is not False
                        or state.get("production_expected_future_roi") is not None
                        or state.get("production_purchase_automation") is not False
                        or state.get("production_reference_cost_yen_for_five_tickets") != 1500
                        or state.get("production_roi_governance") !=
                        "prospective_oos_required_no_purchase_authorization"):
                    raise RuntimeError("refusing combination Production without ROI financial governance")
                from combination_agent35_core import AgentConfig, candidate_from_history
                import numpy as np
                # Recompute independently using only preceding canonical rows.
                # Never trust a claimed optimizer output without replaying it.
                config = AgentConfig()
                if (state.get("production_combo_agent_version") != expected_policy
                        or state.get("production_combo_config") != {
                            "lookback": config.lookback,
                            "half_life": config.half_life,
                            "prior_equivalent_draws": config.prior_equivalent_draws,
                            "max_swaps": config.max_swaps,
                            "min_improvement": config.min_improvement,
                        }
                        or state.get("production_combo_training_rows") != base
                        or state.get("production_combo_training_data_sha256") != current_data_sha):
                    raise RuntimeError("refusing combination Production without exact frozen AI configuration")
                ordered_rows = sorted(loto_rows, key=lambda r: rno(r.get("回別", "")) or -1)
                if (len(ordered_rows) != base or
                        [rno(r.get("回別", "")) for r in ordered_rows] != list(range(1, base + 1))):
                    raise RuntimeError("refusing combination Production without complete preceding draw history")
                history = np.zeros((base, 37), dtype=np.int8)
                for hindex, raw_row in enumerate(ordered_rows):
                    numbers = nums(raw_row.get("本数字", ""))
                    if (len(numbers) != 7 or len(set(numbers)) != 7
                            or any(not 1 <= n <= 37 for n in numbers)):
                        raise RuntimeError("refusing combination Production with invalid prior draw")
                    history[hindex, np.asarray(numbers, dtype=int) - 1] = 1
                expected_tickets, combo_meta = candidate_from_history(history, ranked, config)
                digest = geometry35.combination_layout_sha256(
                    target_round=target, data_sha=current_data_sha,
                    champion_version=str(state["production_rank_model_version"]),
                    ranking=ranked, tickets=expected_tickets, config=config,
                )
                if (state.get("production_combo_layout_sha256") != digest
                        or state.get("production_combo_swaps") != combo_meta["swap_count"]
                        or not isinstance(state.get("production_combo_training_objective_gain"), (int, float))
                        or abs(float(state["production_combo_training_objective_gain"])
                               - combo_meta["training_objective_gain"]) > 1e-9):
                    raise RuntimeError("refusing combination Production without authentic AI layout digest")
            if expected_policy == geometry35.ROI_CASH_VERSION:
                # Operator-directed policy switch is NOT future OOS validation.
                # Relearn deterministically from the source rows available before
                # this target, not from a modifiable candidate ticket file.
                from dataclasses import asdict
                from production_roi_cash35_v2 import (
                    ALGORITHM_VERSION, SELECTION_AUTHORITY, CashAgentConfig,
                    candidate_from_canonical_rows, layout_sha256,
                )
                import math
                cfg = CashAgentConfig()
                gain = state.get("production_roi_cash_v2_training_cash_objective_gain_yen_per_draw")
                if (
                    state.get("production_roi_cash_v2_algorithm_version") != ALGORITHM_VERSION
                    or state.get("production_roi_cash_v2_config") != asdict(cfg)
                    or state.get("production_roi_cash_v2_training_rows") != base
                    or state.get("production_roi_cash_v2_training_data_sha256") != current_data_sha
                    or state.get("production_roi_cash_v2_selection_authority") != SELECTION_AUTHORITY
                    or state.get("production_roi_cash_v2_target_outcome_used") is not False
                    or state.get("production_promotion_method") !=
                       "explicit_operator_policy_switch_without_proven_future_roi"
                    or state.get("production_roi_prediction_skill_confirmed") is not False
                    or state.get("production_expected_future_roi") is not None
                    or state.get("production_purchase_automation") is not False
                    or state.get("production_roi_governance") !=
                       "prospective_oos_required_no_purchase_authorization"
                    or state.get("production_reference_cost_yen_for_five_tickets") != 1500
                    or type(state.get("production_roi_cash_v2_swaps")) is not int
                    or not isinstance(gain, (float, int))
                    or isinstance(gain, bool)
                    or not math.isfinite(gain)
                ):
                    raise RuntimeError("refusing ROI-cash v2 Production without exact operator authority and safe provenance")
                ordered_rows = sorted(loto_rows, key=lambda r:rno(r.get("回別","")) or -1)
                if (len(ordered_rows) != base
                        or [rno(r.get("回別","")) for r in ordered_rows] != list(range(1,base+1))):
                    raise RuntimeError("refusing ROI-cash v2 Production without complete preceding draw history")
                try:
                    expected_tickets, roi_meta = candidate_from_canonical_rows(
                        ordered_rows, ranked, cfg
                    )
                except (ValueError, TypeError, AssertionError) as exc:
                    raise RuntimeError("refusing ROI-cash v2 Production without verified prize history") from exc
                expected_digest = layout_sha256(
                    target_round=target, data_sha=current_data_sha,
                    champion_version=str(state["production_rank_model_version"]),
                    ranking=ranked, tickets=expected_tickets, config=cfg
                )
                if (
                    state.get("production_roi_cash_v2_layout_sha256") != expected_digest
                    or state.get("production_roi_cash_v2_swaps") != roi_meta["swaps"]
                    or abs(float(gain)-roi_meta["training_cash_objective_gain_yen_per_draw"]) > 1e-9
                ):
                    raise RuntimeError("refusing ROI-cash v2 Production without exact cash-trained model output")
            if expected_policy == geometry35.ROI_COOCCURRENCE_VERSION:
                from production_roi_cooccurrence35_v4 import candidate_from_canonical_rows, provenance
                if (state.get("production_promotion_method") != "explicit_operator_policy_switch_without_proven_future_roi"
                        or state.get("production_roi_prediction_skill_confirmed") is not False
                        or state.get("production_expected_future_roi") is not None
                        or state.get("production_purchase_automation") is not False
                        or state.get("production_roi_governance") != "prospective_oos_required_no_purchase_authorization"
                        or state.get("production_reference_cost_yen_for_five_tickets") != 1500):
                    raise RuntimeError("refusing ROI v4 Production without financial governance")
                ordered_rows = sorted(loto_rows, key=lambda r:rno(r.get("回別","")) or -1)
                if len(ordered_rows) != base or [rno(r.get("回別","")) for r in ordered_rows] != list(range(1,base+1)):
                    raise RuntimeError("refusing ROI v4 Production without complete preceding draw history")
                try:
                    expected_tickets, meta = candidate_from_canonical_rows(ordered_rows, ranked)
                    expected_meta = provenance(target_round=target, data_sha=current_data_sha,
                        champion_version=str(state["production_rank_model_version"]),
                        ranking=ranked, tickets=expected_tickets, meta=meta)
                except (ValueError, TypeError, AssertionError) as exc:
                    raise RuntimeError("refusing ROI v4 Production without verified prize history") from exc
                actual_meta={k:state.get(k) for k in expected_meta}
                if json.dumps(actual_meta,sort_keys=True,allow_nan=False) != json.dumps(expected_meta,sort_keys=True,allow_nan=False):
                    raise RuntimeError("refusing ROI v4 Production without authentic layout provenance")
            actual_tickets = [tuple(nums(ticket["numbers"])) for ticket in tickets]
            if actual_tickets != expected_tickets:
                raise RuntimeError("refusing ranked Production: tickets disagree with Champion ranking")
        # A forged candidate CSV or a second publisher must not bypass the
        # shared append-only ledger. Validate BEFORE any prediction is appended.
        from balanced_uniform_portfolio import validate_portfolio
        validate_portfolio([
            tuple(nums(ticket["numbers"])) for ticket in tickets
        ])
    created=created_at or now_jst()
    est=""
    try:
        est=(dt.date.fromisoformat(latest.get("抽せん日",""))+dt.timedelta(days=7)).isoformat()
    except ValueError:
        pass
    weights=json.dumps(state.get("expert_weights",{}),ensure_ascii=False,sort_keys=True)
    rows=[]
    for tr in tickets:
        pn=tr["numbers"]
        ticket=tr["ticket"]
        pid=sha_text(f"{target}|{ticket}|{pn}|{created}")[:20]
        rows.append({
            "prediction_id":pid,"prediction_created_at_jst":created,
            "base_round":latest.get("回別",f"第{base}回"),"base_draw_date":latest.get("抽せん日",""),
            "target_round":f"第{target}回","target_draw_date_estimate":est,
            "ticket":ticket,"predicted_numbers":pn,
            "model_version":str(state.get("model_version","")),"git_sha":str(state.get("git_sha","")),
            "data_sha256":str(state.get("data_sha256","")),"strategy_weights_json":weights
        })
    append_csv(preds,rows,PRED_FIELDS)
    return len(rows)


def append_actual_snapshots(
    loto_rows,preds:Path,actuals:Path,source_report:Path,corrections:Optional[Path]=None
)->int:
    observed=active_prediction_rows(preds,corrections)+recovered_prediction_rows(preds,corrections)
    targets={rno(r.get("target_round","")) for r in observed}-{None}
    existing=read_csv(actuals)
    latest_by={}
    for r in existing:
        n=rno(r.get("round",""))
        latest_by[n]=r
    src={}
    if source_report.exists():
        try:
            src=json.loads(source_report.read_text(encoding="utf-8"))
        except Exception:
            src={}
    sr_sha=hashlib.sha256(source_report.read_bytes()).hexdigest() if source_report.exists() else ""
    add=[]
    for row in loto_rows:
        n=rno(row.get("回別",""))
        if n not in targets:
            continue
        main=fmt(nums(row.get("本数字","")))
        bonus=fmt(nums(row.get("ボーナス数字","")))
        if len(nums(main))!=7 or len(nums(bonus))!=2:
            continue
        payload={
            "round":f"第{n}回","draw_date":row.get("抽せん日",""),
            "main_numbers":main,"bonus_numbers":bonus,
            **{f"{i}等当選金額":row.get(f"{i}等当選金額","") for i in range(1,7)},
            "carryover":row.get("キャリーオーバー","")
        }
        signature=sha_text(json.dumps(payload,ensure_ascii=False,sort_keys=True))[:20]
        try:
            source_round=int((src.get("latest") or {}).get("round"))
        except (TypeError,ValueError,AttributeError):
            source_round=None
        if n==source_round:
            provenance={
                "source_verification":str(src.get("verification","unknown")),
                "source_status":str(src.get("status","unknown")),
                "source_report_sha256":sr_sha
            }
        else:
            provenance={
                "source_verification":"historical_csv_not_cross_validated_this_run",
                "source_status":"historical","source_report_sha256":""
            }
        prior=latest_by.get(n,{})
        same=prior.get("result_id")==signature
        upgraded=(provenance["source_status"]=="ok"
                  and provenance["source_verification"]=="verified_two_result_sources"
                  and (prior.get("source_status")!="ok"
                       or prior.get("source_verification")!="verified_two_result_sources"))
        # Append a corroboration upgrade even when draw numbers and payouts
        # are unchanged. Never downgrade a prior identical trusted snapshot.
        if same and not upgraded:
            continue
        payload.update({"result_id":signature,"recorded_at_jst":now_jst(),**provenance})
        add.append(payload)
        latest_by[n]=payload
    append_csv(actuals,add,ACTUAL_FIELDS)
    return len(add)


def reconcile(
    preds:Path,actuals:Path,recon:Path,corrections:Optional[Path]=None, *, recovered_only: bool=False
)->List[Dict[str,str]]:
    ps=recovered_prediction_rows(preds,corrections) if recovered_only else active_prediction_rows(preds,corrections)
    aa=read_csv(actuals)
    latest={}
    for a in aa:
        n=rno(a.get("round",""))
        latest[n]=a
    rows=[]
    for p in ps:
        n=rno(p.get("target_round",""))
        a=latest.get(n)
        if not a:
            continue
        if recovered_only and (a.get("source_status") != "ok" or a.get("source_verification") != "verified_two_result_sources"):
            continue
        pred=nums(p.get("predicted_numbers",""))
        main=nums(a.get("main_numbers",""))
        bonus=nums(a.get("bonus_numbers",""))
        if len(pred)!=7 or len(main)!=7 or len(bonus)!=2:
            continue
        mh,bh,g=grade_ticket(pred,main,bonus)
        amount="0円" if g=="はずれ" else a.get(f"{g}当選金額","") or "確認できません"
        val=money(amount)
        cost=300
        rows.append({
            "target_round":p.get("target_round",""),"ticket":p.get("ticket",""),
            "predicted_numbers":p.get("predicted_numbers",""),"actual_draw_date":a.get("draw_date",""),
            "actual_main_numbers":a.get("main_numbers",""),"actual_bonus_numbers":a.get("bonus_numbers",""),
            "main_hits":str(mh),"bonus_hits":str(bh),"grade":g,"prize_amount":amount,
            "purchase_cost":"" if recovered_only else f"{cost}円",
            "net_result":"" if recovered_only else (f"{val-cost}円" if val is not None else "確認できません"),
            "model_version":p.get("model_version",""),"prediction_id":p.get("prediction_id",""),
            "result_id":a.get("result_id","")
        })
    write_csv(recon,rows,RECON_FIELDS)
    return rows


RECOVERY_REASON = "publication_failed_recovered_from_predraw_log_not_formally_issued"


def recovered_prediction_rows(preds: Path, corrections: Optional[Path]) -> List[Dict[str,str]]:
    """Actual pre-draw predictions recovered after failed publication; not issued."""
    if corrections is None:
        return []
    events = {r["prediction_id"]: r for r in read_csv(corrections)
              if r.get("action") == "invalidate" and r.get("reason") == RECOVERY_REASON}
    grouped = {}
    for row in read_csv(preds):
        if row.get("prediction_id") in events:
            grouped.setdefault(rno(row.get("target_round","")), []).append(row)
    result = []
    for target, rows in grouped.items():
        try:
            geometry35.validate_issued_rows(rows, target)
            rows.sort(key=lambda r: int(r["ticket"]))
            if len({r["prediction_id"] for r in rows}) != 5:
                continue
            if any(len({r.get(key) for r in rows}) != 1 for key in (
                    "prediction_created_at_jst","base_round","base_draw_date",
                    "target_draw_date_estimate","model_version","data_sha256")):
                continue
            first = rows[0]
            times = {events[r["prediction_id"]]["corrected_at_jst"] for r in rows}
            if len(times) != 1 or rno(first["base_round"]) != target - 1:
                continue
            made = dt.datetime.fromisoformat(first["prediction_created_at_jst"])
            recovered = dt.datetime.fromisoformat(next(iter(times)))
            cutoff = dt.datetime.fromisoformat(first["target_draw_date_estimate"] + "T18:00:00+09:00")
            if made.tzinfo is None or recovered.tzinfo is None or not made < cutoff <= recovered:
                continue
            result.extend(rows)
        except (ValueError, KeyError, TypeError):
            continue
    return result


def render_recovered_prediction(preds: Path, corrections: Optional[Path], target: Optional[int]) -> Optional[str]:
    rows = [r for r in recovered_prediction_rows(preds, corrections)
            if rno(r["target_round"]) == target]
    if not rows:
        return None
    first = rows[0]
    events = {r["prediction_id"]: r for r in read_csv(corrections)
              if r.get("reason") == RECOVERY_REASON}
    recovered = events[first["prediction_id"]]["corrected_at_jst"]
    lines = ["LOTO7 最新予測", "=" * 56, f"対象回: 第{target}回",
             "Production: 実予測生成済み（復旧登録・正式発行は未完了）",
             f"予測基準: {first['base_round']} / {first['base_draw_date']}",
             f"予測作成(JST): {first['prediction_created_at_jst']}",
             f"復旧登録(JST): {recovered}", f"モデル: {first['model_version']}", ""]
    lines += [f"{r['ticket']}. {r['predicted_numbers']}" for r in rows]
    return "\n".join(lines) + "\n"


def render_latest(
    preds:Path,corrections:Optional[Path]=None,latest_actual_round:Optional[int]=None
)->str:
    ps=active_prediction_rows(preds,corrections)
    if latest_actual_round is not None:
        ps=[p for p in ps if (rno(p.get("target_round","")) or -1)>latest_actual_round]
    if not ps:
        next_round=(latest_actual_round+1) if latest_actual_round is not None else None
        recovered=render_recovered_prediction(preds,corrections,next_round)
        if recovered is not None:
            return recovered
        lines=["LOTO7 最新予測","="*56]
        if next_round is not None:
            lines.append(f"対象回: 第{next_round}回")
        lines += ["Production: 未発行","発行予定: 金曜13:00〜17:00 JST（17:00前に正式発行）",""]
        return "\n".join(lines)
    target=max(rno(p.get("target_round","")) or -1 for p in ps)
    rr=sorted(
        [p for p in ps if rno(p.get("target_round",""))==target],
        key=lambda r:int(r.get("ticket") or 999)
    )
    f=rr[0]
    lines=[
        "LOTO7 最新予測","="*56,f"対象回: 第{target}回",
        f"予測基準: {f.get('base_round','')} / {f.get('base_draw_date','')}",
        f"予測作成(JST): {f.get('prediction_created_at_jst','')}",
        f"モデル: {f.get('model_version','')}",""
    ]
    lines += [f"{r.get('ticket','')}. {r.get('predicted_numbers','')}" for r in rr]
    return "\n".join(lines)+"\n"


def grade_summary(draws: List[List[str]], excluded: int) -> List[str]:
    """Summarize complete five-ticket draws. Each threshold counts a draw once."""
    def rate(count: int, total: int) -> str:
        return f"{count}/{total}（{count / total:.2%}）" if total else "対象なし"

    grades = [f"{i}等" for i in range(1, 7)]
    tickets = [grade for draw in draws for grade in draw]
    lines = [
        "【正式予測の当選率】5口すべて照合済みの回のみ集計",
        f"対象 {len(draws)}回・{len(tickets)}口 / 判定待ち・不完全 {excluded}回",
        "抽選回別（同じ回に複数口当選しても1回）",
    ]
    for threshold in (6, 5, 4):
        eligible = set(grades[:threshold])
        hits = sum(not eligible.isdisjoint(draw) for draw in draws)
        lines.append(f"{threshold}等以上 {rate(hits, len(draws))}")
    lines.append(f"全当選口の割合 {rate(sum(g in grades for g in tickets), len(tickets))}")
    lines.append("等級別（各等級のみ）")
    for grade in grades:
        count = sum(grade in draw for draw in draws)
        lines.append(f"{grade} 抽選回 {rate(count, len(draws))} / 口数 {rate(tickets.count(grade), len(tickets))}")
    return lines


def loss_detail(rows: List[Dict[str, str]]) -> Optional[Tuple[int, int, str]]:
    """Inspect five reconciled losing tickets in ticket order, counting shared numbers once."""
    if len(rows) != 5 or not rows[0].get("target_round"):
        return None
    main = nums(rows[0].get("actual_main_numbers", ""))
    bonus = nums(rows[0].get("actual_bonus_numbers", ""))
    if (len(main) != 7 or len(bonus) != 2 or len(set(main + bonus)) != 9
            or not all(1 <= n <= 37 for n in main + bonus)):
        return None

    pool = set()
    hits = []
    for row in rows:
        ticket = nums(row.get("predicted_numbers", ""))
        if (len(ticket) != 7 or len(set(ticket)) != 7 or not all(1 <= n <= 37 for n in ticket)
                or sorted(nums(row.get("actual_main_numbers", ""))) != sorted(main)
                or sorted(nums(row.get("actual_bonus_numbers", ""))) != sorted(bonus)):
            return None
        mh, bh, grade = grade_ticket(ticket, main, bonus)
        if (grade != "はずれ" or row.get("grade") != grade
                or (str(mh), str(bh)) != (row.get("main_hits"), row.get("bonus_hits"))):
            return None
        pool.update(ticket)
        hits.append(mh)

    missing = set(main) - pool
    covered = 7 - len(missing)
    best = max(hits)
    detail = (f"{rows[0]['target_round']} 本数字 {covered}/7・未採用 {fmt(missing) or 'なし'}"
              f"・各口 {'/'.join(map(str, hits))}・最多 {best}個")
    if best == 3:
        detail += "・本数字3個の口にボーナスなし" if pool.intersection(bonus) else "・ボーナス未採用"
    return covered, best, detail


def loss_summary(losses: List[List[Dict[str, str]]]) -> List[str]:
    details = [result for rows in losses if (result := loss_detail(rows)) is not None]
    spread = sum(covered >= 4 for covered, _, _ in details)
    all_seven = sum(covered == 7 for covered, _, _ in details)
    near = sum(best == 3 for _, best, _ in details)
    return [
        f"【全5口落選の内訳】分析 {len(details)}回・照合不整合 {len(losses)-len(details)}回",
        f"本数字が5口合計で4個以上、各口3個以下 {spread}回（うち全7個を含む回 {all_seven}回）",
        f"本数字が5口合計で3個以下 {len(details)-spread}回",
        f"最多3個一致で同じ口にボーナスなし {near}回（上記の内数）",
        "本数字は重複を除いて集計。各口は1〜5口目の本数字一致数。抽選後の分析です。",
        *(detail for _, _, detail in details),
    ]


def exclusion_choices(past):
    """Use only the preceding 104 draws, breaking ties by ascending number."""
    if len(past) != 104:
        raise ValueError("104 prior draws required")
    short = Counter(n for draw in past[-26:] for n in draw)
    long = Counter(n for draw in past for n in draw)
    last = {n: i for i, draw in enumerate(past) for n in draw}
    return {
        name: set(sorted(range(1, 38), key=score)[:2])
        for name, score in [
            ("直近26回の低頻度", lambda n: short[n]),
            ("直近104回の低頻度", lambda n: long[n]),
            ("未出期間が長い順", lambda n: last.get(n, -1)),
        ]
    }


def exclusion_summary(issued, history):
    """Compare published disjoint portfolios and retrospective rules on identical dates."""
    universe = set(range(1, 38))
    draws = {}
    for row in history:
        t = rno(row.get("回別", ""))
        numbers = nums(row.get("本数字", ""))
        if t is None or t in draws or len(numbers) != 7 or len(set(numbers) & universe) != 7:
            return ["【除外2数字の検証】抽選履歴の重複または不正のため集計保留"]
        draws[t] = set(numbers)

    def stats(label, values):
        return (f"{label} {values.count(0)}/{len(values)}（{values.count(0)/len(values):.2%}）"
                f"・本数字を1個除外 {values.count(1)}回・2個除外 {values.count(2)}回")

    actual = {}
    details = []
    for t, rows in sorted(issued.items(), reverse=True):
        tickets = [nums(r.get("predicted_numbers", "")) for r in rows]
        pool = set().union(*tickets)
        if len(tickets) != 5 or any(len(x) != 7 for x in tickets) or len(pool & universe) != 35:
            continue
        if t not in draws or any(sorted(nums(r.get("actual_main_numbers", ""))) != sorted(draws[t])
                                 for r in rows):
            return ["【除外2数字の検証】正式照合と抽選履歴の不一致のため集計保留"]
        pair = universe - pool
        missed = pair & draws[t]
        actual[t] = len(missed)
        details.append(f"第{t}回 除外 {fmt(pair)}・うち本数字 {fmt(missed) or 'なし'}")

    lines = ["【除外2数字の検証】成功は本数字を1個も除外しなかった回（当選率とは別指標）",
             f"無作為に2個選ぶ場合の成功率 {30*29/(37*36):.2%}（ボーナス対象外）",
             f"正式5口で35数字を使用した回のみ。対象外 {len(issued)-len(actual)}回"]
    if actual:
        lines.append(stats("正式発行", list(actual.values())))

    scores = {}
    for t, main in sorted(draws.items()):
        past = [draws.get(i) for i in range(t - 104, t)]
        if None in past:
            continue
        for label, pair in exclusion_choices(past).items():
            scores.setdefault(label, {})[t] = len(pair & main)
    if scores:
        rounds = sorted(next(iter(scores.values())))
        common = sorted(actual.keys() & set(rounds))
        lines.append(f"過去検証 第{rounds[0]}〜{rounds[-1]}回（直前104回が揃う回のみ、同順位は小さい数字優先）")
        lines.extend(stats(label, list(values.values())) for label, values in scores.items())
        if common:
            lines.append("正式発行と同じ回だけで比較（研究用・本番への自動採用なし）")
            lines.append(stats("正式発行", [actual[t] for t in common]))
            for label, values in scores.items():
                better = sum(values[t] == 0 < actual[t] for t in common)
                worse = sum(actual[t] == 0 < values[t] for t in common)
                lines.append(stats(label, [values[t] for t in common])
                             + f"・研究のみ成功 {better}回・正式のみ成功 {worse}回")
    else:
        lines.append("過去検証に必要な連続104回分の履歴が不足")
    return lines + details


def render_results(
    preds:Path,actuals:Path,recon_rows:List[Dict[str,str]],corrections:Optional[Path]=None,
    history=None
)->str:
    ps=active_prediction_rows(preds,corrections)
    by_t={}
    rec_by={}
    complete_draws=[]
    issued={}
    losses=[]
    excluded=0
    for p in ps:
        by_t.setdefault(rno(p.get("target_round","")),[]).append(p)
    for r in recon_rows:
        key=(rno(r.get("target_round","")),r.get("ticket",""),r.get("prediction_id",""))
        rec_by[key]=r if key not in rec_by else None
    total_cost=0
    total_win=0
    unknown=False
    wins=0
    lines=["LOTO7 予測・当選照合 累積レポート",f"更新日時(JST): {now_jst()}","="*80,""]
    for t in sorted([x for x in by_t if x is not None],reverse=True):
        rr=sorted(by_t[t],key=lambda r:int(r.get("ticket") or 999))
        lines += [f"[第{t}回]",f"予測基準: {rr[0].get('base_round','')} / {rr[0].get('base_draw_date','')}","-"*80]
        grades=[]
        matched=[]
        result_ids=set()
        for p in rr:
            r=rec_by.get((t,p.get("ticket",""),p.get("prediction_id","")))
            if not r:
                lines.append(f"予測{p.get('ticket')}: {p.get('predicted_numbers')} | 判定待ち")
                continue
            matched.append(r)
            grades.append(r.get("grade",""))
            result_ids.add(r.get("result_id",""))
            total_cost+=300
            val=money(r.get("prize_amount",""))
            if val is None:
                unknown=True
            else:
                total_win+=val
            if r.get("grade")!="はずれ":
                wins+=1
            lines.append(
                f"予測{p.get('ticket')}: {p.get('predicted_numbers')} | "
                f"本{r.get('main_hits')} B{r.get('bonus_hits')} | {r.get('grade')} | {r.get('prize_amount')}"
            )
        if (len(rr)==len(grades)==5 and {p.get("ticket") for p in rr}==set("12345")
                and len(result_ids)==1 and "" not in result_ids
                and all(g=="はずれ" or re.fullmatch("[1-6]等",g) for g in grades)):
            complete_draws.append(grades)
            issued[t]=matched
            if grades == ["はずれ"] * 5:
                losses.append(matched)
        else:
            excluded+=1
        lines.append("")
    lines[4:4]=grade_summary(complete_draws,excluded)+[""]+loss_summary(losses)+[""]
    if history is not None:
        lines.extend(exclusion_summary(issued, history) + [""])
        from research.layout_swap_replay import official_report
        lines.extend(official_report(issued, history) + [""])
    roi=(total_win/total_cost*100) if total_cost else 0.0
    lines += [
        "="*80,f"照合済み購入額: {total_cost:,}円",f"確認済み当選額: {total_win:,}円",
        f"差引: {total_win-total_cost:,}円",
        f"回収率: {roi:.2f}%" if not unknown else f"回収率(確認済み分): {roi:.2f}%",
        f"当選口数: {wins}","",
        "※ predictions.csv / actual_results.csv はappend-only、prediction_corrections.csvは無効化イベント台帳です。"
    ]
    return "\n".join(lines)+"\n"


def write_prediction_history_view(
    history:Path,preds:Path,recon_rows:List[Dict[str,str]],corrections:Optional[Path]=None
)->None:
    ps=active_prediction_rows(preds,corrections)
    rec_by={(r.get("prediction_id","")):r for r in recon_rows}
    generated=now_jst()
    rows=[]
    for p in ps:
        r=rec_by.get(p.get("prediction_id",""))
        checked=r is not None
        rows.append({
            "prediction_created_at_jst":p.get("prediction_created_at_jst",""),
            "base_round":p.get("base_round",""),"base_draw_date":p.get("base_draw_date",""),
            "target_round":p.get("target_round",""),"target_draw_date_estimate":p.get("target_draw_date_estimate",""),
            "ticket":p.get("ticket",""),"predicted_numbers":p.get("predicted_numbers",""),
            "status":"checked" if checked else "pending",
            "actual_draw_date":r.get("actual_draw_date","") if r else "",
            "actual_main_numbers":r.get("actual_main_numbers","") if r else "",
            "actual_bonus_numbers":r.get("actual_bonus_numbers","") if r else "",
            "main_hits":r.get("main_hits","") if r else "",
            "bonus_hits":r.get("bonus_hits","") if r else "",
            "grade":r.get("grade","") if r else "",
            "prize_amount":r.get("prize_amount","") if r else "",
            "checked_at_jst":generated if checked else "",
        })
    write_csv(history,rows,LEGACY_HISTORY_FIELDS)


def render_status(
    loto_rows,preds:Path,recon_rows,state:Dict[str,object],source:Dict[str,object],
    corrections:Optional[Path]=None
)->str:
    latest=max(loto_rows,key=lambda r:rno(r.get("回別","")) or -1)
    latest_no=rno(latest.get("回別","")) or -1
    ps=active_prediction_rows(preds,corrections)
    pending_rows=[p for p in ps if (rno(p.get("target_round","")) or -1)>latest_no]
    target=max([rno(p.get("target_round","")) or -1 for p in pending_rows],default=latest_no+1)
    checked={(r.get("prediction_id","")) for r in recon_rows}
    pending=sum(1 for p in pending_rows if p.get("prediction_id","") not in checked)
    publish_state="発行済み" if pending_rows else "未発行"
    return f"""# LOTO7 AI Agent Status

- 更新日時 (JST): **{now_jst()}**
- 最新取得回: **{latest.get('回別','')} / {latest.get('抽せん日','')}**
- 最新Production対象: **第{target}回（{publish_state}）**
- 未照合予測: **{pending}口**
- モデル: **{state.get('model_version','確認できません')}**
- データSHA256: `{state.get('data_sha256','')}`
- ソース検証: **{source.get('verification',source.get('status','確認できません'))}**
- 取得状態: **{source.get('status','確認できません')}**

> Productionの新規凍結は金曜13:00以上17:00未満 JSTのProduction publisher系統のみが行います（通常目標13:00〜15:00、安全なpush開始は16:59未満）。通常checkpointは既存の凍結台帳を照合・表示するだけです。
"""


def main()->int:
    ap=argparse.ArgumentParser()
    ap.add_argument("--loto-csv",type=Path,default=Path("loto7.csv"))
    ap.add_argument("--tickets-csv",type=Path,default=Path("loto7_agent_output/candidate_tickets.csv"))
    ap.add_argument("--out-dir",type=Path,default=Path("loto7_agent_output"))
    ap.add_argument("--status-md",type=Path,default=Path("STATUS.md"))
    args=ap.parse_args()

    out=args.out_dir
    state={}
    source={}
    sp=out/"agent_state.json"
    sr=out/"source_validation.json"
    if sp.exists():
        state=json.loads(sp.read_text(encoding="utf-8"))
    if sr.exists():
        source=json.loads(sr.read_text(encoding="utf-8"))

    preds=out/"predictions.csv"
    actuals=out/"actual_results.csv"
    recon=out/"reconciliation.csv"
    corrections=out/"prediction_corrections.csv"
    history=out/"prediction_history.csv"

    migrate_legacy(history,preds,state)
    loto=read_csv(args.loto_csv)
    current_sha=sha_file(args.loto_csv)
    invalidated=append_prediction_invalidations(loto,preds,corrections,current_sha)

    if not actuals.exists():
        write_csv(actuals,[],ACTUAL_FIELDS)
    append_actual_snapshots(loto,preds,actuals,sr,corrections)
    rec=reconcile(preds,actuals,recon,corrections)
    if recovered_prediction_rows(preds,corrections):
        reconcile(preds,actuals,out/"recovered_prediction_reconciliation.csv",corrections,recovered_only=True)
    write_prediction_history_view(history,preds,rec,corrections)

    latest_actual=max((rno(r.get("回別","")) or -1 for r in loto),default=-1)
    (out/"latest_prediction.txt").write_text(
        render_latest(preds,corrections,latest_actual),encoding="utf-8"
    )
    (out/"prediction_results.txt").write_text(
        render_results(preds,actuals,rec,corrections,history=loto),encoding="utf-8"
    )
    args.status_md.write_text(
        render_status(loto,preds,rec,state,source,corrections),encoding="utf-8"
    )
    print(
        f"[AUDIT] active_predictions={len(active_prediction_rows(preds,corrections))} "
        f"invalidated_now={invalidated} actual_snapshots={len(read_csv(actuals))} reconciled={len(rec)}"
    )
    return 0


if __name__=="__main__":
    raise SystemExit(main())
