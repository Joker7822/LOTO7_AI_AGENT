"""Stage 14. Reassign only the refill numbers of two edited tickets, before scoring."""
import argparse
from collections import Counter
import csv
from hashlib import sha256
from itertools import combinations
import json
from math import comb, fsum
from pathlib import Path

from research import third_ticket_replay as third

old = third.old
FIRST, LAST, START = third.FIRST, third.LAST, third.START
SOURCE, METRICS, RATIOS = third.SOURCE, third.METRICS, third.RATIOS
SPEC = Path(__file__).with_name("refill_protocol.json")
SPEC_HASH = "580487fea5dbe0445eddc2905ed7de35030ae8cae42a71072513216181577c68"
VERSION = "two-ticket-refill-v1"
WINDOW = 104
REFERENCE, PRIMARY = "third_c3s2", "alternate_c3s2"
RULES = ("third", "alternate", "reverse", "balance", "focus", "pairs")
CONTROLS = ("current", "spread", "third_c3s2", "third_c2s3")
ARMS = (*CONTROLS[:2], *(rule+"_"+q for q in RATIOS for rule in RULES))
TESTS = (len(ARMS)-len(CONTROLS))*len(METRICS)


def protocol():
    raw = SPEC.read_bytes()
    if sha256(raw).hexdigest() != SPEC_HASH:
        raise ValueError("refill protocol drift")
    return json.loads(raw)


def pair_counts(prefix):
    """Only the preceding 104 completed main-number sets contribute."""
    if len(prefix) < WINDOW:
        raise ValueError("insufficient prefix")
    counts = Counter()
    for i, row in enumerate(prefix[-WINDOW:], len(prefix)-WINDOW+1):
        main = sorted(old.nums(row["本数字"]))
        if (row["回別"] != f"第{i}回" or len(main) != 7 or len(set(main)) != 7
                or main[0] < 1 or main[-1] > 37):
            raise ValueError("invalid prefix")
        counts.update(combinations(main, 2))
    return counts


def menu(base, order, counts):
    """Build one candidate per possible subset assigned to the first editable ticket."""
    if sorted(order) != list(range(1, 38)):
        raise ValueError("invalid ranking")
    raw, tickets = base["original"], base["tickets"]
    old.validate_portfolio(tickets)
    edits = tuple(len(set(t)-set(u)) for t, u in zip(tickets, raw, strict=True))
    if edits != base["edits"]:
        raise ValueError("inconsistent edit counts")
    free = [i for i, d in enumerate(edits) if d]
    if len(free) != 2 or not third.third(base):
        return []
    i, j = free
    pool = set().union(*tickets) - set().union(*raw)
    ranked = tuple(int(n) for n in order if n in pool)
    fixed = [set(t)-pool for t in tickets]
    if (len(pool) != sum(edits) or any(not t.issubset(u) for t, u in zip(fixed, raw, strict=True))
            or set(tickets[i]) & pool != set(ranked[:edits[i]])):
        raise ValueError("invalid refill partition or rank order")
    rank = {n: k for k, n in enumerate(order, 1)}
    options = []
    for pick in combinations(ranked, edits[i]):
        left = set(pick)
        rows = list(tickets)
        rows[i] = tuple(sorted(fixed[i] | left))
        rows[j] = tuple(sorted(fixed[j] | (pool-left)))
        rows = tuple(rows)
        old.validate_portfolio(rows)
        gap = abs(sum(rank[x] for x in rows[i]) - sum(rank[x] for x in rows[j]))
        strength = sum(counts.get(pair, 0) for k in free for pair in combinations(rows[k], 2))
        options.append(dict(id=len(options)+1, a=i+1, b=j+1, pool=ranked, left=pick,
                            gap=gap, pairs=strength, tickets=rows,
                            moved=sum(x not in tickets[i] for x in pick)*2))
    if options[0]["tickets"] != tickets or len(options) != comb(len(pool), edits[i]):
        raise ValueError("missing baseline or incomplete combinations")
    return options


def select(options):
    """All options are in lexicographic order of A's refill ranks."""
    n = len(options[0]["left"])
    pool = options[0]["pool"]
    # Deal in pairs until a ticket is full. Give any surplus to the larger side.
    cut = 2*min(n, len(pool)-n)
    alternating = pool[:cut:2] + (pool[cut:] if n > len(pool)-n else ())
    alt = next(o for o in options if o["left"] == alternating)

    def best(field, sign):
        return min(options, key=lambda o: (sign*o[field], o["moved"], o["id"]))

    return dict(third=options[0], alternate=alt, reverse=options[-1],
                balance=best("gap", 1), focus=best("gap", -1), pairs=best("pairs", -1))


def plans(parents, order, prefix):
    controls = third.plans(parents, order)
    layouts = {a: controls[a] for a in CONTROLS[:2]}
    menus = {}
    counts = pair_counts(prefix)
    for q in RATIOS:
        base = controls["third_"+q]
        options = menus[q] = menu(base, order, counts)
        picks = select(options) if options else {}
        for rule in RULES:
            key = rule+"_"+q
            if not options:
                layouts[key] = base
                continue
            option = picks[rule]
            layouts[key] = dict(base, tickets=option["tickets"])
        for option in options:
            option["selected"] = tuple(r for r in RULES if picks[r]["id"] == option["id"])
    return layouts, menus


def reference(arm):
    return "third_"+arm.split("_")[1] if "_" in arm else arm


def grade(layouts, actual, parents):
    if tuple(layouts) != ARMS:
        raise ValueError("incomplete strategies")
    result = {}
    for arm, p in layouts.items():
        base = layouts[reference(arm)]
        result[arm] = dict(**old.score(p, actual, parents), eligible=int(third.third(base)
                           and base["edits"].count(0) == 3),
                           moved=third.distance(p, base), changed=int(p["tickets"] != base["tickets"]))
    return result


