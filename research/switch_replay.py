"""Research-only walk-forward timing comparisons of two pre-existing disjoint layouts."""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from audit_ledger import nums
from production_pair_ridge import WARMUP, fixed_tickets, pair_plans, next_pair
from production_roi_cash35_v2 import training_arrays_from_canonical_rows
from production_roi_cooccurrence35_v4 import candidate_from_canonical_rows
from research import rank_allocation as previous
from research.exclusion_pair_replay import upper_tail
from research.subset32_draw_replay import evaluate

source = previous.previous.source_study.source
pack = previous.previous.source_study.pack
VERSION = "switch-timing-v1"
FIRST,LAST = 709,734
WINDOW,HALF,STEP = 104,52,26
START = WARMUP+WINDOW+1
REFERENCE,ALTERNATIVE,PRIMARY = "current","spread","balanced"
PARENTS = {REFERENCE:previous.REFERENCE,ALTERNATIVE:"current_tail_spread"}
ARMS = (REFERENCE,ALTERNATIVE,"w26","w52","w104","agree",PRIMARY,"step4","step13","adaptive")
METRICS = ("any_prize","main_ge4","main_ge5")
CAP = 10000


def candidates(prefix,order,pair):
    """Same pre-swap rank and fixed-ticket substitution as the frozen baseline."""
    if len(prefix)<WARMUP or sorted(order)!=list(range(1,38)):
        raise ValueError("incomplete prefix or rank")
    v4 = candidate_from_canonical_rows(prefix,order)[0]
    current = fixed_tickets(order,pair,v4)[0]
    spread = [tuple(sorted(order[k:35:5])) for k in range(5)]
    return {REFERENCE:current,ALTERNATIVE:spread}


def evaluate_pair(groups,actual):
    result = {}
    main = set(nums(actual["本数字"]))
    for a in PARENTS:
        tickets = groups[a]
        score = evaluate(tickets,actual)
        score.update(tickets=pack(tickets),main_ge6=int(max(len(main.intersection(t)) for t in tickets)>=6))
        result[a] = score
    return result


def rebuild(rows,*,check=False):
    if len(rows)<=WARMUP:
        raise ValueError("no past candidate draws")
    main,bonus,_ = training_arrays_from_canonical_rows(rows)
    ranks = previous.previous.iterations(rows,main,check=check)
    history = []
    for (i,_,pair,_),(j,orders,*_) in zip(pair_plans(main,bonus),ranks,strict=True):
        if i!=j or rows[i]["回別"]!=f"第{i+1}回":
            raise ValueError("unaligned data")
        groups = candidates(rows[:i],orders["current"],pair)
        history.append(dict(draw=i+1,date=rows[i]["抽せん日"],**evaluate_pair(groups,rows[i])))
    return history


def compare_previous(history,folder):
    with (folder/"allocation.csv").open(encoding="utf-8-sig",newline="") as f:
        reference = [r for r in csv.DictReader(f) if r["arm"] in PARENTS.values()]
    pairs = [(r,a) for r in history for a in PARENTS]
    for (r,a),old in zip(pairs,reference,strict=True):
        keys = ("tickets","ticket_grades","winning_tickets",*METRICS,"main_ge6","reference_yen","excluded_pair")
        if (r["draw"]!=int(old["draw"]) or r["date"]!=old["date"] or PARENTS[a]!=old["arm"]
                or any(str(r[a][k] if r[a][k] is not None else "")!=old[k] for k in keys)):
            raise ValueError(f"stage 9 mismatch at {r['draw']}: {a}")


def validate_history(history):
    for i,r in enumerate(history,WARMUP+1):
        if r["draw"]!=i or (i>WARMUP+1 and r["date"]<=history[i-WARMUP-2]["date"]):
            raise ValueError("nonconsecutive observations")
        for name in PARENTS:
            values = [r[name][k] for k in METRICS]
            if not (all(type(v) is int and v in (0,1) for v in values) and values==sorted(values,reverse=True)):
                raise ValueError("invalid grade indicators")


def signals(past):
    if len(past)!=WINDOW:
        raise ValueError("expected 104 completed draws")
    def diff(block,metric="any_prize"):
        return sum(r[ALTERNATIVE][metric]-r[REFERENCE][metric] for r in block)
    return dict(d26=diff(past[-26:]),d52=diff(past[-52:]),d104=diff(past),
                older52=diff(past[:HALF]),d4=diff(past,"main_ge4"),d5=diff(past,"main_ge5"))


