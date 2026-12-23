"""Research only. Compare tied ranks, model selection, and the downstream five tickets."""
import argparse
from collections import Counter
import csv
import json
from math import comb
from pathlib import Path

import numpy as np

import production_subset32 as subset
from production_pair_ridge import WARMUP, fixed_tickets, pair_plans, next_pair
from production_roi_cash35_v2 import training_arrays_from_canonical_rows
from production_roi_cooccurrence35_v4 import candidate_from_canonical_rows
from research import seat_swap_replay as source_study
from research.subset32_draw_replay import evaluate

VERSION = "causal-rank-audit-v1"
PRIMARY = "ridge_ties"
FIRST,LAST = 709,734
N,K = 37,7
MU = K/N
WINDOW,HALF = 104,52
PENALTY = 10.0
MASKS = tuple(f"m{j:02d}" for j in range(32))
ARMS = (*MASKS,"current","allow20","two_blocks","ridge_only",PRIMARY,"guarded")
TICKET_ARMS = ("current","m00","allow20","two_blocks",PRIMARY,"guarded")
CUTOFFS = (1,5,7,10,20,35)
ALLOWED = tuple(range(2,32,2))


def information(p,y):
    return (y*np.log(p/MU)+(1.-y)*np.log((1.-p)/(1.-MU))).mean(axis=1)


def design(prefix):
    """Each row is a number. Use only the four signals allowed by the production selector."""
    signals = subset.feature_vectors(prefix)
    values = np.stack([signals[s] for s in subset.SIGNALS[1:]],axis=1)
    values -= values.mean(axis=0)
    scales = values.std(axis=0)
    return values/np.where(scales>1.e-12,scales,1.0)


def confirmed(differences):
    if len(differences)<WINDOW:
        return False
    recent = np.asarray(differences[-WINDOW:],dtype=int).reshape(2,HALF,2).sum(axis=1)
    return bool((recent[:,0]>0).all() and (recent[:,1]>=0).all())


def relaxed(blocks,end):
    valid = [j for j in ALLOWED if (blocks[j]>1.e-12).sum()>=2 and blocks[j].mean()>1.e-12]
    return max(valid,default=0,key=lambda j:(blocks[j].mean()/subset.subset_work(j,end),-j))


def rerank(scores,learned,neutral):
    positions = {n:k for k,n in enumerate(neutral)}
    return sorted(neutral,key=lambda n:(-scores[n-1],-learned[n-1],positions[n]))


def plan(prefix,probs,blocks,learned,active):
    target = len(prefix)+1
    mask = subset.choose_subset(blocks,len(prefix),no20=True)
    unrestricted = subset.choose_subset(blocks,len(prefix))
    two = relaxed(blocks,len(prefix))
    orders = {name:subset.rank_order(probs[j]/K,target) for j,name in enumerate(MASKS)}
    before = (probs[mask]/K,orders[MASKS[mask]],"initial",dict(target=target,mask=mask,
              signals=subset.subset_name(mask),selected_edges=blocks[mask].tolist()))
    q,order,_,meta = subset.resolve_layout_rank(prefix,before)
    used = meta["mask"]
    if used!=mask:
        reason = "unawarded_first"
    elif used:
        reason = "selected"
    elif unrestricted:
        reason = "hot20_only"
    else:
        reason = "no_eligible"
    neutral = orders["m00"]
    orders.update(current=order,allow20=orders[MASKS[unrestricted]],two_blocks=orders[MASKS[two]],
                  ridge_only=rerank(np.zeros(N),learned,neutral))
    orders[PRIMARY] = rerank(q,learned,neutral)
    orders["guarded"] = orders[PRIMARY] if active else order
    unique,freq = np.unique(q,return_counts=True)
    positive = (blocks>1.e-12).sum(axis=1)
    trace = dict(draw=target,initial_mask=mask,final_mask=used,reason=reason,unrestricted=unrestricted,
                 relaxed=two,best_positive_blocks=int(positive[list(ALLOWED)].max()),
                 eligible=int((positive[list(ALLOWED)]==3).sum()),
                 distinct=int(len(unique)),largest_tie=int(freq.max()),
                 tied_numbers=int(freq[freq>1].sum()),all_equal=int(len(unique)==1),
                 gate=int(active),rank_changes=sum(a!=b for a,b in zip(order,orders[PRIMARY])),
                 score_min=float(q.min()),score_max=float(q.max()))
    return orders,trace,q