def score_options(menus, actual, scores, draw, day):
    rows = []
    for ratio, options in menus.items():
        for o in options:
            result = old.evaluate(o["tickets"], actual)
            for rule in o["selected"]:
                s = scores[rule+"_"+ratio]
                if s["tickets"] != old.pack(o["tickets"]) or any(s[k] != v for k,v in result.items()):
                    raise ValueError("option and strategy disagree")
            rows.append(dict(draw=draw, date=day, ratio=ratio, option=o["id"], a=o["a"], b=o["b"],
                             pool=" ".join(map(str, o["pool"])), left=" ".join(map(str, o["left"])),
                             gap=o["gap"], pairs=o["pairs"], moved=o["moved"],
                             selected=" ".join(o["selected"]), tickets=old.pack(o["tickets"]), **result))
    return rows


def replay(frames, rows):
    if not frames or len(frames) != len(rows)-START+1:
        raise ValueError("incomplete evaluation history")
    results, candidates = [], []
    for d, f in enumerate(frames, START):
        if f["draw"] != d or len(rows) < d:
            raise ValueError("draw misalignment")
        layouts, menus = plans(f["parents"], f["order"], rows[:d-1])
        actual = rows[d-1]
        if actual["回別"] != f"第{d}回" or f["date"] != actual["抽せん日"]:
            raise ValueError("draw misalignment")
        scores = grade(layouts, actual, f["parents"])
        results.append({a: dict(draw=d, date=f["date"], arm=a, **v) for a,v in scores.items()})
        candidates.extend(score_options(menus, actual, scores, d, f["date"]))
    return results, candidates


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
            t["vs_third"] = v
        totals[arm] = t
    return totals


def bounds(results, candidates, ratio):
    """Outcome-dependent bounds only. Unchanged draws have exactly one configuration."""
    grouped = {}
    for row in candidates:
        if row["ratio"] == ratio:
            grouped.setdefault(row["draw"], []).append(row)
    base = [r["third_"+ratio] for r in results]
    if set(grouped) != {r["draw"] for r in base if r["eligible"]}:
        raise ValueError("eligible draws and options differ")
    n = sum(map(len, grouped.values()))
    report = dict(eligible=len(grouped), options=n, other=n-len(grouped),
                  distribution=dict(Counter(len(v) for v in grouped.values())))
    for k in (*METRICS, "reference_yen"):
        values = [[x[k] for x in grouped.get(r["draw"], [r])] for r in base]
        if any(None in v for v in values):
            report[k] = None
            continue
        report[k] = dict(low=sum(map(min, values)), high=sum(map(max, values)),
                         uniform=fsum(sum(v)/len(v) for v in values),
                         sensitive=[r["draw"] for r,v in zip(base,values,strict=True) if min(v)<max(v)],
                         can_gain=sum(r[k]<max(v) for r,v in zip(base,values,strict=True)),
                         can_lose=sum(r[k]>min(v) for r,v in zip(base,values,strict=True)))
    return report


def summarize(results, candidates, sha):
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
    ceiling = {q:bounds(results,candidates,q) for q in RATIOS}
    if [START, START+n-1] == spec["history"]:
        for q in RATIOS:
            if any(ceiling[q][k] != v for k,v in spec["expected_history"][q].items()):
                raise ValueError("historical option counts drifted")
    return dict(version=VERSION, primary=PRIMARY, reference=REFERENCE, source_sha256=sha,
                comparisons=TESTS, tested_metrics=METRICS, protocol_sha256=SPEC_HASH, bounds=ceiling,
                research_only=True, production_promotion=False, sections=sections)


def check_previous(folder, inputs, results):
    with (folder/"inputs.csv").open(encoding="utf-8-sig", newline="") as f:
        for curr,row in zip(inputs, csv.DictReader(f), strict=True):
            if {k:str(v) for k,v in curr.items()} != row:
                raise ValueError("stage 13 inputs differ")
    with (folder/"layouts.csv").open(encoding="utf-8-sig", newline="") as f:
        prev = (r for r in csv.DictReader(f) if r["arm"] in CONTROLS)
        for curr,row in zip((r[a] for r in results for a in CONTROLS), prev, strict=True):
            if any(row[k] != str(v if v is not None else "") for k,v in curr.items()
                   if k not in {"changed","moved","eligible"}):
                raise ValueError("stage 13 control mismatch")


def save(frames, rows, sha, folder, check=None):
    results, candidates = replay(frames, rows)
    report = summarize(results, candidates, sha)
    inputs = [dict(draw=f["draw"], date=f["date"], through=f["draw"]-1, order=" ".join(map(str,f["order"])),
                   **{code:old.pack(f["parents"][code]) for code in "CS"}) for f in frames]
    if check is not None:
        check_previous(check, inputs, results)
    folder.mkdir(parents=True, exist_ok=False)
    old.timing.write_table(folder/"inputs.csv", inputs)
    old.timing.write_table(folder/"layouts.csv", [r[a] for r in results for a in ARMS])
    if candidates:
        old.timing.write_table(folder/"options.csv", candidates)
    (folder/"summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)+"\n",
                                      encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--check-stage13", type=Path)
    parser.add_argument("--verify-production", action="store_true")
    args = parser.parse_args()
    rows, sha = SOURCE()
    frames = old.rebuild(rows, check=args.verify_production)[old.timing.WINDOW:]
    if SOURCE()[1] != sha:
        raise ValueError("draw history changed")
    report = save(frames, rows, sha, args.out_dir, args.check_stage13)
    print(json.dumps(report["sections"]["all"]["totals"][PRIMARY], ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()
