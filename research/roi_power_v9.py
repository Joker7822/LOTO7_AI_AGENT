"""Historical-only power and conditional randomization audit. No issuance."""
import argparse,csv,json,hashlib,hmac
from pathlib import Path
from math import comb
from datetime import datetime
import numpy as np
from first_prize_research import checked_source
from loto7_evolving_agent import make_history,read_csv_flexible
from research.roi_cash_robust_v3_replay import matched
from research.roi_cash_agent_v2_replay import _portfolio_from_string
from research.production_combination_round2_replay import exact_disjoint_score_null

P0=exact_disjoint_score_null()["ge4_probability"]
ALTERNATIVES=(.09,.10,.125,.15)

def distribution(n,p):
    # Stable normalized log PMF, including large sample sizes.
    from math import lgamma,log,log1p
    a=np.array([lgamma(n+1)-lgamma(k+1)-lgamma(n-k+1)+k*log(p)+(n-k)*log1p(-p) for k in range(n+1)])
    a=np.exp(a-a.max()); return a/a.sum()

def critical(n):
    tails=np.r_[np.cumsum(distribution(n,P0)[::-1])[::-1],0.]
    return int(np.flatnonzero(tails<=.05)[0])

def power(n,p,k=None):
    return float(distribution(n,p)[critical(n) if k is None else k:].sum())

def required(p,target,limit=5000):
    # Exact sequential search; discrete test power need not be monotone.
    for n in range(1,limit+1):
        if power(n,p)>=target:return n
    return None

def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()).hexdigest()

def verify_manifest(obj,expected):
    return hmac.compare_digest(digest(obj),expected)

def verify_commitment(record,expected,registered_at,committed_at,draw_at):
    # Times must be supplied by independent trusted evidence, not self-attestation.
    times=[datetime.fromisoformat(x) for x in (registered_at,committed_at,draw_at)]
    if any(x.utcoffset() is None for x in times):return False
    return times[0]<=times[1]<times[2] and verify_manifest(record,expected)

def success(portfolio,actual):
    return int(max(len(set(t)&actual) for t in portfolio)>=4)

def randomization(candidate,controls,reps=10000):
    """Conditional sharp null: candidate exchangeable with random partitions per draw.
    Not a test of independent 445000 observations; historical exploratory only."""
    a=np.asarray(candidate); b=np.asarray(controls)
    if a.ndim!=1 or b.ndim!=2 or len(a)!=len(b) or not len(a):raise ValueError("shape")
    if not np.isin(a,[0,1]).all() or not np.isin(b,[0,1]).all():raise ValueError("binary")
    pool=np.column_stack((a,b)); rng=np.random.default_rng(189)
    obs=int(a.sum()); sims=[]
    for _ in range(reps):
        sims.append(int(pool[np.arange(len(a)),rng.integers(pool.shape[1],size=len(a))].sum()))
    return {"draws":len(a),"candidate_rate":float(a.mean()),"matched_rate":float(b.mean()),
            "difference":float(a.mean()-b.mean()),"one_sided_p":(1+sum(s>=obs for s in sims))/(reps+1),
            "reps":reps,"null":"conditional exchangeability within draw","exploratory":True}

def run(csv_path,source,base):
    canonical,_,sha=checked_source(csv_path,source)
    h,_=make_history(read_csv_flexible(csv_path))
    summary=json.loads((base/"roi_cash_v2_summary.json").read_text())
    if len(h)!=len(canonical) or summary["source_sha256"]!=sha or summary["last_round"]!=len(h):raise ValueError("source mismatch")
    with (base/"cash_v2_three_arm_rounds_2_to_latest.csv").open(encoding="utf-8-sig") as f:rows=list(csv.DictReader(f))
    if len(rows)!=len(h)-1:raise ValueError("rows")
    a=[];b=[]
    for t in range(260,len(h)):
        row=rows[t-1]
        if int(row["round"])!=t+1 or int(row["training_rows"])!=t:raise ValueError("chronology")
        rank=list(map(int,(row["rank_top35"]+" "+row["excluded_two"]).split()))
        if sorted(rank)!=list(range(1,38)):raise ValueError("rank")
        portfolio=_portfolio_from_string(row["candidate_tickets"])
        if len(portfolio)!=5 or any(len(x)!=7 for x in portfolio) or sorted(x for ticket in portfolio for x in ticket)!=sorted(rank[:35]):raise ValueError("portfolio")
        actual=set(np.flatnonzero(h[t])+1)
        a.append(success(portfolio,actual));b.append([success(x,actual) for x in matched(rank,t+1,1000)])
    manifest={"version":"v9-design","status":"not_activated","historical_cutoff":len(h),"alpha":.05,"primary":"4+ main hits per five disjoint tickets","horizons":[52,104,208,520],"alternatives":ALTERNATIVES,"targets":[.8,.9],"no_interim":True,"model_hash":None,"independent_timestamp":None}
    return {"source_sha256":sha,"power":[{"n":n,"critical":critical(n),"actual_alpha":power(n,P0),"power":{str(p):power(n,p) for p in ALTERNATIVES}} for n in manifest["horizons"]],
            "null_probability":P0,"required_n":{str(p):{str(q):required(p,q) for q in (.8,.9)} for p in ALTERNATIVES},
            "randomization_v2":randomization(a,b),"manifest":manifest,"manifest_sha256":digest(manifest),
            "verified_rounds":0,"production_promotion":False,"limitations":"Hypothetical alternatives; conditional exchangeability is an assumption, historical test exploratory. Hash alone does not prove timestamp or independence. No registration activated."}

def main():
    p=argparse.ArgumentParser();p.add_argument("--base-dir",type=Path,required=True);p.add_argument("--csv",type=Path,default=Path("loto7.csv"));p.add_argument("--source",type=Path,default=Path("loto7_agent_output/source_validation.json"));a=p.parse_args()
    s=json.dumps(run(a.csv,a.source,a.base_dir),indent=2,allow_nan=False)
    (a.base_dir/"power_v9_report.json").write_text(s,encoding="utf-8");print(s)
if __name__=="__main__":main()
