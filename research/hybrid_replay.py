"""Research-only mixed five-ticket replay. No publication or changes to the official ledger."""
import argparse
from collections import Counter
import csv
from itertools import combinations, product
import json
from pathlib import Path

from audit_ledger import grade_ticket, money, nums
from balanced_uniform_portfolio import validate_portfolio
from production_pair_ridge import WARMUP, pair_plans
from production_roi_cash35_v2 import training_arrays_from_canonical_rows
from research import rank_allocation as allocation
from research import switch_replay as timing
from research.exclusion_pair_replay import upper_tail
from research.subset32_draw_replay import evaluate

VERSION = "hybrid-disjoint35-v1"
FIRST,LAST = 709,734
START = timing.START
REFERENCE,CHALLENGER,PRIMARY = "current","spread","c3s2"
PARENTS = dict(C=allocation.REFERENCE,S="current_tail_spread",F="current_fixed_four",G="current_fixed_five")
CODES = dict(current="C",spread="S",four="F",five="G")
RULES = ("balanced","adaptive")
MIXES = ("c4s1","c3s2","c2s3","c1s4","c2s2f","c2s2g")
ROUTED = ("balanced_mix","adaptive_mix")
ARMS = (*CODES,*RULES,*MIXES,*ROUTED)
METRICS = timing.METRICS
source,pack = timing.source,timing.pack


def rebuild(rows,*,check=False):
    """Create the four candidate portfolios using only results before each target."""
    if len(rows)<START-1:
        raise ValueError("insufficient history")
    main,bonus,_ = training_arrays_from_canonical_rows(rows)
    metadata = allocation.previous.iterations(rows,main,check=check)
    frames = []
    for (i,_,pair,_),(j,orders,*_) in zip(pair_plans(main,bonus),metadata,strict=True):
        if i!=j or rows[i]["回別"]!=f"第{i+1}回":
            raise ValueError("date or round differs")
        order = orders["current"]
        groups = timing.candidates(rows[:i],order,pair)
        held,locked,_ = allocation.anchor(groups["current"],[x for x in order if x not in pair])
        opt = allocation.improve(held,locked,main[i-104:i],bonus[i-104:i])
        parents = dict(C=groups["current"],S=groups["spread"],F=opt["four"][0],G=opt["five"][0])
        frames.append(dict(draw=i+1,date=rows[i]["抽せん日"],order=order,parents=parents))
    return frames


def observations(frames,rows):
    if len(rows)!=len(frames)+WARMUP:
        raise ValueError("missing candidate rounds")
    history = []
    for i,r in enumerate(frames,WARMUP):
        if r["draw"]!=i+1 or rows[i]["抽せん日"]!=r["date"] or rows[i]["回別"]!=f"第{i+1}回":
            raise ValueError("candidate source mismatch")
        pair = {side:r["parents"][CODES[side]] for side in (REFERENCE,CHALLENGER)}
        history.append(dict(draw=i+1,date=r["date"],**timing.evaluate_pair(pair,rows[i])))
    return history


def check_history(frames,rows,stage9=None,stage10=None):
    history = observations(frames,rows)
    states = timing.replay(history)
    if stage9:
        with (stage9/"allocation.csv").open(encoding="utf-8-sig",newline="") as f:
            ref = {(int(r["draw"]),r["arm"]):r for r in csv.DictReader(f) if r["arm"] in PARENTS.values()}
        if len(ref)!=len(frames)*4:
            raise ValueError("previous allocation count mismatch")
        for r in frames:
            for code,arm in PARENTS.items():
                x = ref[r["draw"],arm]
                if (r["date"]!=x["date"] or pack(r["parents"][code])!=x["tickets"]
                        or x["top"].split()!=list(map(str,r["order"][:7]))):
                    raise ValueError("stage 9 baseline mismatch")
    if stage10:
        with (stage10/"candidates.csv").open(encoding="utf-8-sig",newline="") as f:
            ref = list(csv.DictReader(f))
        for (r,a),item in zip(((r,a) for r in history for a in timing.PARENTS),ref,strict=True):
            if (r["draw"]!=int(item["draw"]) or a!=item["side"] or any(
                    str(v if v is not None else "")!=item[k] for k,v in r[a].items())):
                raise ValueError("stage 10 portfolio mismatch")
        with (stage10/"decisions.csv").open(encoding="utf-8-sig",newline="") as f:
            for s,item in zip(states,csv.DictReader(f),strict=True):
                if any(str(v)!=item[k] for k,v in s.items()):
                    raise ValueError("stage 10 selection mismatch")
    return states


QUOTAS = {
    "c4s1": (("C",4),("S",1)), "c3s2": (("C",3),("S",2)),
    "c2s3": (("S",3),("C",2)), "c1s4": (("S",4),("C",1)),
    "c2s2f": (("F",1),("C",2),("S",2)),
    "c2s2g": (("G",1),("C",2),("S",2)),
}


