"""Research-only comparison of keeping three full tickets from two parent strategies."""
import argparse
from collections import Counter
import csv
import json
from math import comb
from pathlib import Path

from research import dual_anchor_replay as dual

old = dual.old
FIRST, LAST, START = dual.FIRST, dual.LAST, dual.START
SOURCE, METRICS = dual.SOURCE, dual.METRICS
VERSION = "third-ticket-35-v1"
RATIOS = dual.RATIOS
REFERENCE, CHALLENGER = dual.REFERENCE, dual.CHALLENGER
STEPS = ("pair", "fixed", "third", "loose")
ARMS = (REFERENCE, CHALLENGER, *(s+"_"+q for q in RATIOS for s in STEPS))
PRIMARY = "third_c3s2"
CONTROLS = (REFERENCE, CHALLENGER, "pair_c3s2", "pair_c2s3")


def third(plan):
    labels = [k for k, n in zip(plan["labels"], plan["edits"], strict=True) if n == 0]
    return len(labels) >= 3 and len({k[0] for k in labels}) == 2


def distance(p, base):
    return sum(len(set(t)-set(u)) for t, u in zip(p["tickets"], base["tickets"], strict=True))


def variants(catalog, order, base):
    """Prefer the existing pair, then re-anchor only where necessary. No outcomes."""
    if base["fallback"] or third(base):
        return (base,)*3
    labels = base["labels"]
    limit = max(base["edits"])
    options = [None]*3
    for key in dual.assignments(catalog, labels):
        _, peak, energy, _, i, j, lost = key
        if peak > max(3, limit) or len(set(lost)) > 2:
            continue
        changed = (labels[i], labels[j]) != base["anchors"]
        tier = 2 if peak > limit else int(changed)
        result = dual.apply_choice(catalog, order, base["profile"], key)
        result["reselected"] = base["reselected"]
        rank = (changed, len(set(lost)), peak, energy, distance(result, base), i, j, lost)
        if options[tier] is None or rank < options[tier][0]:
            options[tier] = rank, result
    # Nested controls. If a stricter policy succeeds, reuse its exact portfolio.
    found = None
    out = []
    for option in options:
        if found is None and option is not None:
            found = option[1]
        out.append(found or base)
    return tuple(out)


def plans(parents, order):
    controls = dual.plans(parents, order)
    catalog = dual.catalog_for(parents, order)
    result = {k: controls[k] for k in (REFERENCE, CHALLENGER)}
    for q in RATIOS:
        base = controls["pair_"+q]
        pool = set().union(*base["tickets"])
        for step, p in zip(STEPS, (base, *variants(catalog, order, base)), strict=True):
            old.validate_portfolio(p["tickets"])
            limit = max(base["edits"])
            if (p["original"] != base["original"] or p["labels"] != base["labels"]
                    or sum(p["edits"]) != sum(base["edits"]) or set().union(*p["tickets"]) != pool
                    or max(p["edits"]) > (max(limit, 3) if step == "loose" else limit)
                    or (step == "fixed" and p["anchors"] != base["anchors"])
                    or (p != base and not third(p))):
                raise ValueError("inconsistent third-ticket allocation")
            result[step+"_"+q] = p
    return result


def predecessor(arm):
    if arm in CONTROLS:
        return REFERENCE
    step, q = arm.split("_")
    return STEPS[STEPS.index(step)-1] + "_" + q


def reference(arm):
    return "pair_"+arm.split("_")[1] if "_" in arm else arm


def grade(layouts, actual, parents):
    if tuple(layouts) != ARMS:
        raise ValueError("incomplete set of strategies")
    scores = {}
    for a, p in layouts.items():
        base = layouts[reference(a)]
        scores[a] = dict(**old.score(p, actual, parents), anchors=" ".join(p.get("anchors", ())),
                         fallback=int(p.get("fallback", False)), max_edits=max(p["edits"]),
                         third=int(third(p)), changed=int(base["tickets"] != p["tickets"]),
                         moved=distance(p, base), pair_changed=int(base.get("anchors") != p.get("anchors")),
                         peak_increased=int(max(p["edits"]) > max(base["edits"])),
                         intact=" ".join(k for k, n in zip(p["labels"],p["edits"],strict=True) if n == 0))
    return scores


