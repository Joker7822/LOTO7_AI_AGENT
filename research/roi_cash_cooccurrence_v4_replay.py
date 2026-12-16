"""Historical v4 audit on the same chronological rank and v3 replay snapshots."""
import argparse
import csv
import json
from pathlib import Path
import numpy as np
from first_prize_research import checked_source
from loto7_evolving_agent import make_history,read_csv_flexible
from research.roi_cash_agent_v2_replay import _source_tables,_portfolio_from_string
from research.roi_cash_robust_v3 import refine,MIN_HISTORY
from research.roi_cash_robust_v3_replay import grade
from research.roi_cash_cooccurrence_v4 import refine_cooccurrence,VERSION
from research.rank_cash_factorial import blend_portfolios, factorial_report
from research.adaptive_rank_cash_mix import freeze_mix_arms, choose_mix, mix_report, ARMS as MIX_ARMS
from research.multihorizon_rank_cash import choose_consensus, consensus_report

ARMS=("v4","v3","v2","rank","matched32")


def summarize(records):
    if not records:
        return {"rounds":0}
    n=len(records)
    complete=all(r[k]["cash"] is not None for r in records for k in ARMS)
    arms={}
    for k in ARMS:
        cash=sum(r[k]["cash"] for r in records) if complete else None
        arms[k]={"payout_yen":cash,"roi":cash/(1500*n) if complete else None,
                 "three_plus_rate":sum(r[k]["three_plus"] for r in records)/n,
                 "four_plus_rate":sum(r[k]["four_plus"] for r in records)/n,
                 "max_hits_mean":sum(r[k]["max_hits"] for r in records)/n}
    paired={}
    for k in ARMS[1:]:
        d=[r["v4"]["cash"]-r[k]["cash"] for r in records] if complete else []
        paired[k]={"delta_yen":sum(d) if complete else None,
                   "without_top_four_positive_yen":sum(d)-sum(sorted((x for x in d if x>0),reverse=True)[:4]) if complete else None,
                   "win_rate":sum(x>0 for x in d)/n if complete else None}
    return {"rounds":n,"first_round":records[0]["round"],"last_round":records[-1]["round"],
            "complete_cash":complete,"arms":arms,"paired":paired,
            "modified_rounds":sum(r["v4_swaps"]>0 for r in records)}


