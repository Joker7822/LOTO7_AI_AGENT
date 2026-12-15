"""Chronological exploratory comparison v5 against identical v4/v2/control ranks."""
import argparse
import csv
import json
from pathlib import Path
import numpy as np
from numbers import Integral
from roi_operational_risk import _cashflow_diagnostics, _paired_block_resampling
from roi_first_governance import ROUND_COST_YEN
from first_prize_research import checked_source
from loto7_evolving_agent import make_history,read_csv_flexible
from research.roi_cash_agent_v2_replay import _source_tables
from research.roi_cash_robust_v3 import refine
from research.roi_cash_robust_v3_replay import grade
from research.roi_cash_cooccurrence_v4 import refine_cooccurrence
from research.roi_cash_multiscale_v5 import refine_multiscale,VERSION,MIN_HISTORY

ARMS=("v5","v4","v3","v2","rank","matched32")


def compare_v4_v5_cash_risk(records):
    """Compare single-portfolio cashflows; matched32 is not a single portfolio."""
    if not records:
        return {"status": "insufficient_history", "authorizes_promotion": False}
    ids = [r["round"] for r in records]
    if ids != list(range(ids[0], ids[-1] + 1)):
        raise ValueError("cash risk requires consecutive chronological rounds")
    cash = {arm: [r[arm]["cash"] for r in records] for arm in ("v4", "v5")}
    for payouts in cash.values():
        if any(v is not None and (isinstance(v, bool) or not isinstance(v, Integral) or v < 0)
               for v in payouts):
            raise ValueError("invalid portfolio payout")
    if any(v is None for payouts in cash.values() for v in payouts):
        return {"status": "incomplete_payouts", "draws": len(records),
                "authorizes_promotion": False}
    cost = len(records) * ROUND_COST_YEN
    diagnostics = {}
    for arm, payouts in cash.items():
        values = [int(v) for v in payouts]
        diagnostics[arm] = {
            "payout_yen": sum(values), "roi": sum(values) / cost,
            "net_yen": sum(values) - cost, **_cashflow_diagnostics(values),
        }
    differences = [int(a) - int(b) for a, b in zip(cash["v5"], cash["v4"])]
    blocks = []
    for start in range(0, len(records), 120):
        stop = min(start + 120, len(records))
        blocks.append({"first_round": ids[start], "last_round": ids[stop-1],
                       "draws": stop-start, "delta_yen": sum(differences[start:stop])})
    return {
        "status": "exploratory_historical_only", "draws": len(records),
        "reference_cost_yen_per_arm": cost, "arms": diagnostics,
        "v5_minus_v4_roi_percentage_points": 100 * sum(differences) / cost,
        "v5_minus_v4_without_top_four_positive_yen":
            sum(differences) - sum(sorted((d for d in differences if d > 0), reverse=True)[:4]),
        "paired_resampling": _paired_block_resampling(
            [int(v) for v in cash["v5"]], [int(v) for v in cash["v4"]]),
        "nonoverlapping_120_draw_blocks": blocks,
        "positive_complete_blocks": sum(b["draws"] == 120 and b["delta_yen"] > 0 for b in blocks),
        "complete_blocks": sum(b["draws"] == 120 for b in blocks),
        "actual_purchase_verified": False, "authorizes_promotion": False,
        "future_oos_confirmed": False,
    }