def replay(frames, rows):
    if len(frames) != len(rows)-START+1:
        raise ValueError("incomplete evaluation history")
    results = []
    for d, frame in enumerate(frames, START):
        if (frame["draw"] != d or rows[d-1]["回別"] != f"第{d}回"
                or frame["date"] != rows[d-1]["抽せん日"]):
            raise ValueError("draw misalignment")
        choices = plans(frame["parents"], frame["order"])
        scores = grade(choices, rows[d-1], frame["parents"])
        results.append({a: dict(draw=d, date=frame["date"], arm=a, **v) for a, v in scores.items()})
    return results


def compare(left, right):
    out = dual.compare(left, right)
    out["different"] = sum(x["tickets"] != y["tickets"] for x,y in zip(left,right,strict=True))
    for k in METRICS:
        v = out[k]
        n = v["gained"]+v["lost"]
        tail = sum(comb(n, j) for j in range(min(v["gained"], v["lost"])+1))
        v["paired_p"] = min(1., 2*tail/(1 << n))
    return out


def summary(results, *, diagnostics=False):
    n = len(results)
    if not n or any(set(r) != set(ARMS) for r in results):
        raise ValueError("missing or partial scores")
    all_rows = {a: [r[a] for r in results] for a in ARMS}
    report = {}
    for a, seq in all_rows.items():
        fields = (*METRICS, "main_ge6", "winning_tickets", "replaced", "unedited", "max_edits", "third",
                  "changed", "moved", "pair_changed", "peak_increased", "fallback")
        t = {k: sum(r[k] for r in seq) for k in fields}
        t.update(n=n, both=sum(r["intact_sources"] == 2 for r in seq),
                 rates={k: t[k]/n for k in METRICS},
                 grades=dict(Counter(g for r in seq for g in r["ticket_grades"].split("|"))),
                 reference_yen=dual.total_or_unknown([r["reference_yen"] for r in seq]))
        for other in dict.fromkeys((REFERENCE, CHALLENGER, reference(a), predecessor(a))):
            t["vs_"+other] = compare(seq, all_rows[other])
        if diagnostics:
            t["tests"] = {}
            for k in METRICS:
                p = old.upper_tail(t[k], n, old.allocation.theory()[k])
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
            if {k:str(v) for k,v in current.items()} != row:
                raise ValueError("stage 12 inputs differ")
    with (folder/"layouts.csv").open(encoding="utf-8-sig", newline="") as f:
        expected = (r for r in csv.DictReader(f) if r["arm"] in CONTROLS)
        for current, row in zip((r[a] for r in results for a in CONTROLS), expected, strict=True):
            if any(str(v if v is not None else "") != row[k] for k,v in current.items()
                   if k in row and k != "changed"):
                raise ValueError("stage 12 control mismatch")
    with (folder/"third_ja.csv").open(encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        next(reader)
        for (r,q), row in zip(((r,q) for r in results for q in RATIOS),reader,strict=True):
            peak = r["pair_"+q]["max_edits"]
            if (str(r["pair_"+q]["draw"]) != row[0] or row[2] != "pair_"+q
                    or [r[s+"_"+q]["third"] for s in STEPS] !=
                    [int(row[7]), int((int(row[8] or 99))<=peak), int((int(row[9] or 99))<=peak),
                     int((int(row[9] or 99))<=max(3,peak))]):
                raise ValueError("stage 12 feasibility mismatch")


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
    parser.add_argument("--check-stage12", type=Path)
    parser.add_argument("--verify-production", action="store_true")
    args = parser.parse_args()
    rows, sha = SOURCE()
    frames = old.rebuild(rows, check=args.verify_production)[old.timing.WINDOW:]
    if SOURCE()[1] != sha:
        raise ValueError("draw history changed")
    report = save(frames, rows, sha, args.out_dir, args.check_stage12)
    print(json.dumps(report["sections"]["all"]["totals"][PRIMARY], ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()
