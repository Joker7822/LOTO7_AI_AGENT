"""Exploratory historical replay only; no issuance or production writes."""
import argparse
import csv
import json
from math import comb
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

TRIPLES = np.asarray(list(combinations(range(37),3)))
TI,TJ,TK = TRIPLES.T
LOCAL = np.asarray(list(combinations(range(7),3)))
LI,LJ,LK = LOCAL.T
NULL_TRIPLE = comb(7,3)/comb(37,3)
NULL_SET = 1/comb(37,7)

def triple_weights(h):
    """Posterior mean inclusion for distinct triples under uniform pseudo-draws."""
    x=np.asarray(h,dtype=float)
    if x.ndim!=2 or x.shape[1]!=37 or not np.isin(x,[0,1]).all() or not np.all(x.sum(axis=1)==7):
        raise ValueError("invalid draw history")
    counts=(x[:,TI]*x[:,TJ]*x[:,TK]).sum(axis=0)
    p=(counts+104*NULL_TRIPLE)/(len(x)+104)
    out=np.zeros((37,37,37))
    for i,j,k in ((TI,TJ,TK),(TI,TK,TJ),(TJ,TI,TK),(TJ,TK,TI),(TK,TI,TJ),(TK,TJ,TI)):
        out[i,j,k]=p
    return out

def set_probability(tickets, triples):
    """Zero-based sets: choose a weighted triple, then four uniform remaining labels.
    Every set receives the sum over its 35 triples; exactly normalized over C(37,7).
    """
    g=np.asarray(tickets,dtype=int)
    return triples[g[...,LI],g[...,LJ],g[...,LK]].sum(axis=-1)/(35*comb(34,4))

def paired_ci(values, seed=186, reps=2000, block=13):
    """Exploratory circular moving-block bootstrap of the mean."""
    x=np.asarray(values,dtype=float)
    if not len(x) or not np.isfinite(x).all():
        return None
    rng=np.random.default_rng(seed)
    starts=rng.integers(0,len(x),size=(reps,(len(x)+block-1)//block))
    idx=(starts[...,None]+np.arange(block))%len(x)
    means=x[idx.reshape(reps,-1)[:,:len(x)]].mean(axis=1)
    return [float(v) for v in np.quantile(means,[.025,.975])]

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
    scores=[]
    for w in WINDOWS:
        scores.append(set_probability(g,triple_weights(h[-w:])).sum(axis=1)/NULL_SET)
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
        cal={}
        for w in WINDOWS:
            prefix=h[t-w:t]
            triple=triple_weights(prefix)
            truth=h[t,TI]*h[t,TJ]*h[t,TK]
            cal[str(w)]={"marginal_brier":float(np.mean((weights(prefix)[0]-h[t])**2)),
                         "triple_brier":float(np.mean((triple[TI,TJ,TK]-truth)**2)),
                         "set_log_loss":float(-np.log(set_probability(np.asarray(actual)-1,triple)))}
        calibration.append(cal)
    arms=("v6","v5","v4","v3","v2","rank","matched32")
    def summary(rows):
        n=len(rows)
        if not n:return {"rounds":0}
        result={}
        for k in arms:
            cash=[r[k]["cash"] for r in rows]
            result[k]={"roi":sum(cash)/(1500*n) if all(x is not None for x in cash) else None,
                       **{m:sum(r[k][m] for r in rows)/n for m in ("three_plus","four_plus","max_hits")}}
        intervals={}
        for k in arms[1:]:
            intervals[k]={m:paired_ci([r["v6"][m]-r[k][m] for r in rows]) for m in ("three_plus","four_plus")}
            intervals[k]["roi"]=paired_ci([(r["v6"]["cash"]-r[k]["cash"])/1500 for r in rows]) if all(r["v6"]["cash"] is not None and r[k]["cash"] is not None for r in rows) else None
        return {"rounds":n,"arms":result,"paired_95_ci":intervals,"changed_rounds":sum(r["v6_changed"] for r in rows),
                "v6_five_plus":sum(r["v6"]["max_hits"]>=5 for r in rows)/n}
    return {"version":VERSION,"source_sha256":digest,"last_round":len(h),
            "periods":{"all":summary(records),"last120":summary(records[-120:]),"last60":summary(records[-60:])},
            "calibration":{str(w):{m:float(np.mean([r[str(w)][m] for r in calibration])) for m in ("marginal_brier","triple_brier","set_log_loss")} for w in WINDOWS},
            "uniform_triple_brier":NULL_TRIPLE*(1-NULL_TRIPLE),"uniform_set_log_loss":float(-np.log(NULL_SET)),
            "uniform_brier":(7/37)*(30/37),"records":records,
            "production_promotion":False,"prospective_verified_rounds":0,
            "limitations":"Normalized triple-mixture model; reused historical outcomes, exploratory pointwise block-bootstrap intervals, not independent evidence."}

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
