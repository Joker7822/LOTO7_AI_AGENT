"""Historical 2 x 3 x 6 allocation experiment. No publication or ledger writes."""
import argparse
import csv
import json
from collections import Counter
from itertools import combinations, product
from math import comb, fsum
from pathlib import Path

import numpy as np

from balanced_uniform_portfolio import validate_portfolio
import production_pair_ridge as ridge
import production_subset32 as subset
from production_roi_cash35_v2 import training_arrays_from_canonical_rows
from production_roi_cooccurrence35_v4 import candidate_from_canonical_rows
from research import rank_tie_audit as previous
from research.exclusion_pair_replay import random_layout_rate, upper_tail, fair_win_rate
from research.subset32_draw_replay import evaluate

VERSION = "rank-allocation-2x3x6-v1"
FIRST,LAST = 709,734
RANKS = ("current","learned")
RANK_KEYS = dict(current="current",learned=previous.PRIMARY)
PAIRS = ("fixed","protect","tail")
LAYOUTS = ("v4","anchor","group","spread","four","five")
ARMS = tuple("_".join(t) for t in product(RANKS,PAIRS,LAYOUTS))
REFERENCE = "current_fixed_v4"
PRIMARY = "current_protect_anchor"
METRICS = ("any_prize","main_ge4","main_ge5")
WARMUP = ridge.WARMUP
LABELS = set(range(1,38))
WINDOW,HALF = 104,52
PICKS = 7
SWAPS = np.array([(a,b) for a,b in combinations(range(35),2) if a//7!=b//7],dtype=int)


def protected_pair(scores,priority,order,fixed):
    """Use the same pair model, restricting the eligible pairs to ranks 8..37."""
    if not set(order[:7]).intersection(fixed):
        return fixed
    allowed = np.ones(37,dtype=bool)
    allowed[np.array(order[:7])-1] = False
    candidates = np.flatnonzero(allowed[ridge.LEFT]&allowed[ridge.RIGHT])
    idx = candidates[np.lexsort((priority[candidates],scores[candidates]))[-1]]
    return int(ridge.LEFT[idx]+1),int(ridge.RIGHT[idx]+1)


def anchor(tickets,eligible):
    """Keep the group that already contains the most top-seven numbers, then swap minimally."""
    best = set(eligible[:7])
    overlaps = [len(best.intersection(t)) for t in tickets]
    locked = overlaps.index(max(overlaps))
    if len(eligible)!=35 or set(eligible)!=set().union(*tickets) or len(set(eligible))!=35:
        raise ValueError("inconsistent 35-number pool")
    missing = [x for x in eligible[:7] if x not in tickets[locked]]
    surplus = [x for x in eligible[7:] if x in tickets[locked]]
    change = {}
    for x,y in zip(missing,surplus,strict=True):
        change[x],change[y] = y,x
    result = [tuple(sorted(change.get(x,x) for x in t)) for t in tickets]
    return result,locked,len(missing)


def improve(held,locked,main,bonus):
    """Evaluate one swap between two of the remaining four tickets on two past 52-draw blocks."""
    if main.shape!=(WINDOW,37) or main.shape!=bonus.shape or locked not in range(5):
        raise ValueError("need one locked ticket and 104 complete prior draws")
    pool = np.asarray(held,dtype=int).flatten()-1
    moves = SWAPS[(SWAPS[:,0]//7!=locked)&(SWAPS[:,1]//7!=locked)]
    a,b = moves.T
    left,right = a//7,b//7
    def changes(data):
        hits = data[:,pool].reshape(WINDOW,5,7).sum(axis=2).T
        delta = data[:,pool[b]].T.astype(int)-data[:,pool[a]].T
        return hits,hits[left]+delta,hits[right]-delta
    h,hl,hr = changes(main)
    z,zl,zr = changes(bonus)
    def diff(base,x,y):
        counts = base.sum(axis=0)-base[left]-base[right]
        after = (counts>0)|x|y
        return (after.astype(int)-base.any(axis=0)).reshape(len(a),2,HALF).sum(axis=2)
    def paid(m,e):
        return (m>=4)|((m==3)&(e>0))
    wins = diff(paid(h,z),paid(hl,zl),paid(hr,zr))
    gains = {k:diff(h>=k,hl>=k,hr>=k) for k in (4,5)}
    result = {}
    for k,name in ((4,"four"),(5,"five")):
        target = gains[k]
        ok = (target>=0).all(axis=1)&(target.sum(axis=1)>0)&(wins>=0).all(axis=1)
        indices = np.flatnonzero(ok)
        if not len(indices):
            result[name] = (held,"")
            continue
        idx = max(indices,key=lambda j:(target[j].sum(),target[j].min(),wins[j].sum(),gains[9-k][j].sum(),-j))
        x,y = int(pool[a[idx]]+1),int(pool[b[idx]]+1)
        switch = {x:y,y:x}
        trial = [tuple(sorted(switch.get(n,n) for n in t)) for t in held]
        result[name] = (trial,f"{x:02d} {y:02d}")
    return result


def plans(prefix,main,bonus,orders,fixed,weights):
    n = len(prefix)
    if (len(main)!=n or len(bonus)!=n or n<WARMUP or
            any(sorted(orders[k])!=list(range(1,38)) for k in RANK_KEYS.values())):
        raise ValueError("expected complete prior data and two 37-number orders")
    design = ridge.features(main,bonus)
    scores = np.round(design@np.asarray(weights),12)
    pos = np.argsort(subset.rank_order(np.ones(37),n+1))
    priority = 37*np.minimum(pos[ridge.LEFT],pos[ridge.RIGHT])+np.maximum(pos[ridge.LEFT],pos[ridge.RIGHT])
    winner = np.lexsort((priority,scores))[-1]
    if tuple(fixed)!=(int(ridge.LEFT[winner]+1),int(ridge.RIGHT[winner]+1)):
        raise ValueError("inconsistent pair model")
    cache,result = {},{}
    for rank in RANKS:
        order = orders[RANK_KEYS[rank]]
        retry = int(order!=orders["current"] and bool(subset.unawarded_matches(prefix,order)))
        fit_order = orders["current"] if retry else order
        key = tuple(fit_order)
        if key not in cache:
            cache[key] = candidate_from_canonical_rows(prefix,fit_order)[0]
        pairs = (fixed,protected_pair(scores,priority,order,fixed),tuple(sorted(order[-2:])))
        for policy,pair in zip(PAIRS,pairs,strict=True):
            eligible = [x for x in order if x not in pair]
            base = ridge.fixed_tickets(fit_order,pair,cache[key])[0]
            held,locked,moved = anchor(base,eligible)
            groups = [tuple(sorted(eligible[k:k+7])) for k in range(0,35,7)]
            spread = [tuple(sorted(eligible[k::5])) for k in range(5)]
            options = dict(v4=(base,""),anchor=(held,""),group=(groups,""),spread=(spread,""))
            options.update(improve(held,locked,main[-WINDOW:],bonus[-WINDOW:]))
            for layout,(tickets,exchange) in options.items():
                validate_portfolio(tickets)
                if LABELS.difference(*tickets)!=set(pair):
                    raise ValueError("wrong pool")
                is_held = layout in ("anchor","four","five")
                arm = "_".join((rank,policy,layout))
                result[arm] = dict(tickets=tickets,rank=rank,policy=policy,layout=layout,
                                   pair=tuple(pair),top=tuple(order[:7]),retained=tuple(eligible[:7]),
                                   retry=retry if is_held or layout=="v4" else 0,
                                   locked=locked+1 if is_held else (1 if layout=="group" else 0),
                                   swaps=moved if is_held else 0,exchange=exchange)
    return result


def forecast(prefix):
    main,bonus,_ = training_arrays_from_canonical_rows(prefix)
    _,orders,*_ = next(previous.iterations(prefix,main,next_only=True))
    _,_,pair,weights = ridge.next_pair(main,bonus)
    return orders,plans(prefix,main,bonus,orders,pair,weights)


def score(arm,plan,actual):
    tickets = plan["tickets"]
    raw,used = set(plan["top"]),set(plan["retained"])
    outcome = evaluate(tickets,actual)
    main,bonus = (set(map(int,actual[k].split())) for k in ("本数字","ボーナス数字"))
    hits = [len(main.intersection(t)) for t in tickets]
    extras = [len(bonus.intersection(t)) for t in tickets]
    overlaps = [len(raw.intersection(t)) for t in tickets]
    exact3 = sum(h==3 for h in hits)
    six = sum(h==3 and z>0 for h,z in zip(hits,extras))
    max3 = max(hits)==3
    if outcome["any_prize"]!=int(max(hits)>=4 or six>0):
        raise ValueError("inconsistent grade")
    if plan["locked"] and set(tickets[plan["locked"]-1])!=used:
        raise ValueError("changed anchored group")
    if sorted(plan["pair"])!=list(map(int,outcome["excluded_pair"].split())):
        raise ValueError("unexpected exclusion")
    return dict(arm=arm,rank=plan["rank"],policy=plan["policy"],layout=plan["layout"],
                top=" ".join(map(str,plan["top"])),retained=" ".join(map(str,plan["retained"])),
                retry=plan["retry"],locked=plan["locked"],swaps=plan["swaps"],exchange=plan["exchange"],
                tickets=previous.source_study.pack(tickets),hits=" ".join(map(str,hits)),
                extras=" ".join(map(str,extras)),max_hit=max(hits),top_main=len(raw&main),
                omitted_main=" ".join(map(str,sorted(main&set(plan["pair"])))),
                top_lost=len(raw&set(plan["pair"])),top_main_lost=len(raw&main&set(plan["pair"])),
                top_together=int(max(overlaps)==7),retained_together=int(any(set(t)==used for t in tickets)),
                top_max=max(overlaps),exact3_tickets=exact3,six_tickets=six,
                max3=int(max3),max3_win=int(max3 and six>0),max3_miss=int(max3 and not six),
                main_ge6=int(max(hits)>=6),all_main_kept=int(outcome["excluded_main"]==0),
                random_expected=random_layout_rate(7-outcome["excluded_main"],2-outcome["excluded_bonus"]),
                **outcome)


def replay(rows,*,check=False):
    if len(rows)<=WARMUP:
        raise ValueError("need at least one completed target")
    main,bonus,_ = training_arrays_from_canonical_rows(rows)
    data = []
    it = previous.iterations(rows,main,check=check)
    for (i,_,pair,weights),(j,orders,trace,*_) in zip(ridge.pair_plans(main,bonus),it,strict=True):
        if i!=j:
            raise ValueError("rank and pair dates differ")
        choices = plans(rows[:i],main[:i],bonus[:i],orders,pair,weights)
        for arm in ARMS:
            data.append(dict(draw=i+1,date=rows[i]["抽せん日"],mask=trace["final_mask"],
                             **score(arm,choices[arm],rows[i])))
    return data


def theory():
    def at_least(k):
        # Two disjoint tickets cannot both have at least four of the seven mains.
        return 5*sum(comb(7,h)*comb(30,7-h) for h in range(k,8))/comb(37,7)
    return dict(any_prize=fair_win_rate(),main_ge4=at_least(4),main_ge5=at_least(5),
                six_given_three=1-comb(26,2)/comb(30,2),jackpot=5/comb(37,7))


def totals(rows,ref,*,diagnostics=False):
    n = len(rows)
    if not n or n!=len(ref):
        raise ValueError("unpaired results")
    fields = ("any_prize","winning_tickets","main_ge3","main_ge4","main_ge5","main_ge6","max3","max3_win",
              "max3_miss","exact3_tickets","six_tickets","top_lost","top_main_lost","top_main","top_together",
              "retained_together","excluded_main","excluded_bonus","all_main_kept","retry","swaps")
    result = {k:sum(r[k] for r in rows) for k in fields}
    cash = [r["reference_yen"] for r in rows]
    totals_3,exact = result["max3"],result["exact3_tickets"]
    result.update(n=n,rate=result["any_prize"]/n,max3_rate=result["max3_win"]/totals_3 if totals_3 else None,
                  six_rate=result["six_tickets"]/exact if exact else None,
                  conflict=sum(r["top_lost"]>0 for r in rows),
                  swapped=sum(bool(r["exchange"]) for r in rows),
                  expected_if_shuffled=fsum(r["random_expected"] for r in rows),
                  reference_yen=None if None in cash else sum(cash),
                  grades=dict(Counter(g for r in rows for g in r["ticket_grades"].split("|"))),
                  changed=sum(set(a["tickets"].split("|"))!=set(b["tickets"].split("|")) for a,b in zip(rows,ref)),
                  main_recovered=sum(len(set(b["omitted_main"].split())-set(a["omitted_main"].split()))
                                     for a,b in zip(rows,ref)),
                  main_sacrificed=sum(len(set(a["omitted_main"].split())-set(b["omitted_main"].split()))
                                      for a,b in zip(rows,ref)))
    tests = {}
    for k in METRICS:
        diff = [a[k]-b[k] for a,b in zip(rows,ref)]
        test = dict(gained=diff.count(1),lost=diff.count(-1),delta=sum(diff))
        if diagnostics:
            p = upper_tail(result[k],n,theory()[k])
            test.update(p_uniform=p,p_adjusted=min(1.,p*len(ARMS)*len(METRICS)))
        tests[k] = test
    result["comparisons"] = tests
    return result


def validate(data):
    width = len(ARMS)
    if not data or len(data)%width:
        raise ValueError("incomplete comparisons")
    for start in range(0,len(data),width):
        rows = data[start:start+width]
        expected = WARMUP+1+start//width
        if ([r["arm"] for r in rows]!=list(ARMS) or any(r["draw"]!=expected for r in rows)
                or len({r["date"] for r in rows})!=1 or len({r["mask"] for r in rows})!=1):
            raise ValueError("misaligned draws")
        pools = {}
        for r in rows:
            if r["arm"]!="_".join(r[k] for k in ("rank","policy","layout")):
                raise ValueError("incorrect comparison label")
            key = (r["rank"],r["policy"])
            if pools.setdefault(key,r["excluded_pair"])!=r["excluded_pair"]:
                raise ValueError("inconsistent number exclusions")
            if (r["policy"]!="fixed" and r["top_lost"]) or (r["locked"] and not r["retained_together"]):
                raise ValueError("top numbers not protected")
            if (r["max3_win"]+r["main_ge4"]!=r["any_prize"] or r["max3_win"]+r["max3_miss"]!=r["max3"]
                    or r["six_tickets"]>r["exact3_tickets"]):
                raise ValueError("inconsistent prize counts")
        if pools["current","fixed"]!=pools["learned","fixed"]:
            raise ValueError("changed fixed exclusions")


def summarize(data,sha):
    validate(data)
    groups = {a:data[j::len(ARMS)] for j,a in enumerate(ARMS)}
    base = groups[REFERENCE]
    n = len(base)
    indices = list(range(n))
    periods = dict(all=indices,conflict=[i for i,r in enumerate(base) if r["top_lost"]],
                   no_conflict=[i for i,r in enumerate(base) if not r["top_lost"]],
                   all_equal=[i for i,r in enumerate(base) if r["mask"]==0],
                   other=[i for i,r in enumerate(base) if r["mask"]!=0])
    periods.update({f"quarter{j+1}":indices[n*j//4:n*(j+1)//4] for j in range(4)})
    periods.update({f"last_{k}":indices[-k:] for k in (104,52,26) if n>=k})
    sections = {}
    for label,idx in periods.items():
        if not idx:
            continue
        selected = {a:[group[i] for i in idx] for a,group in groups.items()}
        ref = selected[REFERENCE]
        results = {}
        for a,group in selected.items():
            r = group[0]
            score_ = totals(group,ref,diagnostics=label=="all")
            for field,comparator in (
                ("within_pool",f"{r['rank']}_{r['policy']}_v4"),
                ("vs_fixed",f"{r['rank']}_fixed_{r['layout']}"),
                ("vs_anchor",f"{r['rank']}_{r['policy']}_anchor")):
                diff = [x["any_prize"]-y["any_prize"] for x,y in zip(group,selected[comparator])]
                score_[field] = dict(comparator=comparator,gained=diff.count(1),lost=diff.count(-1),delta=sum(diff))
            results[a] = score_
        sections[label] = dict(n=len(idx),first=ref[0]["draw"],last=ref[-1]["draw"],start=ref[0]["date"],
                               end=ref[-1]["date"],totals=results)
    return dict(version=VERSION,reference=REFERENCE,primary=PRIMARY,research_only=True,
                production_promotion=False,source_sha256=sha,theory=theory(),comparisons=len(ARMS)*len(METRICS),
                sections=sections)


def reference_check(data,folder):
    tracked = {f"{rank}_fixed_v4":name for rank,name in RANK_KEYS.items()}
    with (folder/"tickets.csv").open(encoding="utf-8-sig",newline="") as f:
        old = [r for r in csv.DictReader(f) if r["arm"] in tracked.values()]
    current = [r for r in data if r["arm"] in tracked]
    for a,b in zip(current,old,strict=True):
        keys = ("draw","date","tickets","ticket_grades","retry","excluded_pair","reference_yen")
        if tracked[a["arm"]]!=b["arm"] or any(str(a[k] if a[k] is not None else "")!=b[k] for k in keys):
            raise ValueError("previous tickets differ at "+str(a["draw"]))
    with (folder/"orders.csv").open(encoding="utf-8-sig",newline="") as f:
        old = [r for r in csv.DictReader(f) if r["arm"] in tracked.values()]
    for a,b in zip(current,old,strict=True):
        if (str(a["draw"])!=b["draw"] or tracked[a["arm"]]!=b["arm"]
                or a["top"].split()!=b["order"].split()[:7] or a["top_main"]!=int(b["top7"])):
            raise ValueError("previous ranks differ at "+str(a["draw"]))


def save(data,sha,folder):
    report = summarize(data,sha)
    folder.mkdir(parents=True,exist_ok=False)
    with (folder/"allocation.csv").open("w",encoding="utf-8-sig",newline="") as f:
        w = csv.DictWriter(f,fieldnames=list(data[0]))
        w.writeheader()
        w.writerows(data)
    (folder/"summary.json").write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+"\n",
                                       encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir",required=True,type=Path)
    parser.add_argument("--check-previous",type=Path)
    parser.add_argument("--verify-production",action="store_true")
    args = parser.parse_args()
    rows,sha = previous.source_study.source()
    data = replay(rows,check=args.verify_production)
    if args.check_previous:
        reference_check(data,args.check_previous)
    if previous.source_study.source()[1]!=sha:
        raise ValueError("input changed during replay")
    report = save(data,sha,args.out_dir)
    print(json.dumps(report["sections"]["all"]["totals"][PRIMARY],ensure_ascii=False,allow_nan=False))


if __name__=="__main__":
    main()