def rank_stats(order,y):
    if sorted(order)!=list(range(1,N+1)):
        raise ValueError("invalid permutation")
    matches = y[np.asarray(order)-1]
    return dict(rank_sum=int(np.dot(matches,np.arange(1,N+1))),
                **{f"top{k}":int(matches[:k].sum()) for k in CUTOFFS})


def score_only(scores,y):
    """Give every member of a tied score group its mean rank and split the top-7 slots."""
    a = np.asarray(scores)
    higher = (a[None,:]>a[:,None]).sum(axis=1)
    ties = (a[None,:]==a[:,None]).sum(axis=1)
    return dict(midrank_sum=float(y@(higher+(ties+1)/2)),
                fractional_top7=float(y@np.clip((7-higher)/ties,0,1)))


def iterations(rows,main,*,next_only=False,check=False):
    """Update regression and all assessment histories only after issuing the current orders."""
    if len(rows)!=len(main) or len(rows)<WARMUP:
        raise ValueError("incomplete input history")
    gram,rhs = np.eye(4)*PENALTY,np.zeros(4)
    log_history,differences = [],[]
    for i in range(subset.MIN_TRAIN,len(rows)+int(next_only)):
        probs = subset.probabilities(main[:i])
        x = design(main[:i])
        if i>=WARMUP:
            blocks = np.asarray(log_history[-24:]).T.reshape(32,3,8).mean(axis=2)
            blocks[0]=0.0
            weights = np.linalg.solve(gram,rhs)
            learned = np.round(x@weights,12)
            orders,trace,q = plan(rows[:i],probs,blocks,learned,confirmed(differences))
            if check:
                ref = subset.resolve_layout_rank(rows[:i],subset.rank_prefix(main[:i]))
                if (ref[1]!=orders["current"] or trace["final_mask"]!=ref[3]["mask"]
                        or not np.array_equal(ref[0],q)):
                    raise ValueError(f"initial production scores differ at {i+1}")
            if not next_only or i==len(rows):
                yield i,orders,trace,q,probs,blocks,learned,weights
            if i==len(rows):
                return
            a,b = (rank_stats(orders[k],main[i]) for k in ("current",PRIMARY))
            differences.append((a["rank_sum"]-b["rank_sum"],b["top7"]-a["top7"]))
        y = main[i].astype(float)
        log_history.append(information(probs,y))
        gram += (x.T@x)/N
        rhs += (x.T@(y-MU))/N


def layouts(prefix,orders,pair):
    cached,result = {},{}
    for name in TICKET_ARMS:
        order = orders[name]
        retry = int(order!=orders["current"] and bool(subset.unawarded_matches(prefix,order)))
        if retry:
            order = orders["current"]
        key = tuple(order)
        if key not in cached:
            before = candidate_from_canonical_rows(prefix,order)[0]
            cached[key] = fixed_tickets(order,pair,before)[0]
        result[name] = cached[key],retry
    return result


def forecast(rows):
    main,bonus,_ = training_arrays_from_canonical_rows(rows)
    _,orders,trace,*_ = next(iterations(rows,main,next_only=True))
    return orders,trace,layouts(rows,orders,next_pair(main,bonus)[2])


def replay(rows,*,check=False,with_tickets=True):
    if len(rows)<=WARMUP:
        raise ValueError("no target after warm-up")
    main,bonus,_ = training_arrays_from_canonical_rows(rows)
    pairs = {i:pair for i,_,pair,_ in pair_plans(main,bonus)}
    records = dict(trace=[],orders=[],numbers=[],tickets=[],blocks=[])
    for i,orders,trace,q,probs,blocks,learned,weights in iterations(rows,main,check=check):
        candidates = layouts(rows[:i],orders,pairs[i]) if with_tickets else {}
        y = main[i]
        common = dict(draw=i+1,date=rows[i]["抽せん日"])
        trace.update(date=common["date"],**{f"weight_{k}":float(v) for k,v in zip(subset.SIGNALS[1:],weights)})
        records["trace"].append(trace)
        for j,name in enumerate(MASKS):
            records["blocks"].append(dict(**common,arm=name,allowed=int(j in ALLOWED),
                                         early=float(blocks[j,0]),middle=float(blocks[j,1]),
                                         recent=float(blocks[j,2]),positive=int((blocks[j]>1.e-12).sum())))
        lookup = {**{k:j for j,k in enumerate(MASKS)},"current":trace["final_mask"],
                  "allow20":trace["unrestricted"],"two_blocks":trace["relaxed"]}
        gain = information(probs,y.astype(float))
        controls = [score_only(s/K,y) for s in probs]
        gain[0] = 0.0
        for name in ARMS:
            order = orders[name]
            mask = lookup.get(name)
            r = dict(**common,arm=name,order=" ".join(map(str,order)),**rank_stats(order,y))
            r["brier"] = float(((probs[mask]-y)**2).mean()) if mask is not None else None
            r["log_gain"] = float(gain[mask]) if mask is not None else None
            if mask is not None:
                r.update(controls[mask])
            else:
                score = learned
                if name!="ridge_only":
                    score = q if name=="guarded" and not trace["gate"] else np.unique(
                        np.stack((q,learned),axis=1),axis=0,return_inverse=True)[1].reshape(-1)
                r.update(score_only(score,y))
            records["orders"].append(r)
        for j,score in enumerate(q):
            count = int(np.count_nonzero(q==score))
            higher = int(np.count_nonzero(q>score))
            records["numbers"].append(dict(**common,number=j+1,score=float(score),equal=count,
                midrank=higher+(count+1)/2,learned=float(learned[j]),main=int(y[j]),bonus=int(bonus[i,j]),
                excluded=int(j+1 in pairs[i]),**{name:orders[name].index(j+1)+1
                for name in ("current","m00","ridge_only",PRIMARY,"guarded")}))
        for name,(tickets,retry) in candidates.items():
            result = evaluate(tickets,rows[i])
            records["tickets"].append(dict(**common,arm=name,retry=retry,
                   tickets=source_study.pack(tickets),**result))
    return records


