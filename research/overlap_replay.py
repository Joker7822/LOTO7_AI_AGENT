"""Replay 5 distinct tickets at different coverage levels, strictly before each draw."""
import argparse
from collections import Counter
import csv
from itertools import permutations
import json
from pathlib import Path

from audit_ledger import grade_ticket, money, nums
from production_pair_ridge import WARMUP, pair_plans, next_pair, fixed_tickets
from production_roi_cash35_v2 import training_arrays_from_canonical_rows
from research import role_mix_replay as previous
from research import overlap_exact as geometry

VERSION = "overlap-replay-v1"
PRIMARY = "any32"
FIRST, LAST = 709,734
# Fixed by exhaustive fair-draw optimization. The tests regenerate and verify each winner.
PATTERNS = {
    "fixed": (), "blend": (),
    "any34": (3,), "any33": (3,5), "any32": (3,5,6),
    "any31": (3,5,6,9), "any30": (3,5,6,9,10), "any29": (3,5,6,9,10,12),
    "any28": (3,5,6,9,10,12,17),
    "multi32": (3,3,3), "multi28": (3,3,3,3,3,3,12),
    "focus32": (15,), "focus28": (15,31),
}
ARMS = tuple(PATTERNS)
PERMS = tuple(permutations(range(5)))
FIELDS = ("any_prize","multi","three_plus","main_ge4","main_ge5","main_ge6","top_two","jackpot")


def validate(tickets):
    if (len(tickets)!=5 or len(set(map(tuple,tickets)))!=5
            or any(len(t)!=7 or tuple(sorted(set(t)))!=tuple(t)
                   or any(type(n) is not int or not 1<=n<=37 for n in t) for t in tickets)):
        raise ValueError("expected five different canonical tickets")


def place(base,order,pattern):
    """Repeat top labels. Maximize retained original seats for the chosen shared labels."""
    validate(base)
    if len(order)!=35 or set(order)!=set().union(*base):
        raise ValueError("ranking and number pool differ")
    room = geometry.singleton_counts(pattern)
    masks = sorted(pattern,key=lambda m:(-m.bit_count(),m))
    shared = [set() for _ in range(5)]
    for label,mask in zip(order[:len(masks)],masks,strict=True):
        for j,b in enumerate(geometry.BITS):
            if mask&b:
                shared[j].add(label)
    original = {label:j for j,ticket in enumerate(base) for label in ticket}
    singles = order[len(masks):geometry.union_size(masks)]
    own = [[n for n in singles if original[n]==j] for j in range(5)]
    keep = [[min(len(own[j]),room[i])+len(shared[i].intersection(base[j]))
             for j in range(5)] for i in range(5)]
    mapping = max(PERMS,key=lambda p:sum(keep[i][j] for i,j in enumerate(p)))
    tickets = [set() for _ in range(5)]
    for i,j in enumerate(mapping):
        tickets[j].update(shared[i])
        tickets[j].update(own[j][:room[i]])
    taken = set.union(*tickets)
    free = iter(n for n in singles if n not in taken)
    for ticket in tickets:
        ticket.update(next(free) for _ in range(7-len(ticket)))
    result = [tuple(sorted(t)) for t in tickets]
    validate(result)
    if set.union(*tickets)!=set(order[:geometry.union_size(pattern)]):
        raise ValueError("coverage error")
    return result


def decide(prefix,main,bonus,payouts,pair):
    if not (len(prefix)==len(main)==len(bonus)==len(payouts)>=WARMUP):
        raise ValueError("unaligned history")
    _,rank,_,meta = previous.subset.resolve_layout_rank(prefix,previous.subset.rank_prefix(main))
    original = previous.candidate_from_canonical_rows(prefix,rank)[0]
    fixed = fixed_tickets(rank,pair,original)[0]
    pool = set().union(*fixed)
    order = [int(n) for n in rank if n in pool]
    donor = previous.old.limited(fixed,main,bonus)["swap2"][0]
    result = {"fixed":fixed,"blend":previous.blend(fixed,donor,main[-104:],bonus[-104:])}
    for arm,pattern in PATTERNS.items():
        if pattern:
            result[arm]=place(fixed,order,pattern)
    return result,order,int(meta["mask"])


def grade(tickets,row):
    validate(tickets)
    main,bonus = nums(row["本数字"]),nums(row["ボーナス数字"])
    record = [grade_ticket(t,main,bonus) for t in tickets]
    grades = [g for _,_,g in record if g!="はずれ"]
    cash = [money(row.get(g+"当選金額","")) for g in grades]
    highest = max(h for h,_,_ in record)
    total = sum(cash) if None not in cash else None
    return dict(any_prize=int(bool(grades)),multi=int(len(grades)>=2),three_plus=int(len(grades)>=3),
                main_ge4=int(highest>=4),main_ge5=int(highest>=5),main_ge6=int(highest>=6),
                top_two=int(any(g in ("1等","2等") for g in grades)),jackpot=int("1等" in grades),
                ticket_grades="|".join(g for _,_,g in record),best_grade=min(grades,default="はずれ"),
                winning_tickets=len(grades),reference_yen=total,
                capped_yen=None if total is None else min(total,10000))


