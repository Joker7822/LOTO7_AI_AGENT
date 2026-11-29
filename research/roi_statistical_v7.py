"""Historical research only. Never emits future tickets."""
import argparse, csv, json
from pathlib import Path
from itertools import combinations
from math import comb, lgamma, log, log1p
import numpy as np
from first_prize_research import checked_source
from loto7_evolving_agent import make_history, read_csv_flexible
from research.roi_cash_agent_v2_replay import _source_tables
from research.roi_cash_robust_v3_replay import grade, matched

def adjust(p):
    p=np.asarray(p); n=len(p); order=np.argsort(p); s=p[order]
    h=np.empty(n); b=np.empty(n)
    h[order]=np.minimum(1,np.maximum.accumulate(s*(n-np.arange(n))))
    b[order]=np.minimum(1,np.minimum.accumulate((s*n/np.arange(1,n+1))[::-1])[::-1])
    return h,b

def binomial_pvalues(n, q):
    """Two-sided probability-ordered exact binomial tests, in log space."""
    x=np.arange(n+1)
    lp=np.array([lgamma(n+1)-lgamma(int(k)+1)-lgamma(n-int(k)+1) for k in x])
    lp+=x*log(q)+(n-x)*log1p(-q)
    pmf=np.exp(lp-np.max(lp)); pmf/=pmf.sum()
    return np.array([min(1.,float(pmf[lp<=v+1e-7].sum())) for v in lp])

def null_tests(h, reps=10000):
    rng=np.random.default_rng(187)
    ps=[]; stats=[]
    for k in (1,2,3):
        ix=np.asarray(list(combinations(range(37),k)))
        counts=np.prod(h[:,ix],axis=-1).sum(axis=0)
        q=comb(7,k)/comb(37,k)
        p=binomial_pvalues(len(h),q)[counts.astype(int)].tolist()
        ps.extend(p)
        stats.append({"order":k,"tests":len(p),"min_raw_p":min(p)})
    holm,bh=adjust(ps)
    # Global marginal dispersion, simulated under exact seven-of-37 draws.
    expected=len(h)*7/37
    observed=float(((h.sum(axis=0)-expected)**2).sum())
    exceed=0
    for _ in range(reps):
        a=np.argpartition(rng.random((len(h),37)),6,axis=1)[:,:7]
        c=np.bincount(a.ravel(),minlength=37)
        exceed+=int(((c-expected)**2).sum()>=observed)
    return {"families":stats,"holm_rejections":int((holm<=.05).sum()),
            "bh_rejections":int((bh<=.05).sum()),"global_mc_p":(exceed+1)/(reps+1),"mc_reps":reps}

def losses(h):
    # Uniform plus empirical triple-mixture; tune only on preceding inner outcomes.
    ix=np.asarray(list(combinations(range(37),3)))
    x=np.prod(h[:,ix],axis=-1).astype(float)
    cs=np.vstack([np.zeros(len(ix)),np.cumsum(x,axis=0)])
    configs=[(0,0)]+[(w,a) for w in (52,104,208) for a in (104,416,1664)]
    out=np.full((len(h),len(configs)),np.nan)
    q=35/comb(37,3); null=1/comb(37,7)
    for t in range(208,len(h)):
        out[t,0]=-np.log(null)
        mask=x[t].astype(bool)
        for j,(w,a) in enumerate(configs[1:],1):
            p=(cs[t,mask]-cs[t-w,mask]+a*q)/(w+a)
            out[t,j]=-np.log(p.sum()/(35*comb(34,4)))
    return out,configs

def nested(h):
    l,c=losses(h); rows=[]
    for t in range(260,len(h)):
        j=int(np.argmin(l[t-52:t].mean(axis=0)))
        rows.append((t,j,float(l[t,j]),float(l[t,0])))
    return rows,c

