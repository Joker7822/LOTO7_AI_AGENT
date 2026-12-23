"""Stage 16. Compare fixed pair-count lookbacks and audit prior-block selection."""
import argparse
from collections import Counter
import csv
from hashlib import sha256
import json
from math import comb
from pathlib import Path

import numpy as np

from research import repartition_replay as prior

old = prior.old
FIRST, LAST, START = prior.FIRST, prior.LAST, prior.START
SOURCE, RATIOS = prior.SOURCE, prior.RATIOS
VERSION = "pair-window-stability-v1"
SPEC = Path(__file__).with_name("pair_window_protocol.json")
SPEC_HASH = "1ab0dfd3ab4512597953cea03e76c9f87479f5ff088c4db67be6fefc34ea33ef"
WINDOWS = (52, 78, 104, 130, 156)
METRICS = (*prior.METRICS, "main_ge6")
BLOCK, OMIT, END = 120, 307, 708
PRIMARY, REFERENCE = "w104_c3s2", "alternate_c3s2"
TESTS = len(RATIOS)*len(WINDOWS)*len(METRICS)
BASELINES = ("current", "spread", "alternate_c3s2", "alternate_c2s3")
CONTROLS = {k:k for k in BASELINES} | {"w104_"+q:"joint_"+q for q in RATIOS}
ARMS = (*BASELINES, *(f"w{w}_{q}" for q in RATIOS for w in WINDOWS))


def protocol():
    raw = SPEC.read_bytes()
    if sha256(raw).hexdigest() != SPEC_HASH:
        raise ValueError("pair-window protocol drift")
    return json.loads(raw)


def contributions(pool, prefix):
    """One column per earlier draw, including the optional replacement draw."""
    length = max(WINDOWS)+1
    if len(prefix) < length or len(set(pool)) != 14:
        raise ValueError("incomplete pair history or pool")
    matrix = np.zeros((14,length),dtype=np.int16)
    for k,row in enumerate(prefix[-length:]):
        values = set(old.nums(row["本数字"]))
        if (row["回別"] != f"第{len(prefix)-length+k+1}回" or len(values) != 7
                or not values <= set(range(1,38))):
            raise ValueError("invalid pair history")
        matrix[:,k] = [v in values for v in pool]
    a = prior.LEFT @ matrix
    b = matrix.sum(axis=0,dtype=np.int16)-a
    return (a*(a-1)+b*(b-1))//2


def choose(space, points):
    tied = np.flatnonzero(points == points.max())
    # flatnonzero is increasing, so the last tie follows canonical split ID.
    idx = int(tied[np.argmin(space["moved"][tied])])
    base = space["base"]
    tickets = prior.partition(space,idx)
    edits = tuple(len(set(t)-set(r)) for t,r in zip(tickets,base["original"],strict=True))
    plan = dict(base,tickets=tickets,edits=edits)
    detail = dict(split=idx+1,score=int(points[idx]),tied=len(tied),moved=int(space["moved"][idx]))
    return plan,detail


def plans(parents, order, prefix, *, sensitivity=False):
    """Score each split using only completed main-number sets. Never read a target."""
    previous, spaces = prior.plans(parents,order,prefix)
    result = {k:previous[k] for k in BASELINES}
    removed, details = {}, {}
    through = len(prefix)
    for q in RATIOS:
        space = spaces[q]
        if space is not None:
            matrix = contributions(space["pool"],prefix)
        for w in WINDOWS:
            arm = f"w{w}_{q}"
            if space is None:
                result[arm] = previous["alternate_"+q]
                removed[arm] = result[arm]
                continue
            scores = matrix[:,-w:].sum(axis=1,dtype=np.int32)
            chosen,meta = choose(space,scores)
            result[arm] = chosen
            if w == 104 and (chosen != previous["joint_"+q]
                             or not np.array_equal(scores,space["past"]+space["recent"])):
                raise ValueError("stage 15 joint drift")
            inside = through-w < OMIT <= through
            if sensitivity and inside:
                adjusted = scores - matrix[:,OMIT-through-1] + matrix[:,-w-1]
                alternative,after = choose(space,adjusted)
            else:
                alternative,after = chosen,meta
            removed[arm] = alternative
            details[arm] = dict(draw=through+1,ratio=q,window=w,through=through,start=through-w+1,
                                includes_307=int(inside),**meta,
                                omitted_split=after["split"],omitted_score=after["score"],
                                omitted_tied=after["tied"])
    if tuple(result) != ARMS:
        raise ValueError("arm order")
    return result, (result | removed if sensitivity else None), details