def select_adaptive(past,states):
    """Score decisions already made on a separate completed 104-draw interval."""
    if len(past)!=WINDOW or len(states)!=WINDOW:
        raise ValueError("insufficient calibration period")
    if any(r["draw"]!=s["draw"] for r,s in zip(past,states,strict=True)):
        raise ValueError("adaptive dates disagree")
    best,selected = None,REFERENCE
    for i,arm in enumerate(ARMS[1:-1]):
        sides = [s[arm] for s in states]
        gains = [[r[side][k]-r[REFERENCE][k] for r,side in zip(past,sides)] for k in METRICS]
        win,four,five = gains
        if (min(sum(win[:HALF]),sum(win[HALF:]))<0 or sum(win)<=0 or sum(four)<0 or sum(five)<0):
            continue
        changes = sum(a!=b for a,b in zip(sides,sides[1:]))
        score = (sum(win),sum(five),sum(four),-changes,-i)
        if best is None or score>best:
            best,selected = score,arm
    return selected


def decision(past,states):
    """Decide before the target outcome. State indices begin at the first common evaluation."""
    if len(past)!=WINDOW or past[-1]["draw"]+1!=START+len(states):
        raise ValueError("unexpected decision date")
    i = len(states)
    draw = START+i
    d = signals(past)
    sides = {REFERENCE:REFERENCE,ALTERNATIVE:ALTERNATIVE}
    for n in (26,52,104):
        sides[f"w{n}"] = ALTERNATIVE if d[f"d{n}"]>0 else REFERENCE
    agree = min(d["d26"],d["d52"],d["d104"])>0
    sides["agree"] = ALTERNATIVE if agree else REFERENCE
    checks = (("recent26",d["d26"]>0),("recent52",d["d52"]>0),("older52",d["older52"]>0),
              ("four",d["d4"]>=0),("five",d["d5"]>=0))
    failures = [label for label,ok in checks if not ok]
    sides[PRIMARY] = REFERENCE if failures else ALTERNATIVE
    for n in (4,13):
        sides[f"step{n}"] = sides["agree"] if i%n==0 else states[-1][f"step{n}"]
    if i<WINDOW:
        policy = REFERENCE
    elif (i-WINDOW)%STEP==0:
        policy = select_adaptive(past,states[-WINDOW:])
    else:
        policy = states[-1]["adaptive_policy"]
    sides["adaptive"] = sides[policy]
    return dict(draw=draw,from_draw=past[0]["draw"],through=past[-1]["draw"],**d,
                blocked_by=" ".join(failures),review4=int(i%4==0),review13=int(i%13==0),
                refit=int(i>=WINDOW and (i-WINDOW)%STEP==0),adaptive_policy=policy,**sides)


def replay(history,*,include_next=False):
    validate_history(history)
    if len(history)<WINDOW+int(not include_next):
        raise ValueError("short history")
    states = []
    for i in range(WINDOW,len(history)+int(include_next)):
        states.append(decision(history[i-WINDOW:i],states))
    return states


def forecast(prefix):
    history = rebuild(prefix)
    state = replay(history,include_next=True)[-1]
    main,bonus,_ = training_arrays_from_canonical_rows(prefix)
    _,orders,*_ = next(previous.previous.iterations(prefix,main,next_only=True))
    return state,candidates(prefix,orders["current"],next_pair(main,bonus)[2])


def summary(chosen,base,other,sides,*,diagnostics=False):
    n = len(chosen)
    if not n or not len(base)==len(other)==len(sides)==n or not set(sides)<=set(PARENTS):
        raise ValueError("mismatched comparison length")
    counts = {k:sum(r[k] for r in chosen)
              for k in (*METRICS,"main_ge6","winning_tickets")}
    counts.update(rate=counts["any_prize"]/n,n=n,spread=sides.count(ALTERNATIVE),
                  switches=sum(a!=b for a,b in zip(sides,sides[1:])),
                  grades=dict(Counter(g for r in chosen for g in r["ticket_grades"].split("|"))))
    amounts = [r["reference_yen"] for r in chosen]
    counts["reference_yen"] = None if None in amounts else sum(amounts)
    counts["capped_yen"] = None if None in amounts else sum(min(CAP,v) for v in amounts)
    for name,comparison in ((REFERENCE,base),(ALTERNATIVE,other)):
        paired = {}
        for k in METRICS:
            diff = [r[k]-b[k] for r,b in zip(chosen,comparison)]
            paired[k] = dict(gained=diff.count(1),lost=diff.count(-1),delta=sum(diff))
        cash = [r["reference_yen"] for r in comparison]
        if None in cash or None in amounts:
            paired.update(delta_yen=None,drop_min=None,drop_max=None)
        else:
            delta = [x-y for x,y in zip(amounts,cash)]
            paired.update(delta_yen=sum(delta),drop_min=sum(delta)-max(delta),drop_max=sum(delta)-min(delta))
        counts["vs_"+name] = paired
    if diagnostics:
        fair = previous.theory()
        counts["tests"] = {}
        for field in METRICS:
            p = upper_tail(counts[field],n,fair[field])
            counts["tests"][field] = dict(p_uniform=p,p_adjusted=min(1.,p*len(ARMS)*len(METRICS)))
    return counts


