"""Research-only assignment of five disjoint tickets to three historical objectives."""
import argparse
from collections import Counter
import csv
from itertools import combinations, product
import json
from math import comb
from pathlib import Path

import numpy as np

from balanced_uniform_portfolio import validate_portfolio
from production_pair_ridge import WARMUP, pair_plans, next_pair
from production_roi_cash35_v2 import training_arrays_from_canonical_rows
from research import role_mix_replay as prior

VERSION = "disjoint-role-budget-v1"
PRIMARY = "adaptive"
DEFAULT = "r221"
CONTROLS = ("fixed", "blend", "guard2")
WINDOW, HALF, CAP = 104, 52, 10_000
LETTERS = "WMH"
ASSIGNMENTS = np.array(list(product(range(3), repeat=5)), dtype=np.int64)
COUNTS = [tuple(map(int, np.bincount(r, minlength=3))) for r in ASSIGNMENTS]
SPLITS = {"r"+"".join(map(str,c)): np.array([i for i, v in enumerate(COUNTS) if v == c])
          for c in sorted(set(COUNTS), reverse=True)}
ARMS = (*CONTROLS, *SPLITS, PRIMARY)
EDGES = list(combinations(range(5), 2))
PAIRS = [(i,j) for i,j in combinations(range(10),2)
         if not set(EDGES[i]).intersection(EDGES[j])]
MATCHES = [()] + [(i,) for i in range(10)] + PAIRS
LEFT = np.array([i for i,j in EDGES])
RIGHT = np.array([j for i,j in EDGES])
POSITIONS = np.arange(5)
OBJECTIVES = ("any_prize", "mid", "high")
METRICS = (*OBJECTIVES, "main_ge4", "main_ge5", "six_only", "miss_three")
FIRST, LAST = 709, 734


def doubled_rank(code):
    """Twice the zero-based midrank within one objective. Equal evidence gets equal credit."""
    _, index, sizes = np.unique(code, return_inverse=True, return_counts=True)
    return (2*np.cumsum(sizes)-sizes-1)[index]


def evidence(base, main, bonus):
    """Score all 5 originals and 980 one-ticket replacements on 104 prior draws."""
    validate_portfolio(base)
    if main.shape != bonus.shape or main.shape != (WINDOW,37):
        raise ValueError("expected 104 earlier draws")
    x = np.array(base, dtype=int)-1
    left = np.repeat(x[LEFT],7,axis=1)
    right = np.tile(x[RIGHT],(1,7))
    def matches(field):
        h = field[:, x].sum(axis=2).T
        difference = field[:,right].transpose(1,2,0).astype(int)-field[:,left].transpose(1,2,0)
        return np.concatenate((h, (h[LEFT,None,:]+difference).reshape(-1,WINDOW),
                              (h[RIGHT,None,:]-difference).reshape(-1,WINDOW)))
    h, b = matches(main), matches(bonus)
    # A mid objective counts just grades 4/5, a high objective just grades 1/2/3.
    events = [prior.old.win(h,b), (h==4)|(h==5), h>=6]
    values = []
    for event in events:
        halves = event.reshape(len(h),2,HALF).sum(axis=2)
        values.append(doubled_rank(halves.sum(axis=1)*(HALF+1)+halves.min(axis=1)))
    return np.stack(values,axis=1), int(np.count_nonzero(events[-1].any(axis=1)))


