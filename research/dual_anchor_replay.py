"""Keep one complete ticket per parent, then balance duplicate removals. Research only."""
import argparse
from collections import Counter
import csv
from itertools import combinations, product
import json
from pathlib import Path
from statistics import fmean

from research import hybrid_replay as old

VERSION = "dual-anchor-35-v1"
FIRST, LAST, START = old.FIRST, old.LAST, old.START
METRICS, REFERENCE, CHALLENGER = old.METRICS, "current", "spread"
RATIOS = ("c3s2", "c2s3")
STEPS = ("priority", "balance", "pair")
ARMS = (REFERENCE, CHALLENGER, *(a for q in RATIOS for a in (q, *(f"{s}_{q}" for s in STEPS))))
PRIMARY = "pair_c3s2"
SOURCE = old.source


def catalog_for(parents, order):
    if sorted(order) != list(range(1, 38)) or not {"C", "S"} <= set(parents):
        raise ValueError("invalid ranking or parents")
    catalog = {}
    for c in "CS":
        old.validate_portfolio(parents[c])
        for i, t in enumerate(parents[c], 1):
            catalog[c + str(i)] = tuple(sorted(map(int, t)))
    return catalog


def candidates(catalog, ratio):
    choices = [combinations([k for k in catalog if k.startswith(c)], n)
               for c, n in old.QUOTAS[ratio]]
    for first, second in product(*choices):
        labels = first + second
        if len({catalog[k] for k in labels}) == 5:
            yield labels


def assignments(catalog, labels):
    """Each shared number has two owners, never three. Enumerate free binary choices."""
    tickets = [set(catalog[k]) for k in labels]
    edges = sorted((number, i, j) for i in range(3) for j in range(3, 5)
                   for number in tickets[i] & tickets[j])
    for i, j in product(range(3), range(3, 5)):
        if tickets[i] & tickets[j]:
            continue
        # Drop from the other owner if a number belongs to an anchor.
        choices = [(b,) if a == i else (a,) if b == j else (b, a) for _, a, b in edges]
        for lost in product(*choices):
            loads = tuple(lost.count(x) for x in range(5))
            # Last tie keeps the earlier ticket first for the smallest differing number.
            key = (len(edges), max(loads), sum(x*x for x in loads), labels, i, j,
                   tuple(-x for x in lost))
            yield key


def select(catalog, groups):
    best = None
    for labels in groups:
        if best and 35 - len(set().union(*(catalog[k] for k in labels))) > best[0]:
            continue
        for key in assignments(catalog, labels):
            if best is None or key < best:
                best = key
    return best


def apply_choice(catalog, order, ratio, choice, *, priority=False):
    count, peak, energy, labels, i, j, loss_key = choice
    original = tuple(catalog[k] for k in labels)
    kept = [set(t) for t in original]
    shared = sorted((n, a, b) for a in range(3) for b in (3, 4) for n in kept[a] & kept[b])
    for (n, a, b), neg in zip(shared, loss_key, strict=True):
        victim = (a if b == j else b) if priority else -neg
        if victim not in (a, b) or victim in (i, j):
            raise ValueError("anchor conflict")
        kept[victim].remove(n)
    edits = tuple(7 - len(t) for t in kept)
    pool = set().union(*catalog.values()) - set().union(*original)
    fill = iter(n for n in order if n in pool)
    final = tuple(tuple(sorted(t | {next(fill) for _ in range(d)}))
                  for t, d in zip(kept, edits, strict=True))
    old.validate_portfolio(final)
    if (sum(edits) != count or edits[i] or edits[j] or
            (not priority and (max(edits), sum(x*x for x in edits)) != (peak, energy))):
        raise ValueError("inconsistent edits")
    return dict(profile=ratio, labels=labels, original=original, tickets=final, edits=edits,
                anchors=(labels[i], labels[j]), reselected=False, fallback=False)