def grade(layouts, actual, parents):
    if tuple(layouts) != ARMS:
        raise ValueError("incomplete layouts")
    result = {}
    for k,p in layouts.items():
        base = layouts[prior.reference(k)]
        result[k] = dict(**old.score(p,actual,parents),
                         eligible=int(prior.third.third(base) and base["edits"].count(0)==3),
                         moved=prior.third.distance(p,base),changed=int(p["tickets"]!=base["tickets"]))
    return result


def replay(frames, rows):
    if not frames or len(frames) != len(rows)-START+1:
        raise ValueError("incomplete history")
    normal, adjusted, trace = [], [], []
    for d,f in enumerate(frames,START):
        if f["draw"] != d:
            raise ValueError("target index mismatch")
        layouts, removed, details = plans(f["parents"],f["order"],rows[:d-1],sensitivity=True)
        actual = rows[d-1]
        if actual["回別"] != f"第{d}回" or actual["抽せん日"] != f["date"]:
            raise ValueError("target date mismatch")
        scored = grade(layouts,actual,f["parents"])
        regular = {k:dict(draw=d,date=f["date"],arm=k,**v) for k,v in scored.items()}
        normal.append(regular)
        trace.extend(details.values())
        if d != OMIT:
            alt = regular.copy()
            for k,p in removed.items():
                if p is layouts[k] or p == layouts[k]:
                    continue
                base = removed[prior.reference(k)]
                alt[k] = dict(draw=d,date=f["date"],arm=k,**old.score(p,actual,f["parents"]),
                              eligible=1,moved=prior.third.distance(p,base),
                              changed=int(p["tickets"]!=base["tickets"]))
            adjusted.append(alt)
    return normal, adjusted, trace


def totals(seq):
    if not seq:
        raise ValueError("no scored draws")
    fields = (*METRICS,"eligible","changed","moved","winning_tickets")
    t = {k:sum(r[k] for r in seq) for k in fields}
    return dict(t,n=len(seq),rates={k:t[k]/len(seq) for k in METRICS},
                grades=dict(Counter(g for r in seq for g in r["ticket_grades"].split("|"))),
                reference_yen=prior.third.dual.total_or_unknown([r["reference_yen"] for r in seq]))


def compare(left,right,*,test=False):
    if not left or any(x["draw"] != y["draw"] for x,y in zip(left,right,strict=True)):
        raise ValueError("misaligned comparison")
    out = {}
    for k in METRICS:
        gains = [x["draw"] for x,y in zip(left,right) if x[k]>y[k]]
        losses = [x["draw"] for x,y in zip(left,right) if x[k]<y[k]]
        a,b = len(gains),len(losses)
        record = dict(gained=a,lost=b,delta=a-b,gain_draws=gains,loss_draws=losses)
        if test:
            p = min(1., 2*sum(comb(a+b,i) for i in range(min(a,b)+1))/(1 << (a+b)))
            record.update(paired_p=p,adjusted=min(1.,p*TESTS))
        out[k] = record
    amounts = [(r["reference_yen"],v["reference_yen"]) for r,v in zip(left,right)]
    if any(None in pair for pair in amounts):
        out.update(delta_yen=None,drop_best=None,drop_worst=None,largest_gain_draws=None)
    else:
        d = [a-b for a,b in amounts]
        high = max(d)
        out.update(delta_yen=sum(d),drop_best=sum(d)-high,drop_worst=sum(d)-min(d),
                   largest_gain_draws=[r["draw"] for r,x in zip(left,d) if high>0 and x==high])
    out["different"] = sum(x["tickets"] != y["tickets"] for x,y in zip(left,right))
    return out