def choose(profile,catalog,masks):
    """Minimize changed positions first, independently of the result or cash."""
    options = []
    for code,count in QUOTAS[profile]:
        labels = [key for key in catalog if key[0]==code]
        if code in ("F","G"):
            standard = {t for key,t in catalog.items() if key[0] in ("C","S")}
            labels = [key for key in labels if catalog[key] not in standard]
        options.append(tuple(combinations(labels,count)))
    best = None
    for blocks in product(*options):
        labels = sum(blocks,())
        seen = 0
        changes = []
        for label in labels:
            mask = masks[label]
            changes.append((seen & mask).bit_count())
            seen |= mask
        if best and 35-seen.bit_count()>best[0]:
            continue
        if len({masks[k] for k in labels})!=5:
            continue
        kept = {k[0] for k,n in zip(labels,changes) if not n}
        key = (35-seen.bit_count(),-len(kept),max(changes),-changes.count(0),labels)
        if best is None or key<best:
            best = key
    if best is None:
        raise ValueError(f"{profile}: no eligible distinct source tickets")
    return best[-1]


def repair(profile,labels,catalog,order):
    raw = tuple(catalog[k] for k in labels)
    reserved = set().union(*raw)
    pool = {n for k,t in catalog.items() if k[0] in ("C","S") for n in t}
    fill = iter(n for n in order if n in pool and n not in reserved)
    taken,final,edits = set(),[],[]
    for ticket in raw:
        keep = set(ticket)-taken
        taken.update(ticket)
        edits.append(7-len(keep))
        final.append(tuple(sorted([*keep,*(next(fill) for _ in range(edits[-1]))])))
    validate_portfolio(final)
    if len(set(raw))!=5 or sum(edits)!=35-len(reserved):
        raise ValueError("invalid source or edit count")
    return dict(profile=profile,labels=labels,original=raw,tickets=tuple(final),edits=tuple(edits))


def plans(parents,order,state):
    if (sorted(order)!=list(range(1,38)) or set(parents)!=set(PARENTS)
            or any(state[k] not in timing.PARENTS for k in RULES)
            or state["draw"]!=state["through"]+1 or state["draw"]<START):
        raise ValueError("invalid inputs or timing")
    catalog = {}
    for code in PARENTS:
        validate_portfolio(parents[code])
        for i,t in enumerate(parents[code],1):
            catalog[f"{code}{i}"] = tuple(sorted(map(int,t)))
    masks = {k:sum(1<<x for x in t) for k,t in catalog.items()}
    layouts = {a:repair(a,tuple(k for k in catalog if k[0]==code),catalog,order)
               for a,code in CODES.items()}
    for profile in MIXES:
        labels = choose(profile,catalog,masks)
        layouts[profile] = repair(profile,labels,catalog,order)
    for key in RULES:
        layouts[key] = layouts[state[key]]
        layouts[key+"_mix"] = layouts[PRIMARY if state[key]==REFERENCE else "c2s3"]
    return {k:layouts[k] for k in ARMS}


def score(plan,actual,parents):
    tickets,raw = plan["tickets"],plan["original"]
    result = evaluate(tickets,actual)
    main,bonus = nums(actual["本数字"]),nums(actual["ボーナス数字"])
    before = [grade_ticket(t,main,bonus) for t in raw]
    grades = [g for _,_,g in before if g!="はずれ"]
    cash = [money(actual.get(g+"当選金額")) for g in grades]
    top = max(h for h,_,_ in before)
    e = plan["edits"]
    codes = {key[0] for key,n in zip(plan["labels"],e,strict=True) if not n}
    return dict(profile=plan["profile"],labels=" ".join(plan["labels"]),
                original=pack(raw),tickets=pack(tickets),changes=" ".join(map(str,e)),replaced=sum(e),
                unedited=e.count(0),intact_sources=len(codes),raw_coverage=35-sum(e),
                same_current=int(set(tickets)==set(map(tuple,parents["C"]))),
                same_spread=int(set(tickets)==set(map(tuple,parents["S"]))),
                raw_grades="|".join(g for _,_,g in before),raw_any_prize=int(bool(grades)),
                raw_main_ge4=int(top>=4),raw_main_ge5=int(top>=5),
                raw_reference_yen=None if None in cash else sum(cash),
                main_ge6=int(max(len(set(main).intersection(t)) for t in tickets)>=6),**result)


def replay(frames,states,rows):
    results = []
    for frame,s in zip(frames[timing.WINDOW:],states,strict=True):
        draw = frame["draw"]
        if s["draw"]!=draw or rows[draw-1]["回別"]!=f"第{draw}回":
            raise ValueError("unpaired target")
        candidates = plans(frame["parents"],frame["order"],s)
        results.append({arm:dict(draw=draw,date=frame["date"],arm=arm,
                                 **score(plan,rows[draw-1],frame["parents"]))
                        for arm,plan in candidates.items()})
    return results