def plans(parents, order):
    """No draw, payout or target labels are available in this function."""
    catalog = catalog_for(parents, order)
    masks = {k: sum(1 << x for x in t) for k, t in catalog.items()}
    out = {}
    for a, c in ((REFERENCE, "C"), (CHALLENGER, "S")):
        out[a] = old.repair(a, tuple(k for k in catalog if k.startswith(c)), catalog, order)
    for q in RATIOS:
        labels = old.choose(q, catalog, masks)
        baseline = out[q] = old.repair(q, labels, catalog, order)
        choice = select(catalog, [labels])
        if choice is not None:
            out["priority_"+q] = apply_choice(catalog, order, q, choice, priority=True)
            out["balance_"+q] = apply_choice(catalog, order, q, choice)
            out["pair_"+q] = out["balance_"+q].copy()
        else:
            # All original cross-pairs conflict. Keep control arms unchanged.
            fallback = dict(baseline, anchors=(), reselected=False, fallback=True)
            out["priority_"+q] = out["balance_"+q] = fallback
            alternate = select(catalog, candidates(catalog, q))
            if alternate is None:
                out["pair_"+q] = fallback.copy()
            else:
                out["pair_"+q] = dict(apply_choice(catalog, order, q, alternate), reselected=True)
    return out


def predecessor(arm):
    if arm.startswith("pair_"):
        return "balance_" + arm[-4:]
    if arm.startswith("balance_"):
        return "priority_" + arm[-4:]
    if arm.startswith("priority_"):
        return arm[-4:]
    return REFERENCE


def grade(layouts, actual, parents):
    if tuple(layouts) != ARMS:
        raise ValueError("missing or unordered arms")
    scores = {}
    for a, p in layouts.items():
        row = old.score(p, actual, parents)
        if p.get("anchors") and row["intact_sources"] != 2:
            raise ValueError("missing anchor")
        base = layouts[predecessor(a)]
        scores[a] = dict(**row, anchors=" ".join(p.get("anchors", ())),
                         reselected=int(p.get("reselected", False)), fallback=int(p.get("fallback", False)),
                         max_edits=max(p["edits"]), edit_squares=sum(d*d for d in p["edits"]),
                         changed=int(set(base["tickets"]) != set(p["tickets"])),
                         new_pool=int(set().union(*base["tickets"]) != set().union(*p["tickets"])))
    return scores


def replay(frames, rows):
    results = []
    if len(frames) != len(rows) - START + 1:
        raise ValueError("incomplete evaluation set")
    for d, frame in enumerate(frames, START):
        actual = rows[d-1]
        if (frame["draw"] != d or actual["回別"] != f"第{d}回" or frame["date"] != actual["抽せん日"]):
            raise ValueError("draw misalignment")
        layouts = plans(frame["parents"], frame["order"])
        scores = grade(layouts, actual, frame["parents"])
        results.append({a: dict(draw=d, date=frame["date"], arm=a, **v) for a, v in scores.items()})
    return results


def total_or_unknown(values):
    return None if None in values else sum(values)


def compare(left, right):
    out = {}
    for metric in METRICS:
        diff = [x[metric] - y[metric] for x, y in zip(left, right, strict=True)]
        out[metric] = dict(gained=diff.count(1), lost=diff.count(-1), delta=sum(diff))
    pairs = [(x["reference_yen"], y["reference_yen"]) for x, y in zip(left, right, strict=True)]
    if any(None in p for p in pairs):
        out.update(delta_yen=None, drop_best=None, drop_worst=None)
    else:
        diff = [x-y for x, y in pairs]
        out.update(delta_yen=sum(diff), drop_best=sum(diff)-max(diff), drop_worst=sum(diff)-min(diff))
    return out