def replay(rows):
    if len(rows)<=WARMUP:
        raise ValueError("not enough draws")
    main,bonus,payouts = training_arrays_from_canonical_rows(rows)
    data = []
    for i,_,pair,_ in pair_plans(main,bonus):
        portfolios,order,mask = decide(rows[:i],main[:i],bonus[:i],payouts[:i],pair)
        for name,tickets in portfolios.items():
            coverage = len(set().union(*tickets))
            r = dict(draw=i+1,date=rows[i]["抽せん日"],arm=name,coverage=coverage,
                     tickets=previous.old.pack(tickets),mask=mask,
                     ranking=" ".join(map(str,order)) if name=="fixed" else "")
            r.update(grade(tickets,rows[i]))
            data.append(r)
    return data


def forecast(rows):
    arrays = training_arrays_from_canonical_rows(rows)
    return decide(rows,*arrays,next_pair(*arrays[:2])[2])[0]


def verify_prior(data,path):
    with path.open(encoding="utf-8-sig",newline="") as f:
        baseline = [r for r in csv.DictReader(f) if r["arm"] in ("fixed","blend")]
    current = [r for r in data if r["arm"] in ("fixed","blend")]
    for r,reference in zip(current,baseline,strict=True):
        for key in ("draw","date","arm","tickets","ticket_grades","reference_yen"):
            if str(r[key])!=reference[key]:
                raise ValueError(f"baseline mismatch for {key} in draw {r['draw']}")


def summarize(data):
    width = len(ARMS)
    base = data[::width]
    n = len(base)
    if not n or [(r["draw"],r["arm"]) for r in data]!=[
            (base[0]["draw"]+j,a) for j in range(n) for a in ARMS]:
        raise ValueError("incomplete or unordered results")
    result = dict(n=n,first=base[0]["draw"],last=base[-1]["draw"],start=base[0]["date"],
                  end=base[-1]["date"],uniform_mask_draws=sum(r["mask"]==0 for r in base),totals={})
    for j,name in enumerate(ARMS):
        group = data[j::width]
        pairs = list(zip(group,base,strict=True))
        if any(r["coverage"]!=geometry.union_size(PATTERNS[name]) or r["date"]!=b["date"]
               for r,b in pairs):
            raise ValueError("coverage or date mismatch")
        amounts = [r["reference_yen"] for r in group]
        delta = [r["reference_yen"]-b["reference_yen"] for r,b in pairs
                 if r["reference_yen"] is not None and b["reference_yen"] is not None]
        stats = dict(reference_yen=sum(amounts) if None not in amounts else None,
                     capped_yen=sum(r["capped_yen"] for r in group) if None not in amounts else None,
                     winning_tickets=sum(r["winning_tickets"] for r in group),
                     histogram=[sum(r["winning_tickets"]==k for r in group) for k in range(6)],
                     ticket_grades=dict(Counter(g for r in group for g in r["ticket_grades"].split("|"))),
                     missing_payouts=amounts.count(None),
                     delta_yen=sum(delta) if len(delta)==n else None,
                     drop_one_min=sum(delta)-max(delta) if len(delta)==n else None,
                     drop_one_max=sum(delta)-min(delta) if len(delta)==n else None)
        for key in FIELDS:
            count = sum(r[key] for r in group)
            stats[key] = dict(count=count,rate=count/n,
                              gained=sum(r[key]>b[key] for r,b in pairs),
                              lost=sum(r[key]<b[key] for r,b in pairs))
        result["totals"][name] = stats
    return result


def report(data,sha):
    full = summarize(data)
    n,width = full["n"],len(ARMS)
    sections = {"all":full}
    if n>=4:
        for j in range(4):
            sections[f"quarter{j+1}"]=summarize(data[(n*j//4)*width:(n*(j+1)//4)*width])
    if n>104:
        sections["before_last_104"] = summarize(data[:-104*width])
    for size in (104,52,26):
        if n>=size:
            sections[f"last_{size}"]=summarize(data[-size*width:])
    exact = {a:geometry.exact(p) for a,p in PATTERNS.items()}
    return dict(version=VERSION,primary=PRIMARY,source_sha256=sha,historical_only=True,
                production_promotion=False,future_observations=0,denominator=geometry.TOTAL,
                patterns=PATTERNS,exact=exact,sections=sections)


def save(data,sha,out):
    results = report(data,sha)
    out.mkdir(parents=True,exist_ok=False)
    with (out/"overlap.csv").open("x",encoding="utf-8-sig",newline="") as f:
        writer = csv.DictWriter(f,fieldnames=list(data[0]))
        writer.writeheader()
        writer.writerows(data)
    (out/"summary.json").write_text(json.dumps(results,indent=2,ensure_ascii=False,
                                              allow_nan=False),encoding="utf-8")
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir",required=True,type=Path)
    parser.add_argument("--check-previous",type=Path)
    args = parser.parse_args()
    if args.out_dir.exists():
        raise FileExistsError(args.out_dir)
    rows,sha = previous.old.source()
    data = replay(rows)
    if args.check_previous:
        verify_prior(data,args.check_previous)
    if previous.old.source()[1]!=sha:
        raise ValueError("verified source changed")
    result = save(data,sha,args.out_dir)
    for name,stat in result["sections"]["all"]["totals"].items():
        print(name,stat["any_prize"]["count"],stat["multi"]["count"],stat["reference_yen"])


if __name__=="__main__":
    main()