def summary(results,*,diagnostics=False):
    """Use paired draws, never the number of tickets, as the sample size."""
    n = len(results)
    if not n or any(set(r)!=set(ARMS) for r in results):
        raise ValueError("incomplete set of strategies")
    totals = {}
    for a in ARMS:
        chosen = [r[a] for r in results]
        fields = (*METRICS,"main_ge6","winning_tickets","raw_any_prize","raw_main_ge4","raw_main_ge5",
                  "replaced","unedited","same_current","same_spread")
        stats = {k:sum(v[k] for v in chosen) for k in fields}
        stats.update(n=n,rate=stats["any_prize"]/n,retained=1-stats["replaced"]/(35*n),
                     unaltered=sum(v["replaced"]==0 for v in chosen),
                     mixed_intact=sum(v["intact_sources"]>=2 for v in chosen),
                     profiles=dict(Counter(v["profile"] for v in chosen)),
                     grades=dict(Counter(g for v in chosen for g in v["ticket_grades"].split("|"))))
        for field in ("reference_yen","raw_reference_yen"):
            cash = [v[field] for v in chosen]
            stats[field] = None if None in cash else sum(cash)
            if field=="reference_yen":
                stats["capped_yen"] = None if None in cash else sum(min(v,timing.CAP) for v in cash)
        for name in (REFERENCE,CHALLENGER,"adaptive","raw"):
            paired = {}
            for k in METRICS:
                diff = [r[a][k]-(r[a]["raw_"+k] if name=="raw" else r[name][k]) for r in results]
                paired[k] = dict(gained=diff.count(1),lost=diff.count(-1),delta=sum(diff))
            cash = [(r[a]["reference_yen"],r[a]["raw_reference_yen"] if name=="raw"
                     else r[name]["reference_yen"]) for r in results]
            if any(None in pair for pair in cash):
                paired.update(delta_yen=None,drop_min=None,drop_max=None)
            else:
                diff = [x-y for x,y in cash]
                paired.update(delta_yen=sum(diff),drop_min=sum(diff)-max(diff),drop_max=sum(diff)-min(diff))
            stats["vs_"+name] = paired
        if diagnostics:
            fair = allocation.theory()
            stats["tests"] = {}
            for k in METRICS:
                p = upper_tail(stats[k],n,fair[k])
                stats["tests"][k] = dict(p_uniform=p,p_adjusted=min(1.,p*len(ARMS)*len(METRICS)))
        totals[a] = stats
    return totals


def summarize(results,sha):
    n = len(results)
    if not n or any(r[a]["draw"]!=i for i,r in enumerate(results,START) for a in ARMS):
        raise ValueError("incomplete evaluation history")
    periods = {"all":(0,n),"first_half":(0,n//2),"second_half":(n//2,n)}
    if n>=4:
        periods.update({f"quarter{i+1}":(n*i//4,n*(i+1)//4) for i in range(4)})
    periods.update({f"last_{k}":(n-k,n) for k in (104,52,26) if n>=k})
    sections = {}
    for key,(i,j) in periods.items():
        if j<=i:
            continue
        lo,hi = results[i][REFERENCE],results[j-1][REFERENCE]
        sections[key] = dict(first=lo["draw"],last=hi["draw"],start=lo["date"],end=hi["date"],n=j-i,
                             totals=summary(results[i:j],diagnostics=key=="all"))
    return dict(version=VERSION,primary=PRIMARY,reference=REFERENCE,parents=PARENTS,quotas=QUOTAS,
                research_only=True,source_sha256=sha,production_promotion=False,prepared=timing.WINDOW,
                tested_metrics=METRICS,comparisons=len(METRICS)*len(ARMS),cap_yen=timing.CAP,
                theory=allocation.theory(),sections=sections)


def save(frames,states,rows,sha,folder):
    if states!=check_history(frames,rows):
        raise ValueError("invalid routing decisions")
    results = replay(frames,states,rows)
    report = summarize(results,sha)
    inputs = [dict(draw=f["draw"],date=f["date"],through=s["through"],order=" ".join(map(str,f["order"])),
                   **{code:pack(f["parents"][code]) for code in PARENTS},**{k:s[k] for k in RULES})
              for f,s in zip(frames[timing.WINDOW:],states,strict=True)]
    folder.mkdir(parents=True,exist_ok=False)
    timing.write_table(folder/"inputs.csv",inputs)
    timing.write_table(folder/"hybrids.csv",[r[a] for r in results for a in ARMS])
    (folder/"summary.json").write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+"\n",
                                       encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir",required=True,type=Path)
    parser.add_argument("--check-stage9",type=Path)
    parser.add_argument("--check-stage10",type=Path)
    parser.add_argument("--verify-production",action="store_true")
    args = parser.parse_args()
    rows,sha = source()
    frames = rebuild(rows,check=args.verify_production)
    states = check_history(frames,rows,args.check_stage9,args.check_stage10)
    if source()[1]!=sha:
        raise ValueError("draw history changed")
    report = save(frames,states,rows,sha,args.out_dir)
    print(json.dumps(report["sections"]["all"]["totals"][PRIMARY],ensure_ascii=False,allow_nan=False))


if __name__=="__main__":
    main()