def rank_null(n):
    """CDF of the rank sum under n independent uniform samples of seven distinct ranks."""
    if n<1:
        raise ValueError("empty comparison")
    lo = K*(K+1)//2
    hi = K*(2*N-K+1)//2
    dp = np.zeros((K+1,hi+1),dtype=np.int64)
    dp[0,0] = 1
    for j in range(1,N+1):
        for k in range(min(j,K),0,-1):
            dp[k,j:] += dp[k-1,:-j]
    pmf = dp[K,lo:]/comb(N,K)
    size = n*(hi-lo)+1
    fft = 1<<(size-1).bit_length()
    dist = np.fft.irfft(np.fft.rfft(pmf,n=fft)**n,n=fft)[:size]
    dist = np.maximum(dist,0)
    return n*lo,np.minimum(1.0,dist.cumsum()/dist.sum())


def rank_totals(rows,base,null=None):
    n = len(rows)
    total = sum(r["rank_sum"] for r in rows)
    gain = [b["rank_sum"]-a["rank_sum"] for a,b in zip(rows,base,strict=True)]
    out = dict(mean_rank=total/(K*n),midrank=sum(r["midrank_sum"] for r in rows)/(K*n),
               fractional_top7=sum(r["fractional_top7"] for r in rows),
               rank_gain=sum(gain)/(K*n),better=sum(v>0 for v in gain),worse=sum(v<0 for v in gain))
    for k in CUTOFFS:
        out[f"top{k}"] = sum(r[f"top{k}"] for r in rows)
        out[f"any_top{k}"] = sum(r[f"top{k}"]>0 for r in rows)
    for k in ("brier","log_gain"):
        out[k] = None if rows[0][k] is None else sum(r[k] for r in rows)/n
    if null is not None:
        lo,cdf = null
        out["p_uniform_lower"] = float(cdf[total-lo])
        if rows[0]["arm"] in MASKS[1:]:
            out["p_adjusted_31"] = min(1.0,31*out["p_uniform_lower"])
    return out


def ticket_totals(rows,base):
    if any(a["excluded_pair"]!=b["excluded_pair"] for a,b in zip(rows,base,strict=True)):
        raise ValueError("final number pool changed")
    results = {k:sum(r[k] for r in rows) for k in
               ("any_prize","main_ge3","main_ge4","main_ge5","winning_tickets","retry")}
    amounts = [r["reference_yen"] for r in rows]
    diffs = [a["any_prize"]-b["any_prize"] for a,b in zip(rows,base)]
    results.update(rate=results["any_prize"]/len(rows),gained=diffs.count(1),lost=diffs.count(-1),
                   reference_yen=None if None in amounts else sum(amounts),
                   changed=sum(set(a["tickets"].split("|"))!=set(b["tickets"].split("|"))
                               for a,b in zip(rows,base)),
                   grades=dict(Counter(s for r in rows for s in r["ticket_grades"].split("|"))))
    return results


