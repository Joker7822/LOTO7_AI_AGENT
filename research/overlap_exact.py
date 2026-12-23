"""Exact fair-draw geometry of five different seven-number tickets. Standard library only."""
import argparse
from collections import Counter
import csv
from functools import lru_cache
from itertools import combinations, permutations
import json
from math import comb
from pathlib import Path

TOTAL = comb(37,7)*comb(30,2)
VERSION = "overlap-geometry-v1"
BITS = tuple(1 << i for i in range(5))
MASKS = sorted((i for i in range(32) if i.bit_count()>=2),key=lambda x:(x.bit_count(),x))
PERM = tuple(tuple(sum(p[i] for i,b in enumerate(BITS) if mask&b)
                   for mask in range(32)) for p in permutations(BITS))


def union_size(pattern):
    return 35-sum(x.bit_count()-1 for x in pattern)


def singleton_counts(pattern):
    if any(type(m) is not int or m not in MASKS for m in pattern):
        raise ValueError("invalid shared subset")
    counts = tuple(7-sum(bool(m & b) for m in pattern) for b in BITS)
    if min(counts)<0 or any(sum((m&pair)==pair for m in pattern)==7
                            for pair in (a|b for a,b in combinations(BITS,2))):
        raise ValueError("oversized or identical tickets")
    return counts


def multisets(cost,start=0):
    if cost==0:
        yield ()
        return
    for i in range(start,len(MASKS)):
        m = MASKS[i]
        left = cost-(m.bit_count()-1)
        if left<0:
            break
        for rest in multisets(left,i):
            yield tuple(sorted((m,*rest)))


def representatives(size):
    """Each occurrence of a mask is one distinct label used on the indicated tickets."""
    if not 28<=size<=35:
        raise ValueError("expected 28 to 35 different numbers")
    pool = set(multisets(35-size))
    for pattern in sorted(pool):
        if pattern not in pool:
            continue
        orbit = {tuple(sorted(p[m] for m in pattern)) for p in PERM}
        pool.difference_update(orbit)
        try:
            singleton_counts(pattern)
        except ValueError:
            continue
        yield pattern,len(orbit)


def tier(h,b):
    if h==7:
        return 1
    if h==6:
        return 2 if b else 3
    if h in (4,5):
        return 9-h
    return 6 if h==3 and b else 0


@lru_cache(None)
def allocations(n):
    return tuple((i,j,comb(n,i)*comb(n-i,j))
                 for i in range(min(n,7)+1) for j in range(min(2,n-i)+1))


@lru_cache(200000)
def finish(items,main,bonus,unused):
    """Histogram of winning tickets and six cumulative best-prize counts."""
    if not items:
        ways = comb(unused,main)*comb(unused-main,bonus) if main+bonus<=unused else 0
        return (ways,)+(0,)*11
    (n,h,b),tail = items[0],items[1:]
    total = [0]*12
    for i,j,w in allocations(n):
        if i>main or j>bonus:
            continue
        rest = finish(tail,main-i,bonus-j,unused)
        grade = tier(h+i,b+j)
        offset = int(grade>0)
        ways = 0
        for k in range(len(tail)+1):
            v = w*rest[k]
            ways += v
            total[k+offset] += v
        for g in range(1,7):
            total[5+g] += ways if 0<grade<=g else w*rest[5+g]
    return tuple(total)


def exact(pattern):
    """Condition on shared labels, then count marked singleton and unused labels exactly."""
    singles = singleton_counts(pattern)
    size = union_size(pattern)
    if size<28:
        raise ValueError("maximum seven extra uses")
    shared = [(tuple(i for i,b in enumerate(BITS) if b&m),n)
              for m,n in Counter(pattern).items()]
    h,b = [0]*5,[0]*5
    result = [0]*12
    def visit(k,main,bonus,weight):
        if k==len(shared):
            items = tuple(sorted((singles[t],h[t],min(1,b[t])) for t in range(5)))
            for i,v in enumerate(finish(items,main,bonus,37-size)):
                result[i] += weight*v
            return
        tickets,n = shared[k]
        for i,j,w in allocations(n):
            if i>main or j>bonus:
                continue
            for t in tickets:
                h[t] += i
                b[t] += j
            visit(k+1,main-i,bonus-j,weight*w)
            for t in tickets:
                h[t] -= i
                b[t] -= j
    visit(0,7,2,1)
    if (sum(result[:6])!=TOTAL or result[11]!=TOTAL-result[0]
            or result[6]!=5*comb(30,2) or result[6:]!=sorted(result[6:])):
        raise ValueError("probability mass or jackpot mismatch")
    return dict(any_prize=result[11],multi=sum(result[2:6]),three_plus=sum(result[3:6]),
                main_ge4=result[10],main_ge5=result[9],main_ge6=result[8],
                top_two=result[7],jackpot=result[6],
                **{f"won_{k}":result[k] for k in range(6)},
                **{f"best_{g}":result[g+5]-(result[g+4] if g>1 else 0) for g in range(1,7)})


def scan():
    records = []
    for size in range(35,27,-1):
        for pattern,weight in representatives(size):
            records.append(dict(size=size,pattern=pattern,orbit=weight,**exact(pattern)))
    if len({sum(i*r[f"won_{i}"] for i in range(1,6)) for r in records})!=1:
        raise ValueError("expected ticket count depends on placement")
    return records


def optima(records):
    out = {}
    for n in range(35,27,-1):
        rows = [r for r in records if r["size"]==n]
        top = max(rows,key=lambda r:(r["any_prize"],r["main_ge4"],r["multi"]))
        multi = max(rows,key=lambda r:(r["multi"],r["any_prize"]))
        out[str(n)] = dict(count=len(rows),labelled=sum(r["orbit"] for r in rows),
                           max_any=top,max_multi=multi,min_any=min(r["any_prize"] for r in rows),
                           ties=sum(r["any_prize"]==top["any_prize"] for r in rows))
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir",required=True,type=Path)
    args = parser.parse_args()
    if args.out_dir.exists():
        raise FileExistsError(args.out_dir)
    records = scan()
    summary = dict(version=VERSION,denominator=TOTAL,patterns=len(records),sizes=optima(records))
    args.out_dir.mkdir(parents=True)
    with (args.out_dir/"geometries.csv").open("x",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(records[0]))
        w.writeheader()
        for row in records:
            w.writerow(dict(row,pattern=json.dumps(row["pattern"],separators=(",",":"))))
    (args.out_dir/"exact.json").write_text(json.dumps(summary,indent=2),encoding="utf-8")
    for size,s in summary["sizes"].items():
        print(size,s["count"],s["max_any"]["pattern"],s["max_any"]["any_prize"],
              s["max_multi"]["pattern"],s["max_multi"]["multi"])


if __name__=="__main__":
    main()
