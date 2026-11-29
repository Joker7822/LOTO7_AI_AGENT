"""Read-only integrity audit and fixed-horizon research protocol; no issuance."""
import argparse,csv,json,hashlib
from pathlib import Path
from itertools import product
from math import comb
import numpy as np
from first_prize_research import checked_source
from research.roi_cash_robust_v3_replay import matched,grade
from loto7_evolving_agent import make_history,read_csv_flexible
from research.roi_cash_agent_v2_replay import _source_tables
from research.production_combination_round2_replay import _prize_payout
from audit_ledger import grade_ticket

def theory():
    n=comb(37,7); mass=[0]*8
    for h in product(range(8),repeat=5):
        o=7-sum(h)
        if 0<=o<=2:
            w=comb(2,o)
            for k in h: w*=comb(7,k)
            mass[max(h)]+=w
    assert sum(mass)==n
    return {str(k):sum(mass[k:])/n for k in (3,4,5,6,7)}

def classify(row,g):
    p=_prize_payout(row,g)
    if p is not None: return "known"
    if row.get(g+"口数")=="該当なし" and row.get(g+"当選金額")=="該当なし":
        return "counterfactual_no_public_winner"
    return "unknown_public_amount"

def protocol():
    return {"status":"design_only_not_activated","historical_cutoff":705,
            "proposed_first":706,"proposed_last":809,"fixed_n":104,
            "primary":"count of draws with maximum main hits >=4 across five disjoint tickets",
            "null_probability":theory()["4"],"alternative":"greater","alpha":0.05,
            "test":"exact one-sided binomial tail at fixed horizon",
            "secondary":"3+ and 5+ descriptive; cash descriptive only if complete",
            "activation":"Independent reviewer must timestamp immutable model/code hash and protocol before first eligible draw; if already drawn, register a new untouched 104-draw horizon before any evaluation.",
            "evidence":"Each draw requires independently timestamped pre-draw portfolio commitment, later reveal and verified results; missing or late evidence invalidates confirmatory analysis.",
            "no_interim_testing":True,"verified_rounds":0,"production_promotion":False}

def tail(k,n,p):
    return sum(comb(n,i)*p**i*(1-p)**(n-i) for i in range(k,n+1))

def run(csv_path,source,base):
    canonical,_,digest=checked_source(csv_path,source)
    h,clean=make_history(read_csv_flexible(csv_path))
    if len(h)!=len(canonical): raise ValueError("source mismatch")
    b,_=_source_tables(h,clean)
    with (base/"cash_v2_three_arm_rounds_2_to_latest.csv").open(encoding="utf-8-sig") as f:
        rows=list(csv.DictReader(f))
    old=json.loads((base/"multiscale_v5_report.json").read_text())
    if old["source_sha256"]!=digest or old["last_round"]!=len(h) or len(rows)!=len(h)-1: raise ValueError("replay mismatch")
    counts=np.zeros(3); missing={}; detail=[]; n=0
    for t in range(260,len(h)):
        row=rows[t-1]
        if int(row["round"])!=t+1 or int(row["training_rows"])!=t: raise ValueError("chronology")
        rank=list(map(int,(row["rank_top35"]+" "+row["excluded_two"]).split()))
        if sorted(rank)!=list(range(1,38)): raise ValueError("rank")
        actual=tuple(np.flatnonzero(h[t])+1); bonus=tuple(np.flatnonzero(b[t])+1)
        for i,portfolio in enumerate(matched(rank,t+1,1000)):
            hits=[]
            for ticket in portfolio:
                hit,_,g=grade_ticket(ticket,actual,bonus); hits.append(hit)
                kind=classify(clean.iloc[t],g)
                if kind!="known":
                    key=(t+1,g,kind); missing[key]=missing.get(key,0)+1
            counts+=np.array([max(hits)>=k for k in (3,4,5)])
        n+=1
    for (r,g,kind),count in sorted(missing.items()):
        detail.append({"round":r,"grade":g,"reason":kind,"ticket_count":count})
    p=protocol(); p["critical_count"]=next(k for k in range(105) if tail(k,104,p["null_probability"])<=.05)
    return {"source_sha256":digest,"last_round":len(h),"rounds":n,"random_series":1000,
            "theory":theory(),"observed_random":dict(zip(("3","4","5"),(counts/(1000*n)).tolist())),
            "missing_details":detail,"missing_rounds":sorted({x["round"] for x in detail}),
            "protocol":p,"production_promotion":False}

def main():
    a=argparse.ArgumentParser()
    a.add_argument("--base-dir",type=Path,required=True)
    a.add_argument("--csv",type=Path,default=Path("loto7.csv"))
    a.add_argument("--source",type=Path,default=Path("loto7_agent_output/source_validation.json"))
    x=a.parse_args(); r=run(x.csv,x.source,x.base_dir)
    s=json.dumps(r,indent=2,ensure_ascii=False,allow_nan=False)
    (x.base_dir/"integrity_v8_report.json").write_text(s,encoding="utf-8"); print(s)
if __name__=="__main__": main()
