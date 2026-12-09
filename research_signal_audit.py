"""Fixed, prior-only marginal signal diagnostics. Never a production selector."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
from first_prize_research import checked_source

P = 7 / 37
WINDOWS = (20, 52, 104, 208)
NAMES = ("uniform", *(f"frequency_{w}" for w in WINDOWS), "lag1")
PRIOR = 100
SELECTION_WINDOW = 52

def forecasts(history):
    """All weights use only the prefix passed in; int64 transition counts."""
    x = np.asarray(history, dtype=np.int64)
    if x.ndim != 2 or x.shape[1] != 37 or len(x) < 1 or not np.isin(x, [0, 1]).all() or not (x.sum(axis=1) == 7).all():
        raise ValueError("invalid history")
    result = [np.full(37, P)]
    for w in WINDOWS:
        tail = x[-w:]
        result.append((tail.sum(axis=0) + PRIOR * P) / (len(tail) + PRIOR))
    # Average conditional next-draw frequency over seven previous labels.
    prior = x[:-1]
    next_draw = x[1:]
    last = x[-1].astype(bool)
    counts = prior[:, last].T @ next_draw
    exposures = prior[:, last].sum(axis=0)
    result.append(((counts + PRIOR * P) / (exposures[:, None] + PRIOR)).mean(axis=0))
    values = np.stack(result)
    if not np.all((values > 0) & (values < 1)) or not np.allclose(values.sum(axis=1), 7):
        raise ValueError("invalid forecast probabilities")
    return values

def replay(history):
    x = np.asarray(history)
    if x.ndim != 2 or len(x) < 2 or x.shape[1] != 37 or not np.isin(x, [0, 1]).all() or not (x.sum(axis=1) == 7).all():
        raise ValueError("invalid draw matrix")
    past = []
    rows = []
    for t in range(1, len(x)):
        p = forecasts(x[:t])
        selected = int(np.argmax(np.mean(past[-SELECTION_WINDOW:], axis=0))) if len(past) >= SELECTION_WINDOW else 0
        y = x[t]
        edges = (y * np.log(p/P) + (1-y)*np.log((1-p)/(1-P))).mean(axis=1)
        brier = ((y-P)**2 - (y-p)**2).mean(axis=1)
        hits = y[np.argsort(-p, axis=1, kind="stable")[:, :7]].sum(axis=1)
        rows.append({"round":t+1,"training_rows":t,"selected":NAMES[selected],
                     "log_edge":dict(zip(NAMES, edges.tolist())),
                     "brier_improvement":dict(zip(NAMES,brier.tolist())),
                     "top7_hits":dict(zip(NAMES,hits.tolist())),
                     "selector_log_edge":float(edges[selected])})
        past.append(edges)
    def summarize(items):
        return {"rounds":len(items),
                "mean_log_edge":{k:float(np.mean([r["log_edge"][k] for r in items])) for k in NAMES},
                "mean_brier_improvement":{k:float(np.mean([r["brier_improvement"][k] for r in items])) for k in NAMES},
                "mean_top7_hits":{k:float(np.mean([r["top7_hits"][k] for r in items])) for k in NAMES},
                "selector_mean_log_edge":float(np.mean([r["selector_log_edge"] for r in items]))}
    return {"version":"fixed-signal-audit-v1","scope":"historical_exploratory_only",
            "independent_prospective_evidence":False,"production_promotion":False,
            "selection_window":SELECTION_WINDOW,"uniform_expected_hits":49/37,
            "first_round":2,"last_round":len(x),
            "overall":summarize(rows),
            "periods":[{"first":b[0]["round"],"last":b[-1]["round"],**summarize(b)}
                       for i in range(0,len(rows),104) if (b:=rows[i:i+104])],
            "rows":rows,
            "limitations":"Fixed candidate definitions; historical reuse prevents confirmatory inference. No future probabilities or tickets published. Selector chooses only on preceding scored draws."}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--repo-root",type=Path,default=Path("."))
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    history, _, sha = checked_source(args.repo_root/"loto7.csv",args.repo_root/"loto7_agent_output/source_validation.json")
    x=np.zeros((len(history),37),dtype=np.int64)
    for i,r in enumerate(history):
        x[i,[int(n)-1 for n in r["本数字"].split()]]=1
    report=replay(x)
    report.update(data_sha256=sha,code_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")

if __name__=="__main__":
    main()