def summarize(records):
    if not records:
        return {"rounds":0}
    n=len(records)
    complete=all(r[k]["cash"] is not None for r in records for k in ARMS)
    arms={}
    for k in ARMS:
        cash=sum(r[k]["cash"] for r in records) if complete else None
        arms[k]={"payout_yen":cash,"roi":cash/(1500*n) if complete else None,
                 **{metric:sum(r[k][metric] for r in records)/n for metric in ("three_plus","four_plus","max_hits")}}
    comparisons={}
    for k in ARMS[1:]:
        d=[r["v5"]["cash"]-r[k]["cash"] for r in records] if complete else []
        comparisons[k]={"delta_yen":sum(d) if complete else None,
                        "without_top_four_positive_yen":sum(d)-sum(sorted((x for x in d if x>0),reverse=True)[:4]) if complete else None,
                        "win_rate":sum(x>0 for x in d)/n if complete else None}
    return {"rounds":n,"first_round":records[0]["round"],"last_round":records[-1]["round"],
            "arms":arms,"comparisons":comparisons,"complete_cash":complete,
            "v4_v5_cash_risk":compare_v4_v5_cash_risk(records),
            "changed_rounds":sum(r["steps"]>0 for r in records),
            "cycle_rounds":sum(r["cycles"]>0 for r in records)}


def run(csv_path,source,base_dir):
    canonical,_,digest=checked_source(csv_path,source)
    h,clean=make_history(read_csv_flexible(csv_path))
    b,p=_source_tables(h,clean)
    prior=json.loads((base_dir/"cooccurrence_v4_report.json").read_text())
    if len(h)!=len(canonical) or prior["source_sha256"]!=digest or prior["last_round"]!=len(h):
        raise ValueError("v4 source mismatch")
    previous={r["round"]:r for r in prior["records"]}
    if len(previous)!=len(prior["records"]) or set(previous)!=set(range(105,len(h)+1)):
        raise ValueError("incomplete v4 replay")
    with (base_dir/"cash_v2_three_arm_rounds_2_to_latest.csv").open(encoding="utf-8-sig",newline="") as f:
        ranks=list(csv.DictReader(f))
    if len(ranks)!=len(h)-1:
        raise ValueError("incomplete rank replay")
    records=[]
    for i,row in enumerate(ranks,2):
        t=i-1
        if int(row["round"])!=i or int(row["training_rows"])!=t:
            raise ValueError("nonchronological ranks")
        if t<MIN_HISTORY:
            continue
        rank=[int(x) for x in (row["rank_top35"]+" "+row["excluded_two"]).split()]
        if sorted(rank)!=list(range(1,38)):
            raise ValueError("invalid ranking")
        robust,_=refine(h[:t],b[:t],p[:t],rank)
        start,_=refine_cooccurrence(h[:t],b[:t],p[:t],rank,start=robust)
        candidate,meta=refine_multiscale(h[:t],b[:t],p[:t],rank,start=start)
        actual=tuple(np.flatnonzero(h[t])+1)
        bonus=tuple(np.flatnonzero(b[t])+1)
        old=previous[i]
        if grade(start,actual,bonus,clean.iloc[t])!=old["v4"]:
            raise ValueError("v4 refit mismatch")
        records.append({"round":i,"steps":meta["steps"],
                        "cycles":sum(x["kind"]=="cycle" for x in meta["moves"]),
                        "v5":grade(candidate,actual,bonus,clean.iloc[t]),
                        **{k:old[k] for k in ARMS[1:]}})
    return {"version":VERSION,"source_sha256":digest,"last_round":len(h),
            "periods":{"all_trained":summarize(records),"round451_latest":summarize([r for r in records if r["round"]>=451]),
                       "last120":summarize(records[-120:]),"last60":summarize(records[-60:])},
            "records":records,"prospective_verified_rounds":0,"production_promotion":False,
            "limitations":"Exploratory reused historical outcomes, not independent evidence."}


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--csv",type=Path,default=Path("loto7.csv"))
    ap.add_argument("--source",type=Path,default=Path("loto7_agent_output/source_validation.json"))
    ap.add_argument("--base-dir",type=Path,required=True)
    a=ap.parse_args()
    result=run(a.csv,a.source,a.base_dir)
    (a.base_dir/"multiscale_v5_report.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:v for k,v in result.items() if k!="records"},indent=2,allow_nan=False))


if __name__=="__main__":
    main()