def summary(results, *, diagnostics=False):
    n = len(results)
    if not n or any(set(r) != set(ARMS) for r in results):
        raise ValueError("missing or partial scores")
    all_rows = {a: [r[a] for r in results] for a in ARMS}
    report = {}
    for a, seq in all_rows.items():
        fields = (*METRICS, "main_ge6", "winning_tickets", "replaced", "unedited", "max_edits",
                  "edit_squares", "changed", "new_pool", "fallback", "reselected", "raw_any_prize",
                  "raw_main_ge4", "raw_main_ge5")
        t = {k: sum(r[k] for r in seq) for k in fields}
        t.update(n=n, both=sum(r["intact_sources"] == 2 for r in seq),
                 rates={k: t[k]/n for k in METRICS}, per_draw_peak=fmean(r["max_edits"] for r in seq),
                 grades=dict(Counter(g for r in seq for g in r["ticket_grades"].split("|"))),
                 reference_yen=total_or_unknown([r["reference_yen"] for r in seq]),
                 raw_reference_yen=total_or_unknown([r["raw_reference_yen"] for r in seq]))
        for other in dict.fromkeys((REFERENCE, CHALLENGER, predecessor(a), a[-4:] if "_" in a else a)):
            t["vs_"+other] = compare(seq, all_rows[other])
        if diagnostics:
            t["tests"] = {}
            for k, p0 in old.allocation.theory().items():
                if k in METRICS:
                    p = old.upper_tail(t[k], n, p0)
                    t["tests"][k] = dict(p_uniform=p, adjusted=min(1., p*len(ARMS)*len(METRICS)))
        report[a] = t
    return report


def summarize(results, sha):
    n = len(results)
    if n < 4 or any(r[a]["draw"] != i for i, r in enumerate(results, START) for a in ARMS):
        raise ValueError("incomplete rounds")
    ranges = dict(all=(0, n), first_half=(0, n//2), second_half=(n//2, n))
    ranges.update({f"quarter{i+1}": (n*i//4, n*(i+1)//4) for i in range(4)})
    ranges.update({f"last_{k}": (n-k, n) for k in (104, 52, 26) if n >= k})
    sections = {}
    for key, (i, j) in ranges.items():
        lo, hi = results[i][REFERENCE], results[j-1][REFERENCE]
        sections[key] = dict(n=j-i, first=lo["draw"], last=hi["draw"], start=lo["date"], end=hi["date"],
                             totals=summary(results[i:j], diagnostics=key == "all"))
    return dict(version=VERSION, primary=PRIMARY, reference=REFERENCE, source_sha256=sha,
                comparisons=len(ARMS)*len(METRICS), tested_metrics=METRICS, theory=old.allocation.theory(),
                research_only=True, production_promotion=False, sections=sections)


def check_previous(folder, inputs, results):
    with (folder/"inputs.csv").open(encoding="utf-8-sig", newline="") as f:
        for current, row in zip(inputs, csv.DictReader(f), strict=True):
            if any(str(v) != row[k] for k, v in current.items()):
                raise ValueError("stage 11 input mismatch")
    with (folder/"hybrids.csv").open(encoding="utf-8-sig", newline="") as f:
        expected = (r for r in csv.DictReader(f) if r["arm"] in ARMS)
        for current, row in zip((r[a] for r in results for a in ARMS[:2]+RATIOS), expected, strict=True):
            if any(str(current[k] if current[k] is not None else "") != v for k, v in row.items()):
                raise ValueError("stage 11 control mismatch")


def save(frames, rows, sha, folder, check=None):
    results = replay(frames, rows)
    report = summarize(results, sha)
    inputs = [dict(draw=f["draw"], date=f["date"], through=f["draw"]-1, order=" ".join(map(str, f["order"])),
                   **{code: old.pack(f["parents"][code]) for code in "CS"}) for f in frames]
    if check is not None:
        check_previous(check, inputs, results)
    folder.mkdir(parents=True, exist_ok=False)
    old.timing.write_table(folder/"inputs.csv", inputs)
    old.timing.write_table(folder/"layouts.csv", [r[a] for r in results for a in ARMS])
    (folder/"summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)+"\n",
                                       encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--check-stage11", type=Path)
    parser.add_argument("--verify-production", action="store_true")
    args = parser.parse_args()
    rows, sha = SOURCE()
    frames = old.rebuild(rows, check=args.verify_production)[old.timing.WINDOW:]
    if SOURCE()[1] != sha:
        raise ValueError("draw history changed")
    report = save(frames, rows, sha, args.out_dir, args.check_stage11)
    print(json.dumps(report["sections"]["all"]["totals"][PRIMARY], ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()
