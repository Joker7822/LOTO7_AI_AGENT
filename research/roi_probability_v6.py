"""Exploratory historical replay only; no issuance or production writes."""
import argparse
import csv
import json
from itertools import combinations
from pathlib import Path
import numpy as np
from first_prize_research import checked_source
from loto7_evolving_agent import make_history, read_csv_flexible
from research.roi_cash_agent_v2_replay import _source_tables
from research.roi_cash_robust_v3_replay import grade
from research.roi_cash_robust_v3 import refine
from research.roi_cash_cooccurrence_v4 import refine_cooccurrence
from research.roi_cash_multiscale_v5 import PAIRS

WINDOWS = (52, 104, 208)
VERSION = "research-probability-v6"

def weights(h):
    # Shrink empirical joint inclusion toward exact uniform without-replacement null.
    n = len(h)
    x = np.asarray(h, dtype=float)
    p = 7/37
    q = p*6/36
    single = (x.sum(axis=0)+104*p)/(n+104)
    pair = (x.T@x+104*q)/(n+104)
    return single, pair

def select(history, start):
    h = np.asarray(history)
    if h.ndim != 2 or h.shape[1] != 37 or len(h)<208:
        raise ValueError("requires 208 preceding draws")
    a = np.asarray(start, dtype=int).reshape(35)-1
    if len(set(a)) != 35 or min(a)<0 or max(a)>=37:
        raise ValueError("invalid portfolio")
    layouts = np.broadcast_to(a, (len(PAIRS)+1,35)).copy()
    rows = np.arange(1,len(layouts))[:,None]
    layouts[rows,PAIRS] = a[PAIRS[:,::-1]]
    g = layouts.reshape(-1,5,7)
    i,j = np.asarray(list(combinations(range(7),2))).T
    scores=[]
    for w in WINDOWS:
        s,p = weights(h[-w:])
        # Pair association beyond marginal inclusion, corrected for finite population.
        lift = np.log(p/(s[:,None]*s[None,:])/( (7/37*6/36)/(7/37)**2 ))
        scores.append(lift[g[:,:,i],g[:,:,j]].sum(axis=(1,2)))
    gains=np.stack(scores)-np.asarray(scores)[:,0,None]
    merit=gains.min(axis=0)
    idx=int(np.argmax(merit))
    if merit[idx]<=1e-9:
        idx=0
    return [tuple(sorted(t+1)) for t in g[idx]], idx!=0

def run(csv_path, source, base_dir):
    canonical,_,digest=checked_source(csv_path,source)
    h,clean=make_history(read_csv_flexible(csv_path))
    b,p=_source_tables(h,clean)
    old=json.loads((base_dir/"multiscale_v5_report.json").read_text())
    if len(h)!=len(canonical) or old["source_sha256"]!=digest or old["last_round"]!=len(h):
        raise ValueError("source mismatch")
    previous={r["round"]:r for r in old["records"]}
    if len(previous)!=len(old["records"]) or set(previous)!=set(range(209,len(h)+1)):
        raise ValueError("incomplete v5 records")
    with (base_dir/"cash_v2_three_arm_rounds_2_to_latest.csv").open(encoding="utf-8-sig") as f:
        ranks=list(csv.DictReader(f))
    if len(ranks)!=len(h)-1:
        raise ValueError("incomplete ranks")
    records=[]
    calibration=[]
    for i,row in enumerate(ranks,2):
        t=i-1
        if int(row["round"])!=i or int(row["training_rows"])!=t:
            raise ValueError("nonchronological rank")
        if t<208:
            continue
        rank=list(map(int,(row["rank_top35"]+" "+row["excluded_two"]).split()))
        if sorted(rank)!=list(range(1,38)):
            raise ValueError("invalid rank")
        robust,_=refine(h[:t],b[:t],p[:t],rank)
        start,_=refine_cooccurrence(h[:t],b[:t],p[:t],rank,start=robust)
        candidate,changed=select(h[:t],start)
        actual=tuple(np.flatnonzero(h[t])+1)
        bonus=tuple(np.flatnonzero(b[t])+1)
        if grade(start,actual,bonus,clean.iloc[t])!=previous[i]["v4"]:
            raise ValueError("v4 mismatch")
        records.append({**previous[i],"v6":grade(candidate,actual,bonus,clean.iloc[t]),"v6_changed":bool(changed)})
        calibration.append({str(w):float(np.mean((weights(h[t-w:t])[0]-h[t])**2)) for w in WINDOWS})
    arms=("v6","v5","v4","v3","v2","rank","matched32")
    def summary(rows):
        n=len(rows)
        if not n:return {"rounds":0}
        result={}
        for k in arms:
            cash=[r[k]["cash"] for r in rows]
            result[k]={"roi":sum(cash)/(1500*n) if all(x is not None for x in cash) else None,
                       **{m:sum(r[k][m] for r in rows)/n for m in ("three_plus","four_plus","max_hits")}}
        return {"rounds":n,"arms":result,"changed_rounds":sum(r["v6_changed"] for r in rows),
                "v6_five_plus":sum(r["v6"]["max_hits"]>=5 for r in rows)/n}
    return {"version":VERSION,"source_sha256":digest,"last_round":len(h),
            "periods":{"all":summary(records),"last120":summary(records[-120:]),"last60":summary(records[-60:])},
            "marginal_brier":{str(w):float(np.mean([r[str(w)] for r in calibration])) for w in WINDOWS},
            "uniform_brier":(7/37)*(30/37),"records":records,
            "production_promotion":False,"prospective_verified_rounds":0,
            "limitations":"Exploratory pair-score proxy, not normalized seven-number probability or independent evidence."}

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--csv",type=Path,default=Path("loto7.csv"))
    ap.add_argument("--source",type=Path,default=Path("loto7_agent_output/source_validation.json"))
    ap.add_argument("--base-dir",type=Path,required=True)
    a=ap.parse_args()
    report=run(a.csv,a.source,a.base_dir)
    (a.base_dir/"probability_v6_report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:v for k,v in report.items() if k!="records"},indent=2,allow_nan=False))

if __name__=="__main__":
    main()