def summary(rows,*,test=False):
    if not rows or any(set(r)!=set(ARMS) for r in rows):
        raise ValueError("empty or incomplete results")
    report = {}
    for k in ARMS:
        seq = [r[k] for r in rows]
        t = totals(seq)
        if k not in BASELINES:
            t["vs_alternate"] = compare(seq,[r[prior.reference(k)] for r in rows],test=test)
        report[k]=t
    return report


def winner(training,q):
    """Only the immediately preceding block may be supplied."""
    if not training:
        raise ValueError("empty training block")
    def key(w):
        seq = [r[f"w{w}_{q}"] for r in training]
        return tuple(-sum(r[k] for r in seq) for k in ("main_ge5","main_ge4","any_prize"))+(abs(w-104),w)
    return min(WINDOWS,key=key)


def block_audit(rows,q):
    chunks = [[r for r in rows if lo<=r[PRIMARY]["draw"]<lo+BLOCK] for lo in range(START,END+1,BLOCK)]
    sequences = {k:[] for k in ("lagged","fixed104","alternate","retrospective")}
    folds = []
    for prev,current in zip(chunks,chunks[1:]):
        chosen = winner(prev,q)
        # Diagnostic only. This choice is made after the evaluated block.
        hindsight = winner(current,q)
        keys = dict(lagged=f"w{chosen}_{q}",fixed104=f"w104_{q}",alternate="alternate_"+q,
                    retrospective=f"w{hindsight}_{q}")
        if prev[-1][PRIMARY]["draw"] >= current[0][PRIMARY]["draw"]:
            raise ValueError("overlapping blocks")
        fold = dict(train_start=prev[0][PRIMARY]["draw"],train_end=prev[-1][PRIMARY]["draw"],
                    training_n=len(prev),start=current[0][PRIMARY]["draw"],end=current[-1][PRIMARY]["draw"],
                    selected=chosen,after_result=hindsight)
        for label,k in keys.items():
            seq = [r[k] for r in current]
            sequences[label].extend(seq)
            fold[label] = totals(seq)
        folds.append(fold)
    return dict(folds=folds,totals={k:totals(v) for k,v in sequences.items()},
                vs_fixed104=compare(sequences["lagged"],sequences["fixed104"]),
                vs_alternate=compare(sequences["lagged"],sequences["alternate"]))