def solve(scores):
    """Maximize additive ranks exactly. Within a disjoint matching each pair is independent."""
    if scores.shape != (985,3):
        raise ValueError("ticket objective dimensions")
    initial = scores[:5]
    a, b = scores[5:].reshape(2,10,49,3)
    # edge, replacement, role in the left slot, role in the right slot
    pairs = a[:,:,:,None]+b[:,:,None,:]
    moves = pairs.argmax(axis=1)
    gain = pairs.max(axis=1)-initial[LEFT,:,None]-initial[RIGHT,None,:]
    worth = initial[POSITIONS,ASSIGNMENTS].sum(axis=1)
    delta = gain[np.arange(10), ASSIGNMENTS[:,LEFT], ASSIGNMENTS[:,RIGHT]]
    choices = [np.zeros_like(worth), *delta.T, *(delta[:,i]+delta[:,j] for i,j in PAIRS)]
    sums = np.stack(choices,axis=0)+worth[None,:]
    result = {}
    for code, indices in SPLITS.items():
        # Prefer fewer exchanges, then first matching, then lexicographic assignment.
        subset = sums[:,indices]
        m, r = np.unravel_index(subset.argmax(), subset.shape)
        assignment = ASSIGNMENTS[indices[r]]
        edits = []
        for edge in MATCHES[m]:
            i,j = EDGES[edge]
            opt = int(moves[edge, assignment[i],assignment[j]])
            edits.append((i, opt//7, j, opt%7))
        result[code] = ("".join(LETTERS[x] for x in assignment), edits, int(subset[m,r]))
    return result


def allocate(base, main, bonus):
    scores, high_count = evidence(base,main,bonus)
    out = {}
    for name, (roles, edits, score) in solve(scores).items():
        tickets, moves = list(map(list,base)), []
        for i,k,j,l in edits:
            left,right = tickets[i][k],tickets[j][l]
            moves.append([left,right])
            tickets[i][k],tickets[j][l] = right,left
        group = [tuple(sorted(t)) for t in tickets]
        validate_portfolio(group)
        if set().union(*base) != set().union(*group):
            raise ValueError("number pool changed")
        out[name] = (group,roles,moves,score)
    return out, high_count


def select(past):
    """Pick a split from already completed next-draw comparisons, without cash rewards."""
    if len(past) < WINDOW:
        return DEFAULT
    history = past[-WINDOW:]
    base = [r["fixed"][0] for r in history]
    def key(name):
        wins = [r[name][0]-v for r,v in zip(history, base, strict=True)]
        halves = sum(wins[:HALF]),sum(wins[HALF:])
        middle = sum(r[name][1] for r in history)
        high = sum(r[name][2] for r in history)
        distance = sum(abs(int(a)-int(b)) for a,b in zip(name[1:],DEFAULT[1:],strict=True))
        return min(halves), sum(halves), middle, high, -distance
    return max(SPLITS,key=key)


def decide(prefix, main, bonus, payouts, pair, past):
    existing = prior.decide(prefix,main,bonus,payouts,pair)
    base = existing["fixed"][0]
    out = {k:(existing[k][0],"",existing[k][1],None) for k in CONTROLS}
    options, high_count = allocate(base,main[-WINDOW:],bonus[-WINDOW:])
    selected = select(past)
    out.update(options)
    out[PRIMARY] = options[selected]
    return out, selected, high_count


def grade(tickets,row):
    values = prior.grade(tickets,row)
    values.update(mid=int(values["best_grade"] in ("4等","5等")),
                  high=int(values["best_grade"] in ("1等","2等","3等")))
    return values


def scored_history(scored):
    return {name:tuple(scored[name][k] for k in OBJECTIVES) for name in ("fixed",*SPLITS)}


def replay(rows, *, tail_only=False):
    if len(rows) <= WARMUP:
        raise ValueError("not enough completed draws")
    main, bonus, payouts = training_arrays_from_canonical_rows(rows)
    data, past = [], []
    for i,_,pair,_ in pair_plans(main,bonus):
        if tail_only and i < len(rows)-WINDOW:
            continue
        out, chosen, n_high = decide(rows[:i],main[:i],bonus[:i],payouts[:i],pair,past)
        scores = {}
        for name,(tickets,roles,moves,score) in out.items():
            r = grade(tickets,rows[i])
            scores[name] = r
            if not tail_only:
                item = dict(draw=i+1,date=rows[i]["抽せん日"],arm=name,
                            split=chosen if name==PRIMARY else (name if name in SPLITS else ""),
                            roles=roles,training_score=score,high_ticket_count=n_high,
                            selection_ready=int(len(past)>=WINDOW),
                            tickets=prior.old.pack(tickets),path=json.dumps(moves,separators=(",",":")))
                item.update(r)
                data.append(item)
        past.append(scored_history(scores))
    return past if tail_only else data


def forecast(rows):
    history = replay(rows,tail_only=True)
    arrays = training_arrays_from_canonical_rows(rows)
    pair = next_pair(*arrays[:2])[2]
    return decide(rows,*arrays,pair,history)


def verify_previous(data,path):
    with path.open(encoding="utf-8-sig",newline="") as f:
        previous = [r for r in csv.DictReader(f) if r["arm"] in CONTROLS]
    for a,b in zip((r for r in data if r["arm"] in CONTROLS),previous,strict=True):
        for k in ("draw","date","arm","tickets","ticket_grades","reference_yen","excluded_pair"):
            if str(a[k]) != b[k]:
                raise ValueError(f"previous study mismatch at {a['draw']} for {k}")


def check_sequence(data):
    n = len(ARMS)
    if not data or len(data)%n:
        raise ValueError("incomplete replay")
    past = []
    for offset in range(0,len(data),n):
        block = data[offset:offset+n]
        rows = {r["arm"]:r for r in block}
        base = block[0]
        if list(rows) != list(ARMS) or base["draw"] != WARMUP+1+len(past):
            raise ValueError("out-of-order replay")
        for r in block:
            if (r["draw"]!=base["draw"] or r["date"]!=base["date"] or
                    r["excluded_pair"]!=base["excluded_pair"] or
                    r["selection_ready"]!=int(len(past)>=WINDOW)):
                raise ValueError("misaligned comparison")
        name = select(past)
        if rows[PRIMARY] != dict(rows[name],arm=PRIMARY):
            raise ValueError("adaptive selection does not match past")
        past.append(scored_history(rows))


def paired(rows,base):
    joint = list(zip(rows,base,strict=True))
    n = len(rows)
    diff = [x["reference_yen"]-b["reference_yen"] for x,b in joint]
    total = sum(diff)
    stats = dict(distinct_draws=sum(x["tickets"]!=b["tickets"] for x,b in joint),
                 reference_yen=sum(r["reference_yen"] for r in rows),
                 capped_yen=sum(r["capped_yen"] for r in rows),
                 excluding_611_yen=sum(r["reference_yen"] for r in rows if r["draw"]!=611),
                 delta_yen=total,min_delta_excluding_one=total-max(diff),
                 max_delta_excluding_one=total-min(diff),
                 ticket_grades=dict(Counter(g for r in rows for g in r["ticket_grades"].split("|"))))
    for key in METRICS:
        count = sum(r[key] for r in rows)
        up = sum(r[key] > b[key] for r,b in joint)
        down = sum(r[key] < b[key] for r,b in joint)
        stats[key] = dict(count=count,rate=count/n,delta=up-down,gained=up,lost=down)
    return stats


def summarize(data):
    n = len(ARMS)
    grouped = {a:data[j::n] for j,a in enumerate(ARMS)}
    base = grouped["fixed"]
    result = dict(first=base[0]["draw"],last=base[-1]["draw"],start=base[0]["date"],end=base[-1]["date"],
                  n=len(base),no_high_training_signal=sum(r["high_ticket_count"]==0 for r in base),
                  selected=dict(Counter(r["split"] for r in grouped[PRIMARY])),
                  totals={a:paired(rows,base) for a,rows in grouped.items()},
                  adaptive_vs_blend=paired(grouped[PRIMARY],grouped["blend"]))
    best = max(result["totals"][a]["any_prize"]["count"] for a in SPLITS)
    result["retrospective_leaders"] = [a for a in SPLITS if result["totals"][a]["any_prize"]["count"]==best]
    result["fair_tail"] = prior.upper.upper_tail(best,len(base),prior.upper.fair_win_rate())
    result["adjusted_21"] = min(1.,len(SPLITS)*result["fair_tail"])
    return result


def report(data,sha):
    check_sequence(data)
    size = len(ARMS)
    n = len(data)//size
    sections = {"all":summarize(data)}
    if n>WINDOW:
        sections["initial"] = summarize(data[:WINDOW*size])
        sections["active"] = summarize(data[WINDOW*size:])
        if n-WINDOW >= 4:
            cuts = [(WINDOW+(n-WINDOW)*j//4)*size for j in range(5)]
            for j in range(4):
                sections[f"active_q{j+1}"] = summarize(data[cuts[j]:cuts[j+1]])
    for length in (26,52,104):
        if n>=length:
            sections[f"last_{length}"] = summarize(data[-length*size:])
    p = 5*(comb(7,6)*comb(30,1)+1)/comb(37,7)
    return dict(version=VERSION,primary=PRIMARY,warmup_split=DEFAULT,source_sha256=sha,
                historical_only=True,production_promotion=False,future_observations=0,
                splits=list(SPLITS),assignments=len(ASSIGNMENTS),ticket_count=985,
                layout_count=sum(49**len(m) for m in MATCHES),cap_yen=CAP,
                fair_any=prior.upper.fair_win_rate(),fair_high=p,
                no_high_in_26=(1-p)**26,no_high_in_history=(1-p)**n,sections=sections)


def save(data,sha,folder):
    summary = report(data,sha)
    folder.mkdir(parents=True,exist_ok=False)
    with (folder/"allocations.csv").open("x",encoding="utf-8-sig",newline="") as f:
        writer = csv.DictWriter(f,fieldnames=list(data[0]))
        writer.writeheader()
        writer.writerows(data)
    (folder/"summary.json").write_text(json.dumps(summary,indent=2,ensure_ascii=False,
                                                 allow_nan=False),encoding="utf-8")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir",required=True,type=Path)
    parser.add_argument("--check-previous",type=Path)
    args = parser.parse_args()
    if args.out_dir.exists():
        raise FileExistsError(args.out_dir)
    rows,sha = prior.old.source()
    data = replay(rows)
    if args.check_previous:
        verify_previous(data,args.check_previous)
    if prior.old.source()[1] != sha:
        raise ValueError("source changed during replay")
    results = save(data,sha,args.out_dir)["sections"]
    for key in ("all","active"):
        if key in results:
            r = results[key]
            print(key,r["n"],"retrospective leaders",r["retrospective_leaders"])
            for name in (*CONTROLS,PRIMARY):
                x = r["totals"][name]
                print(name,*(x[k]["count"] for k in OBJECTIVES),x["reference_yen"])


if __name__=="__main__":
    main()
