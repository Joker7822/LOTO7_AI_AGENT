"""Stage 15. Enumerate unordered 7+7 partitions of two tickets, keeping three fixed."""
import argparse
from collections import Counter
import csv
from hashlib import sha256
from itertools import combinations
import json
from math import comb, fsum, prod
from pathlib import Path

import numpy as np

from research import refill_replay as refill

old, third = refill.old, refill.third
FIRST, LAST, START = refill.FIRST, refill.LAST, refill.START
SOURCE, RATIOS, METRICS = refill.SOURCE, refill.RATIOS, refill.METRICS
SPEC = Path(__file__).with_name("repartition_protocol.json")
SPEC_HASH = "d288ee8c240d65afb0a25e377f89a48d11385e8fbae8a7e57f6de75e514bf583"
VERSION = "full-fourteen-v1"
PRIMARY, REFERENCE = "stable_c3s2", "alternate_c3s2"
RULES = ("stable", "joint", "top", "weave", "even")
BASES = ("third", "alternate", "balance")
CONTROLS = ("current", "spread", *(r+"_"+q for q in RATIOS for r in BASES))
ARMS = (*CONTROLS[:2], *(r+"_"+q for q in RATIOS for r in (*BASES, *RULES)))
TESTS = len(RULES)*len(RATIOS)*len(METRICS)
WINDOW, COUNT = 104, comb(13, 6)
# One unoriented half always contains the smallest number. The other is its complement.
INDEX = np.array([(0, *c) for c in combinations(range(1, 14), 6)], dtype=np.int16)
LEFT = np.zeros((COUNT, 14), dtype=np.int16)
LEFT[np.arange(COUNT)[:, None], INDEX] = 1
INDEX.setflags(write=False)
LEFT.setflags(write=False)


def protocol():
    raw = SPEC.read_bytes()
    if sha256(raw).hexdigest() != SPEC_HASH:
        raise ValueError("repartition protocol drift")
    return json.loads(raw)


def reference(arm):
    return "alternate_"+arm.split("_")[1] if "_" in arm else arm