def summarize(history,states,sha):
    if states!=replay(history):
        raise ValueError("decisions are not reproducible from preceding observations")
    active = history[WINDOW:]
    n = len(active)
    periods = {"all":(0,n),"first_half":(0,n//2),"second_half":(n//2,n)}
    if n>WINDOW:
        periods["adaptive_ready"] = (WINDOW,n)
    if n>=4:
        periods.update({f"quarter{i+1}":(n*i//4,n*(i+1)//4) for i in range(4)})
    periods.update({f"last_{k}":(n-k,n) for k in (104,52,26) if n>=k})
    sections = {}
    for name,(start,end) in periods.items():
        if start>=end:
            continue
        segment = active[start:end]
        decisions = states[start:end]
        base,other = ([r[a] for r in segment] for a in PARENTS)
        totals = {}
        for arm in ARMS:
            sides = [s[arm] for s in decisions]
            group = [r[a] for r,a in zip(segment,sides,strict=True)]
            totals[arm] = summary(group,base,other,sides,diagnostics=name=="all")
        sections[name] = dict(first=segment[0]["draw"],last=segment[-1]["draw"],start=segment[0]["date"],
                              end=segment[-1]["date"],n=len(segment),totals=totals)
    full = {a:sum(r[a]["any_prize"] for r in history) for a in PARENTS}
    return dict(version=VERSION,primary=PRIMARY,reference=REFERENCE,parents=PARENTS,research_only=True,
                source_sha256=sha,production_promotion=False,all_candidate_wins=full,prepared=WINDOW,
                tested_metrics=METRICS,comparisons=len(METRICS)*len(ARMS),cap_yen=CAP,
                adaptive_fits=dict(Counter(s["adaptive_policy"] for s in states if s["refit"])),
                blocked=dict(Counter(reason for s in states for reason in s["blocked_by"].split())),
                theory=previous.theory(),sections=sections)


def write_table(path,rows):
    with path.open("x",encoding="utf-8-sig",newline="") as f:
        writer = csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def save(history,sha,folder):
    states = replay(history)
    report = summarize(history,states,sha)
    records = [dict(draw=r["draw"],date=r["date"],side=a,**r[a]) for r in history for a in PARENTS]
    decisions,results = [],[]
    for i,(s,r) in enumerate(zip(states,history[WINDOW:],strict=True)):
        decisions.append(dict(**s,date=r["date"]))
        for arm in ARMS:
            result = r[s[arm]]
            results.append(dict(draw=s["draw"],date=r["date"],arm=arm,side=s[arm],
                                switched=int(i>0 and s[arm]!=states[i-1][arm]),
                                **{k:result[k] for k in (*METRICS,"main_ge6","winning_tickets",
                                                        "ticket_grades","reference_yen")}))
    folder.mkdir(parents=True,exist_ok=False)
    for stem,rows in (("candidates",records),("decisions",decisions),("switch_results",results)):
        write_table(folder/f"{stem}.csv",rows)
    (folder/"summary.json").write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+"\n",
                                       encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir",required=True,type=Path)
    parser.add_argument("--check-previous",type=Path)
    parser.add_argument("--verify-production",action="store_true")
    args = parser.parse_args()
    rows,sha = source()
    history = rebuild(rows,check=args.verify_production)
    if args.check_previous:
        compare_previous(history,args.check_previous)
    if source()[1]!=sha:
        raise ValueError("source changed during replay")
    report = save(history,sha,args.out_dir)
    print(json.dumps(report["sections"]["all"]["totals"][PRIMARY],ensure_ascii=False,allow_nan=False))


if __name__=="__main__":
    main()