def ci(x):
    x=np.asarray(x); rng=np.random.default_rng(187)
    starts=rng.integers(0,len(x),(2000,(len(x)+12)//13))
    idx=((starts[...,None]+np.arange(13))%len(x)).reshape(2000,-1)[:,:len(x)]
    return np.quantile(x[idx].mean(axis=1),[.025,.975]).tolist()

def run(csv_path,source,base):
    canonical,_,digest=checked_source(csv_path,source)
    h,clean=make_history(read_csv_flexible(csv_path))
    h=np.asarray(h,dtype=np.int8)
    if len(h)!=len(canonical) or not np.all(h.sum(axis=1)==7): raise ValueError("source mismatch")
    b,_=_source_tables(h,clean)
    old=json.loads((base/"multiscale_v5_report.json").read_text())
    if old["source_sha256"]!=digest or old["last_round"]!=len(h): raise ValueError("replay mismatch")
    prev={r["round"]:r for r in old["records"]}
    with (base/"cash_v2_three_arm_rounds_2_to_latest.csv").open(encoding="utf-8-sig") as f:
        ranks=list(csv.DictReader(f))
    rows,configs=nested(h)
    cash=np.zeros(1000); hits=np.zeros((1000,3)); diffs=[]; missing=[]
    for t,j,loss,null in rows:
        row=ranks[t-1]
        if int(row["round"])!=t+1 or int(row["training_rows"])!=t: raise ValueError("chronology")
        rank=list(map(int,(row["rank_top35"]+" "+row["excluded_two"]).split()))
        if sorted(rank)!=list(range(1,38)): raise ValueError("rank")
        actual=tuple(np.flatnonzero(h[t])+1); bonus=tuple(np.flatnonzero(b[t])+1)
        grades=[grade(p,actual,bonus,clean.iloc[t]) for p in matched(rank,t+1,1000)]
        v=np.asarray([[g["cash"],g["three_plus"],g["four_plus"],int(g["max_hits"]>=5)] for g in grades],dtype=float)
        if not np.isfinite(v[:,1:]).all(): raise ValueError("invalid hit metrics")
        hits+=v[:,1:]
        baseline=prev[t+1]["v4"]["cash"]
        if not np.isfinite(v[:,0]).all() or baseline is None:
            missing.append(t+1)
        else:
            cash+=v[:,0]
            diffs.append((baseline-v[:,0].mean())/1500)
    n=len(rows); cash_n=len(diffs); delta=[r[2]-r[3] for r in rows]
    return {"version":"v7-statistical-validity","source_sha256":digest,"last_round":len(h),
            "null_tests":null_tests(h),"outer_rounds":n,"first_outer_round":rows[0][0]+1,
            "nested_log_loss":float(np.mean([r[2] for r in rows])),"uniform_log_loss":rows[0][3],
            "loss_delta_ci":ci(delta),"config_counts":{str(c):sum(r[1]==j for r in rows) for j,c in enumerate(configs)},
            "random_series":1000,"cash_complete_rounds":cash_n,"cash_excluded_rounds":missing,
            "random_roi_mean":float(cash.mean()/(1500*cash_n)) if cash_n else None,
            "random_roi_quantiles":np.quantile(cash/(1500*cash_n),[.025,.5,.975]).tolist() if cash_n else None,
            "random_hit_rates":(hits.mean(axis=0)/n).tolist(),"v4_minus_random_roi":float(np.mean(diffs)) if cash_n else None,
            "v4_minus_random_ci":ci(diffs) if cash_n and not missing else None,"prospective_verified_rounds":0,"production_promotion":False,
            "limitations":"Cash comparison uses only rounds with known payouts for every arm; selection bias possible; full-period cash CI withheld if any missing. Historical exploratory tests; global Monte Carlo marginal statistic only; BH exploratory under dependence; nested probability model not a ticket selector; no prospective evidence."}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--csv",type=Path,default=Path("loto7.csv"))
    p.add_argument("--source",type=Path,default=Path("loto7_agent_output/source_validation.json"))
    p.add_argument("--base-dir",type=Path,required=True)
    a=p.parse_args(); r=run(a.csv,a.source,a.base_dir)
    (a.base_dir/"statistical_v7_report.json").write_text(json.dumps(r,indent=2,allow_nan=False))
    print(json.dumps(r,indent=2,allow_nan=False))

if __name__=="__main__": main()