def summarize(normal,adjusted,trace,sha):
    protocol()
    expected = list(range(START, END+1))
    for data,indices in ((normal,expected),(adjusted,[d for d in expected if d!=OMIT])):
        if len(data)!=len(indices) or any(r[a]["draw"]!=i for r,i in zip(data,indices) for a in ARMS):
            raise ValueError("incomplete historical study")
    no307 = [r for r in normal if r[PRIMARY]["draw"]!=OMIT]
    windows = dict(all=normal,without307=no307,retrain307=adjusted,first_half=normal[:240],second_half=normal[240:])
    windows.update({f"quarter{i+1}":normal[i*BLOCK:(i+1)*BLOCK] for i in range(4)})
    windows.update({f"last_{i}":normal[-i:] for i in (104,52,26)})
    sections={}
    for key,rows in windows.items():
        first,last=rows[0][PRIMARY],rows[-1][PRIMARY]
        sections[key]=dict(first=first["draw"],last=last["draw"],start=first["date"],end=last["date"],
                           n=len(rows),totals=summary(rows,test=key=="all"))
    audits,stability,overlap={},{},{}
    for q in RATIOS:
        full = block_audit(normal,q)
        audits[q] = dict(full=full,without307=block_audit(no307,q),
                         did_not_beat_fixed104=full["vs_fixed104"]["main_ge5"]["delta"]<=0)
        overlap[q]={}
        for k in ("main_ge5","main_ge6"):
            events = {r[PRIMARY]["draw"]:[w for w in WINDOWS if r[f"w{w}_{q}"][k]] for r in normal}
            overlap[q][k] = [dict(draw=d,windows=v) for d,v in events.items() if v]
        for w in WINDOWS:
            a=f"w{w}_{q}"
            def diff(name):
                return sections[name]["totals"][a]["vs_alternate"]["main_ge5"]["delta"]
            change = diff("all")
            stability[a] = dict(gain_erased_by_307=change>0 and diff("without307")<=0,
                                single_draw_fragile=change==1,
                                gain_not_in_later_half=change>0 and diff("second_half")<=0,
                                after_training_omission=compare([r[a] for r in adjusted],[r[a] for r in no307]),
                                eligible_inside=sum(x["includes_307"] for x in trace if x["ratio"]==q and x["window"]==w))
    return dict(version=VERSION,primary=PRIMARY,reference=REFERENCE,source_sha256=sha,comparisons=TESTS,
                tested_metrics=METRICS,protocol_sha256=SPEC_HASH,sections=sections,block_audit=audits,
                sensitivity=stability,overlap=overlap,research_only=True,production_promotion=False)


def check_previous(folder, inputs, results):
    with (folder/"inputs.csv").open(encoding="utf-8-sig",newline="") as f:
        for a,b in zip(inputs,csv.DictReader(f),strict=True):
            if {k:str(v) for k,v in a.items()} != b:
                raise ValueError("stage 15 inputs differ")
    with (folder/"layouts.csv").open(encoding="utf-8-sig",newline="") as f:
        reader = (row for row in csv.DictReader(f) if row["arm"] in CONTROLS.values())
        for result in results:
            for key in (a for a in prior.ARMS if a in CONTROLS.values()):
                ours = next(name for name,other in CONTROLS.items() if other==key)
                x = dict(result[ours],arm=key)
                if next(reader,None) != {k:str(v if v is not None else "") for k,v in x.items()}:
                    raise ValueError("stage 15 scoring or tickets changed")
        if next(reader,None) is not None:
            raise ValueError("unexpected stage 15 data")


def save(frames, rows, sha, folder, check=None):
    normal, adjusted, trace = replay(frames,rows)
    report = summarize(normal,adjusted,trace,sha)
    inputs = [dict(draw=f["draw"],date=f["date"],through=f["draw"]-1,order=" ".join(map(str,f["order"])),
                   **{code:old.pack(f["parents"][code]) for code in "CS"}) for f in frames]
    if check is not None:
        check_previous(check,inputs,normal)
    folder.mkdir(parents=True,exist_ok=False)
    old.timing.write_table(folder/"inputs.csv",inputs)
    old.timing.write_table(folder/"windows.csv",trace)
    for name,records in (("layouts",normal),("omit_pair_history",adjusted)):
        old.timing.write_table(folder/(name+".csv"),[r[a] for r in records for a in ARMS])
    (folder/"summary.json").write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+"\n",
                                      encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir",type=Path,required=True)
    parser.add_argument("--check-stage15",type=Path)
    parser.add_argument("--verify-production",action="store_true")
    args = parser.parse_args()
    rows,sha = SOURCE()
    if len(rows)<END:
        raise ValueError("insufficient history")
    rows = rows[:END]
    frames = old.rebuild(rows,check=args.verify_production)[old.timing.WINDOW:]
    if SOURCE()[1]!=sha:
        raise ValueError("source changed")
    report=save(frames,rows,sha,args.out_dir,args.check_stage15)
    print(json.dumps(report["sections"]["all"]["totals"][PRIMARY],ensure_ascii=False,allow_nan=False))


if __name__=="__main__":
    main()