def run(csv_path,source,base_dir):
    canonical,_,digest=checked_source(csv_path,source)
    h,clean=make_history(read_csv_flexible(csv_path))
    b,p=_source_tables(h,clean)
    report=json.loads((base_dir/"robust_combination_v3_report.json").read_text())
    if len(h)!=len(canonical) or report["source_sha256"]!=digest or report["last_round"]!=len(h):
        raise ValueError("v3 source mismatch")
    prior=report["records"]
    if len(prior)!=len(h)-MIN_HISTORY:
        raise ValueError("incomplete v3 records")
    with (base_dir/"cash_v2_three_arm_rounds_2_to_latest.csv").open(encoding="utf-8-sig",newline="") as f:
        ranks=list(csv.DictReader(f))
    if len(ranks)!=len(h)-1:
        raise ValueError("incomplete ranked prefix snapshots")
    records=[]
    factorial_records=[]
    mix_records=[]
    consensus_records=[]
    for row,old in zip(ranks[MIN_HISTORY-1:],prior,strict=True):
        i=int(row["round"])
        t=i-1
        if i!=MIN_HISTORY+1+len(records) or i!=old["round"] or t!=int(row["training_rows"]):
            raise ValueError("nonchronological replay")
        rank=[int(x) for x in (row["rank_top35"]+" "+row["excluded_two"]).split()]
        if sorted(rank)!=list(range(1,38)):
            raise ValueError("invalid ranking")
        start,_=refine(h[:t],b[:t],p[:t],rank)
        proposed,meta=refine_cooccurrence(h[:t],b[:t],p[:t],rank,start=start)
        blend, plain, optimized = blend_portfolios(h[:t], b[:t], p[:t], rank)
        champion_plain = [tuple(sorted(rank[j:j+7])) for j in range(0,35,7)]
        mix_rankings, mix_tickets = freeze_mix_arms(h[:t], b[:t], p[:t], rank, proposed, blend, optimized)
        selection = choose_mix(mix_records, i)
        consensus_selection = choose_consensus(mix_records, i)
        actual=tuple(np.flatnonzero(h[t])+1)
        bonus=tuple(np.flatnonzero(b[t])+1)
        if grade(start,actual,bonus,clean.iloc[t])!=old["v3"]:
            raise ValueError("v3 refit disagrees with previous replay")
        result=grade(proposed,actual,bonus,clean.iloc[t])
        plain_result = grade(champion_plain,actual,bonus,clean.iloc[t])
        if plain_result != old["rank"]:
            raise ValueError("rank-order factorial control mismatch")
        factorial_records.append({"round": i, "training_rows": t,
            "champion_ranking": rank, "blend_ranking": blend,
            "tickets": {"champion_rank": champion_plain, "champion_v4": proposed,
                        "blend_rank": plain, "blend_v4": optimized},
            "champion_rank": plain_result, "champion_v4": result,
            "blend_rank": grade(plain,actual,bonus,clean.iloc[t]),
            "blend_v4": grade(optimized,actual,bonus,clean.iloc[t])})
        mix_grades = {arm: grade(mix_tickets[arm],actual,bonus,clean.iloc[t]) for arm in MIX_ARMS}
        if mix_grades["R100"] != result or mix_grades["R50"] != factorial_records[-1]["blend_v4"]:
            raise ValueError("rank mix control grade mismatch")
        mix_records.append({"round": i, "training_rows": t, "selection": selection,
                            "rankings": mix_rankings, "tickets": mix_tickets,
                            **mix_grades, "adaptive": mix_grades[selection["arm"]]})
        consensus_records.append({"round": i, "training_rows": t,
                                  "consensus_selection": consensus_selection,
                                  **mix_grades, "adaptive": mix_grades[selection["arm"]],
                                  "consensus": mix_grades[consensus_selection["arm"]]})
        records.append({"round":i,"v4_swaps":meta["swaps"],"v4":result,
                        **{k:old[k] for k in ARMS[1:]}})
    return {"version":VERSION,"source_sha256":digest,"last_round":len(h),
            "periods":{"all_trained":summarize(records),
                       "round451_latest":summarize([r for r in records if r["round"]>=451]),
                       "last120":summarize(records[-120:]),"last60":summarize(records[-60:])},
            "records":records,"rank_cash_factorial":factorial_report(factorial_records),
            "adaptive_rank_cash_mix":mix_report(mix_records),
            "multihorizon_rank_cash":consensus_report(consensus_records),
            "prospective_verified_rounds":0,"production_promotion":False,
            "limitations":"Exploratory retrospective comparison; no proven predictive edge."}


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--csv",type=Path,default=Path("loto7.csv"))
    ap.add_argument("--source",type=Path,default=Path("loto7_agent_output/source_validation.json"))
    ap.add_argument("--base-dir",type=Path,required=True)
    a=ap.parse_args()
    report=run(a.csv,a.source,a.base_dir)
    consensus = report.pop("multihorizon_rank_cash")
    (a.base_dir/"multihorizon_rank_cash_report.json").write_text(json.dumps(consensus,indent=2,allow_nan=False)+"\n")
    print("MULTIHORIZON_RANK_CASH",json.dumps({k:v for k,v in consensus.items() if k!="records"},allow_nan=False))
    mix = report.pop("adaptive_rank_cash_mix")
    (a.base_dir/"adaptive_rank_cash_mix_report.json").write_text(json.dumps(mix,indent=2,allow_nan=False)+"\n")
    print("ADAPTIVE_RANK_CASH_MIX",json.dumps({k:v for k,v in mix.items() if k!="records"},allow_nan=False))
    factorial = report.pop("rank_cash_factorial")
    (a.base_dir/"rank_cash_factorial_report.json").write_text(json.dumps(factorial,indent=2,allow_nan=False)+"\n")
    print("RANK_CASH_FACTORIAL",json.dumps({k:v for k,v in factorial.items() if k!="records"},allow_nan=False))
    (a.base_dir/"cooccurrence_v4_report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:v for k,v in report.items() if k!="records"},indent=2,allow_nan=False))


if __name__=="__main__":
    main()