def reference_check(records,path):
    with path.open(encoding="utf-8-sig",newline="") as f:
        prev = [r for r in csv.DictReader(f) if r["arm"]=="fixed"]
    orders = [r for r in records["orders"] if r["arm"]=="current"]
    tickets = [r for r in records["tickets"] if r["arm"]=="current"]
    for tr,a,b,c in zip(records["trace"],orders,tickets,prev,strict=True):
        omitted = set(map(int,b["excluded_pair"].split()))
        ranking = " ".join(s for s in a["order"].split() if int(s) not in omitted)
        if (ranking!=c["ranking"] or tr["final_mask"]!=int(c["mask"])
                or any(str(b[k] if b[k] is not None else "")!=c[k] for k in
                       ("draw","date","tickets","ticket_grades","any_prize","reference_yen"))):
            raise ValueError(f"previous study changed at {a['draw']}")


def summarize(records,sha):
    trace = records["trace"]
    n = len(trace)
    if not n or [r["draw"] for r in trace]!=list(range(WARMUP+1,WARMUP+1+n)):
        raise ValueError("unexpected evaluation dates")
    if len(records["orders"])!=n*len(ARMS) or len(records["tickets"])!=n*len(TICKET_ARMS):
        raise ValueError("wrong number of comparisons")
    if len(records["blocks"])!=n*len(MASKS) or len(records["numbers"])!=n*N:
        raise ValueError("wrong number of scores")
    orders = {k:[r for r in records["orders"] if r["arm"]==k] for k in ARMS}
    tickets = {k:[r for r in records["tickets"] if r["arm"]==k] for k in TICKET_ARMS}
    if any([r["draw"] for r in group]!=[r["draw"] for r in trace]
           for group in (*orders.values(),*tickets.values())):
        raise ValueError("unaligned study records")
    indices = list(range(n))
    periods = dict(all=indices,all_equal=[i for i,r in enumerate(trace) if r["all_equal"]],
                   other=[i for i,r in enumerate(trace) if not r["all_equal"]],
                   warmup=indices[:WINDOW],after_warmup=indices[WINDOW:])
    periods.update({f"quarter{j+1}":indices[n*j//4:n*(j+1)//4] for j in range(4)})
    periods.update({f"last_{j}":indices[-j:] for j in (104,52,26) if n>=j})
    null = rank_null(n)
    sections = {}
    for label,idx in periods.items():
        if not idx:
            continue
        ranks = {k:[group[i] for i in idx] for k,group in orders.items()}
        layouts_ = {k:[group[i] for i in idx] for k,group in tickets.items()}
        a,b = trace[idx[0]],trace[idx[-1]]
        sections[label] = dict(n=len(idx),first=a["draw"],last=b["draw"],start=a["date"],end=b["date"],
            gated=sum(trace[i]["gate"] for i in idx),
            ranks={k:rank_totals(v,ranks["current"],null if label=="all" else None)
                   for k,v in ranks.items()},
            tickets={k:ticket_totals(v,layouts_["current"]) for k,v in layouts_.items()})
    return dict(version=VERSION,source_sha256=sha,primary=PRIMARY,reference="current",research_only=True,
                masks={k:subset.subset_name(i) for i,k in enumerate(MASKS)},penalty=PENALTY,
                reasons=dict(Counter(r["reason"] for r in trace)),distinct=dict(Counter(r["distinct"] for r in trace)),
                initial_masks=dict(Counter(r["initial_mask"] for r in trace)),
                final_masks=dict(Counter(r["final_mask"] for r in trace)),
                best_positive_blocks=dict(Counter(r["best_positive_blocks"] for r in trace)),
                uniform_retry=[r["draw"] for r in trace if r["reason"]=="unawarded_first"],
                all_equal=sum(r["all_equal"] for r in trace),partly_tied=sum(1<r["distinct"]<N for r in trace),
                no_ties=sum(r["distinct"]==N for r in trace),sections=sections)


def save(records,sha,folder):
    summary = summarize(records,sha)
    folder.mkdir(parents=True,exist_ok=False)
    for name,rows in records.items():
        with (folder/f"{name}.csv").open("w",encoding="utf-8-sig",newline="") as f:
            writer = csv.DictWriter(f,fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    (folder/"summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2,allow_nan=False)+"\n",
                                       encoding="utf-8")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir",type=Path,required=True)
    parser.add_argument("--check-previous",type=Path)
    parser.add_argument("--verify-production",action="store_true")
    args = parser.parse_args()
    rows,sha = source_study.source()
    records = replay(rows,check=args.verify_production)
    if args.check_previous:
        reference_check(records,args.check_previous)
    if sha!=source_study.source()[1]:
        raise ValueError("source changed during replay")
    result = save(records,sha,args.out_dir)
    print(json.dumps(result["sections"]["all"]["tickets"],ensure_ascii=False,allow_nan=False))


if __name__=="__main__":
    main()
