"""Research only: likelihood evidence, anytime-valid test and stopping policy."""
import argparse,csv,json,ast
from pathlib import Path
from math import log,log1p,exp
import numpy as np
from first_prize_research import checked_source
from loto7_evolving_agent import make_history,read_csv_flexible
from research.roi_cash_agent_v2_replay import _portfolio_from_string
from research.production_combination_round2_replay import exact_disjoint_score_null

P0=exact_disjoint_score_null()["ge4_probability"]
ALTS=(.09,.10,.125,.15)
ALPHA=.05
HORIZON=692

def evidence(outcomes,alts=ALTS):
    """Equal-weight point alternative mixture, fixed before prospective use."""
    a=np.asarray(outcomes)
    if a.ndim!=1 or not np.isin(a,[0,1]).all():raise ValueError("binary sequence")
    s=np.r_[0,np.cumsum(a)]; n=np.arange(len(a)+1)
    logs=np.array([s*log(p/P0)+(n-s)*(log1p(-p)-log1p(-P0)) for p in alts])
    m=logs.max(axis=0)
    mix=m+np.log(np.exp(logs-m).mean(axis=0))
    return mix

def stopping(outcomes):
    a=list(outcomes)
    if len(a)>HORIZON:raise ValueError("fixed horizon exceeded")
    e=evidence(a)
    crossing=np.flatnonzero(e>=log(1/ALPHA))
    # Futility only at fixed horizon; no claim of equivalence.
    first=int(crossing[0]) if len(crossing) else None
    status="evidence_threshold" if first is not None else ("stop_no_superiority" if len(a)==HORIZON else "continue_if_registered")
    return {"n":len(a),"successes":int(sum(a)),"bf10":float(exp(e[-1])),"bf01":float(exp(-e[-1])),
            "max_e":float(exp(e.max())),"first_crossing":first,"anytime_p_bound":float(exp(-e.max())),
            "decision":status}

def complexity(path):
    src=path.read_text(encoding="utf-8"); tree=ast.parse(src)
    funcs=[x for x in ast.walk(tree) if isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef))]
    branches=(ast.If,ast.For,ast.AsyncFor,ast.While,ast.IfExp,ast.ExceptHandler,ast.comprehension,ast.Match)
    return {"file":path.name,"lines":len(src.splitlines()),"functions":len(funcs),
            "branch_nodes":sum(isinstance(x,branches) for x in ast.walk(tree)),
            "ast_nodes":sum(1 for _ in ast.walk(tree)),
            "max_function_branch_nodes":max((sum(isinstance(y,branches) for y in ast.walk(x)) for x in funcs),default=0)}

def run(csv_path,source,base):
    canonical,_,sha=checked_source(csv_path,source)
    h,_=make_history(read_csv_flexible(csv_path))
    summary=json.loads((base/"roi_cash_v2_summary.json").read_text())
    if len(h)!=len(canonical) or summary["source_sha256"]!=sha or summary["last_round"]!=len(h):raise ValueError("source mismatch")
    with (base/"cash_v2_three_arm_rounds_2_to_latest.csv").open(encoding="utf-8-sig") as f:rows=list(csv.DictReader(f))
    if len(rows)!=len(h)-1:raise ValueError("rows")
    a=[]
    for t in range(260,len(h)):
        row=rows[t-1]
        if int(row["round"])!=t+1 or int(row["training_rows"])!=t:raise ValueError("chronology")
        rank=list(map(int,(row["rank_top35"]+" "+row["excluded_two"]).split()))
        portfolio=_portfolio_from_string(row["candidate_tickets"])
        if sorted(rank)!=list(range(1,38)) or len(portfolio)!=5 or any(len(x)!=7 for x in portfolio) or sorted(x for ticket in portfolio for x in ticket)!=sorted(rank[:35]):raise ValueError("portfolio")
        actual=set(np.flatnonzero(h[t])+1)
        a.append(int(max(len(set(x)&actual) for x in portfolio)>=4))
    e=evidence(a)
    historical={"n":len(a),"successes":sum(a),"bf10":float(exp(e[-1])),"bf01":float(exp(-e[-1])),
                "max_e_descriptive":float(exp(e.max())),"sensitivity":{str(p):float(exp(evidence(a,(p,))[-1])) for p in ALTS}}
    root=Path(__file__).resolve().parent
    files=sorted(root.glob("roi_cash*replay.py"))+sorted(root.glob("roi_cash*agent*.py"))
    files=sorted(set(files))
    return {"source_sha256":sha,"last_round":len(h),"historical_exploratory":historical,
            "policy":{"status":"not_activated","null_probability":P0,"alternative_rates":ALTS,"weights":[.25]*4,
                      "alpha":ALPHA,"e_threshold":20,"horizon":HORIZON,"futility":"stop at horizon without crossing; no equivalence claim",
                      "research_recommendation":"pause new model expansion pending independent evidence",
                      "activation":"freeze model, horizon, prior and independent timestamp before first unseen draw; one stream only; no resets"},
            "complexity":[complexity(x) for x in files],"complexity_limitations":"Static source proxies, not fitted parameter counts or causal performance comparisons.",
            "verified_rounds":0,"production_promotion":False,
            "limitations":"Historical reused data: BF and maximum e descriptive only. Prospective error control requires conditional fair-draw null and precommitted disjoint portfolios. No activation."}

def main():
    p=argparse.ArgumentParser();p.add_argument("--base-dir",type=Path,required=True);p.add_argument("--csv",type=Path,default=Path("loto7.csv"));p.add_argument("--source",type=Path,default=Path("loto7_agent_output/source_validation.json"));a=p.parse_args()
    s=json.dumps(run(a.csv,a.source,a.base_dir),indent=2,allow_nan=False)
    (a.base_dir/"evidence_v10_report.json").write_text(s,encoding="utf-8");print(s)
if __name__=="__main__":main()