def pair_support(pool, prefix):
    """Count pairs within both sides via sum choose(hits, 2), by 52-draw block."""
    if len(prefix) < WINDOW:
        raise ValueError("incomplete history")
    matrix = np.zeros((14, WINDOW), dtype=np.int16)
    for k,row in enumerate(prefix[-WINDOW:]):
        hits = set(old.nums(row["本数字"]))
        if row["回別"] != f"第{len(prefix)-WINDOW+k+1}回" or len(hits) != 7 or not hits <= set(range(1,38)):
            raise ValueError("invalid preceding draws")
        matrix[:,k] = [n in hits for n in pool]
    a = LEFT @ matrix
    b = matrix.sum(axis=0, dtype=np.int16)-a
    support = (a*(a-1)+b*(b-1))//2
    return support.reshape(COUNT, 2, WINDOW//2).sum(axis=2, dtype=np.int32).T


def space(base, order, prefix):
    """No target result or payout is accepted. Label the two halves by minimum movement."""
    if sorted(order) != list(range(1,38)):
        raise ValueError("invalid ranks")
    ts = base["tickets"]
    old.validate_portfolio(ts)
    edits = tuple(len(set(t)-set(r)) for t,r in zip(ts,base["original"],strict=True))
    if edits != base["edits"]:
        raise ValueError("wrong edit counts")
    if edits.count(0) != 3 or not third.third(base):
        return None
    i,j = [k for k,v in enumerate(edits) if v]
    pool = tuple(sorted(ts[i]+ts[j]))
    overlap = LEFT @ np.array([x in ts[i] for x in pool],dtype=np.int16)
    moved = 2*np.minimum(overlap, 7-overlap)
    masks = np.where((overlap < 4)[:,None],1-LEFT,LEFT).astype(bool)
    rank = {n:k for k,n in enumerate(order,1)}
    ranks = np.array([rank[x] for x in pool],dtype=np.int16)
    gap = np.abs(2*(LEFT @ ranks)-ranks.sum(dtype=np.int16))
    past, recent = pair_support(pool, prefix)
    ids = np.arange(COUNT)

    def best(*costs):
        return int(np.lexsort((ids, moved, *reversed(costs)))[0])

    def exact(indices):
        target = np.zeros(14,dtype=np.int16)
        target[indices] = 1
        if not target[0]:
            target = 1-target
        return int(np.flatnonzero((LEFT == target).all(axis=1)).item())

    ranked = ranks.argsort()
    joint = past+recent
    picks = dict(alternate=best(moved), stable=best(-np.minimum(past,recent),-joint),
                 joint=best(-joint), top=exact(ranked[:7]), weave=exact(ranked[::2]), even=best(gap))
    if moved[picks["alternate"]] != 0 or np.count_nonzero(moved == 0) != 1:
        raise ValueError("missing or duplicated stage 14 control")
    return dict(base=base, i=i, j=j, pool=pool, masks=masks, moved=moved, gap=gap,
                past=past, recent=recent, picks=picks)


def partition(s, index):
    if not 0 <= index < COUNT:
        raise ValueError("invalid split")
    halves = [[], []]
    for n,left in zip(s["pool"],s["masks"][index],strict=True):
        halves[0 if left else 1].append(n)
    tickets = list(s["base"]["tickets"])
    tickets[s["i"]],tickets[s["j"]] = map(tuple,halves)
    return tuple(tickets)


def plans(parents, order, prefix):
    control, _ = refill.plans(parents, order, prefix)
    result = {a:control[a] for a in CONTROLS}
    spaces = {}
    for q in RATIOS:
        base = control["alternate_"+q]
        s = spaces[q] = space(base, order, prefix)
        for rule in RULES:
            arm = rule+"_"+q
            if s is None:
                result[arm] = base
                continue
            tickets = partition(s,s["picks"][rule])
            old.validate_portfolio(tickets)
            edits = tuple(len(set(t)-set(r)) for t,r in zip(tickets,base["original"],strict=True))
            result[arm] = dict(base, tickets=tickets, edits=edits)
    return {k:result[k] for k in ARMS}, spaces


def grade(layouts, actual, parents):
    if tuple(layouts) != ARMS:
        raise ValueError("incomplete strategies")
    scores = {}
    for arm,p in layouts.items():
        base = layouts[reference(arm)]
        scores[arm] = dict(**old.score(p,actual,parents), eligible=int(third.third(base)
                           and base["edits"].count(0) == 3), moved=third.distance(p,base),
                           changed=int(p["tickets"] != base["tickets"]))
    return scores


FIELDS = ("draw","ratio","split","ticket_a","ticket_b","moved","first52","last52","rank_gap",
          "selected","a_hits","b_hits","ticket_grades","any_prize","main_ge4","main_ge5",
          "main_ge6","winning_tickets","reference_yen")


def exhaust(s, q, draw, actual, scores, writer=None):
    """Outcome-dependent diagnostic only. Picks are finalized before this pass."""
    x,y = s["i"],s["j"]
    hits = set(old.nums(actual["本数字"]))
    selected = {}
    for rule,index in s["picks"].items():
        selected.setdefault(index,[]).append(rule)
    hist = {k:0 for k in (*METRICS,"main_ge6")}
    prizes = []
    best = 0
    for z in range(COUNT):
        tickets = partition(s,z)
        a,b = tickets[x],tickets[y]
        na,nb = len(hits.intersection(a)),len(hits.intersection(b))
        best = max(best,na,nb)
        result = old.evaluate(tickets,actual)
        result["main_ge6"] = int(result["best_grade"] in ("1等","2等","3等"))
        for rule in selected.get(z,()):
            score = scores[rule+"_"+q]
            if score["tickets"] != old.pack(tickets) or any(score[k] != v for k,v in result.items()):
                raise ValueError("selected split mismatch")
        for k in hist:
            hist[k] += result[k]
        prizes.append(result["reference_yen"])
        if writer is not None:
            writer.writerow((draw,q,z+1," ".join(map(str,a))," ".join(map(str,b)),s["moved"][z],
                             s["past"][z],s["recent"][z],s["gap"][z]," ".join(selected.get(z,())),
                             na,nb,*(result[k] for k in FIELDS[12:])))
    amounts = None if None in prizes else dict(low=min(prizes),high=max(prizes),mean=fsum(prizes)/COUNT)
    return dict(draw=draw,ratio=q,options=COUNT,a=x+1,b=y+1,pool=list(s["pool"]),
                combined=len(hits.intersection(s["pool"])),max_one=best,
                selected={k:v+1 for k,v in s["picks"].items()},counts=hist,yen=amounts)


def replay(frames, rows, writer=None):
    if not frames or len(frames) != len(rows)-START+1:
        raise ValueError("incomplete history")
    results, diagnostics = [], []
    for d,f in enumerate(frames,START):
        if f["draw"] != d:
            raise ValueError("wrong target")
        layouts, spaces = plans(f["parents"],f["order"],rows[:d-1])
        actual = rows[d-1]
        if actual["回別"] != f"第{d}回" or actual["抽せん日"] != f["date"]:
            raise ValueError("target date mismatch")
        scores = grade(layouts,actual,f["parents"])
        results.append({a:dict(draw=d,date=f["date"],arm=a,**v) for a,v in scores.items()})
        for q,s in spaces.items():
            if s is not None:
                diagnostics.append(exhaust(s,q,d,actual,scores,writer))
    return results,diagnostics


def summary(results):
    if not results or any(set(r) != set(ARMS) for r in results):
        raise ValueError("incomplete scores")
    totals = {}
    for arm in ARMS:
        seq = [r[arm] for r in results]
        fields = (*METRICS, "main_ge6", "winning_tickets", "eligible", "changed", "moved")
        t = {k:sum(s[k] for s in seq) for k in fields}
        t.update(n=len(seq), rates={k:t[k]/len(seq) for k in METRICS},
                 grades=dict(Counter(g for s in seq for g in s["ticket_grades"].split("|"))),
                 reference_yen=third.dual.total_or_unknown([s["reference_yen"] for s in seq]))
        if arm not in CONTROLS:
            v = third.compare(seq, [r[reference(arm)] for r in results])
            for k in METRICS:
                v[k]["adjusted"] = min(1., TESTS*v[k]["paired_p"])
            t["vs_alternate"] = v
        totals[arm] = t
    return totals


def bounds(results, diagnostics, q):
    items = [x for x in diagnostics if x["ratio"] == q]
    groups = {x["draw"]:x for x in items}
    ref = [r["alternate_"+q] for r in results]
    if (len(groups) != len(items) or set(groups) != {x["draw"] for x in ref if x["eligible"]}
            or any(x["options"] != COUNT for x in items)):
        raise ValueError("missing or duplicate eligible draw")
    report = dict(eligible=len(items),splits=COUNT*len(items))
    for k in (*METRICS,"main_ge6"):
        freqs = [groups[r["draw"]]["counts"][k] if r["eligible"] else COUNT*r[k] for r in ref]
        if any(not 0 <= v <= COUNT for v in freqs):
            raise ValueError("invalid counts")
        plus = [r["draw"] for r,v in zip(ref,freqs) if not r[k] and v]
        minus = [r["draw"] for r,v in zip(ref,freqs) if r[k] and v < COUNT]
        report[k] = dict(low=freqs.count(COUNT), high=sum(v>0 for v in freqs), uniform=sum(freqs)/COUNT,
                         can_gain=plus,can_lose=minus,
                         any_gain_probability=1-prod(1-v/COUNT for r,v in zip(ref,freqs) if not r[k]))
    fixed = [r["reference_yen"] for r in ref if not r["eligible"]]
    report["yen"] = None
    if None not in fixed and all(x["yen"] is not None for x in items):
        report["yen"] = {k:sum(fixed)+fsum(x["yen"][k] for x in items) for k in ("low","high","mean")}
    return report


def summarize(results, diagnostics, sha):
    n = len(results)
    if n < 4 or any(r[a]["draw"] != i for i,r in enumerate(results,START) for a in ARMS):
        raise ValueError("non-contiguous results")
    windows = dict(all=(0,n), first_half=(0,n//2), second_half=(n//2,n))
    windows.update({f"quarter{i+1}":(i*n//4,(i+1)*n//4) for i in range(4)})
    windows.update({f"last_{j}":(n-j,n) for j in (104,52,26) if j <= n})
    sections = {}
    for name,(i,j) in windows.items():
        first,last = results[i][PRIMARY], results[j-1][PRIMARY]
        sections[name] = dict(first=first["draw"],last=last["draw"],start=first["date"],end=last["date"],
                              n=j-i,totals=summary(results[i:j]))
    spec = protocol()
    limits = {q:bounds(results,diagnostics,q) for q in RATIOS}
    if [START, START+n-1] == spec["history"]:
        for q in RATIOS:
            if any(limits[q][k] != v for k,v in spec["expected"][q].items()):
                raise ValueError("historical split counts drifted")
    return dict(version=VERSION,primary=PRIMARY,reference=REFERENCE,source_sha256=sha,
                comparisons=TESTS,tested_metrics=METRICS,protocol_sha256=SPEC_HASH,bounds=limits,
                research_only=True,production_promotion=False,sections=sections)


def check_previous(folder, inputs, results):
    with (folder/"inputs.csv").open(encoding="utf-8-sig",newline="") as f:
        for curr,row in zip(inputs,csv.DictReader(f),strict=True):
            if {k:str(v) for k,v in curr.items()} != row:
                raise ValueError("stage 14 inputs differ")
    with (folder/"layouts.csv").open(encoding="utf-8-sig",newline="") as f:
        prev = (r for r in csv.DictReader(f) if r["arm"] in CONTROLS)
        for curr,row in zip((r[a] for r in results for a in CONTROLS),prev,strict=True):
            if any(row[k] != str(v if v is not None else "") for k,v in curr.items()
                   if k not in {"changed","moved"}):
                raise ValueError("stage 14 control mismatch")


def save(frames, rows, sha, folder, check=None):
    protocol()
    folder.mkdir(parents=True,exist_ok=False)
    with (folder/"splits.csv").open("x",encoding="utf-8-sig",newline="") as f:
        writer = csv.writer(f)
        writer.writerow(FIELDS)
        results, diagnostics = replay(frames,rows,writer)
    report = summarize(results,diagnostics,sha)
    inputs = [dict(draw=f["draw"],date=f["date"],through=f["draw"]-1,order=" ".join(map(str,f["order"])),
                   **{code:old.pack(f["parents"][code]) for code in "CS"}) for f in frames]
    if check is not None:
        check_previous(check,inputs,results)
    old.timing.write_table(folder/"inputs.csv",inputs)
    old.timing.write_table(folder/"layouts.csv",[r[a] for r in results for a in ARMS])
    for filename,data in (("summary.json",report),("diagnostics.json",diagnostics)):
        (folder/filename).write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+"\n",
                                     encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--check-stage14", type=Path)
    parser.add_argument("--verify-production", action="store_true")
    args = parser.parse_args()
    rows,sha = SOURCE()
    frames = old.rebuild(rows,check=args.verify_production)[old.timing.WINDOW:]
    if SOURCE()[1] != sha:
        raise ValueError("draw history changed")
    report = save(frames,rows,sha,args.out_dir,args.check_stage14)
    print(json.dumps(report["sections"]["all"]["totals"][PRIMARY],ensure_ascii=False,allow_nan=False))


if __name__ == "__main__":
    main()
