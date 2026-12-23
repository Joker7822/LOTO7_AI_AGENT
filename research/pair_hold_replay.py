"""Stage 18. Gate stage 17 swaps using disjoint preceding 52-draw blocks."""
import argparse
from collections import Counter
import csv
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path

from research import ticket_pair_replay as prior

old, paired = prior.old, prior.prior
FIRST, LAST, START, END = prior.FIRST, prior.LAST, prior.START, prior.END
SOURCE, METRICS, GROUPS = prior.SOURCE, prior.METRICS, prior.GROUPS
VERSION, HALF = "pair-hold-v1", 52
SPEC = Path(__file__).with_name("pair_hold_protocol.json")
SPEC_HASH = "b1ed25fe4bb227a9b2b790111e9573ef033462bb19bd3b8eb4593da6bb7de2ad"
PRIMARY, REFERENCE = "stable_gain_base_c3s2", "gain_c3s2"
CONTROLS = prior.ARMS
POLICIES = {f"{gate}_{rule}_{mode}_{q}": (gate, rule+"_"+q, fallback, q)
            for q in GROUPS
            for mode, fallback in (("base", prior.BASES[q]), ("incumbent", prior.REFS[q]))
            if mode == "base" or q != "current"
            for gate in ("stable", "positive", "cross")
            for rule in (("gain",) if gate == "stable" else prior.RULES)}
ARMS = (*CONTROLS, *POLICIES)
TESTS = len(POLICIES)*2*len(METRICS)


def protocol():
    raw = SPEC.read_bytes()
    if sha256(raw).hexdigest() != SPEC_HASH:
        raise ValueError("pair hold protocol drift")
    return json.loads(raw)


def blocks(prefix):
    if len(prefix) < 2*HALF or prior.WINDOW != 2*HALF:
        raise ValueError("incomplete 104-draw history")
    counts = (Counter(), Counter())
    for i, r in enumerate(prefix[-2*HALF:]):
        values = sorted(old.nums(r["本数字"]))
        if (r["回別"] != f"第{len(prefix)-2*HALF+i+1}回" or len(values) != 7
                or len(set(values)) != 7 or not 1 <= values[0] <= values[-1] <= 37):
            raise ValueError("invalid history")
        counts[i//HALF].update(combinations(values, 2))
    return counts


def support(tickets, pair, counts):
    return sum(counts[edge] for i in prior.PAIRS[pair] for edge in combinations(sorted(tickets[i]), 2))


def evaluate_pair(tickets, pair, full, halves, counts):
    """Measure fixed splits on both halves, including opposite-half transfer."""
    def gain(plan, k):
        return support(plan["tickets"], pair, counts[k])-halves[k]["before"]

    a, b = halves
    early, late = gain(full, 0), gain(full, 1)
    if (early+late != full["gain"] or a["before"]+b["before"] != full["before"]
            or full["pair"] != pair or a["pair"] != pair or b["pair"] != pair
            or any(support(tickets, pair, counts[i]) != v["before"] for i, v in enumerate(halves))):
        raise ValueError("inconsistent scores or positions")
    return dict(split=full["split"], gain=full["gain"], early=early, late=late,
                early_split=a["split"], early_best=a["gain"], early_moved=a["moved"],
                late_split=b["split"], late_best=b["gain"], late_moved=b["moved"],
                early_on_late=gain(a, 1), late_on_early=gain(b, 0))


def decide(gate, info):
    if gate not in ("stable", "positive", "cross"):
        raise ValueError("unknown gate")
    if min(info["early"], info["late"]) <= 0:
        return "gain_not_positive"
    if gate == "stable" and not (info["early_pair"] == info["late_pair"] == info["pair"]):
        return "pair_disagreement"
    if gate == "cross" and min(info["early_on_late"], info["late_on_early"]) <= 0:
        return "transfer_not_positive"
    return "accept"


def plans(parents, order, prefix, *, trace=None):
    counts = blocks(prefix)
    controls = prior.plans(parents, order, prefix)
    ranks = {int(n): i for i, n in enumerate(order, 1)}
    details = {}
    for q in GROUPS:
        tickets = controls[prior.BASES[q]]["tickets"]
        menus = [{p: prior.candidate(tickets, p, ranks, c) for p in prior.PAIRS} for c in counts]
        early, late = (prior.select(menu)["gain"] for menu in menus)
        for p in prior.PAIRS:
            info = evaluate_pair(tickets, p, controls["p"+p+"_"+q],
                                 [menu[p] for menu in menus], counts)
            details[q, p] = dict(draw=len(prefix)+1, group=q, pair=p, through=len(prefix),
                                 early_pair=early, late_pair=late, **info)
    result = controls.copy()
    for arm, (gate, proposal, fallback, q) in POLICIES.items():
        pair = controls[proposal]["pair"]
        reason = decide(gate, details[q, pair])
        use = proposal if reason == "accept" else fallback
        result[arm] = dict(tickets=controls[use]["tickets"], selected=use, reason=reason, pair=pair)
    if trace is not None:
        trace.extend(details.values())
    return result


def grade(layouts, actual):
    if tuple(layouts) != ARMS:
        raise ValueError("missing or misordered layouts")
    scores = prior.grade({a: layouts[a] for a in CONTROLS}, actual)
    for a, (gate, proposal, fallback, q) in POLICIES.items():
        decision = layouts[a]
        accept = decision["reason"] == "accept"
        chosen = proposal if accept else fallback
        if (decision["selected"] != chosen or decision["tickets"] != layouts[chosen]["tickets"]
                or decision["pair"] != layouts[proposal]["pair"]):
            raise ValueError("invalid decision")
        scores[a] = dict(**scores[chosen], selected=chosen, reason=decision["reason"],
                         pair=decision["pair"], accepted=int(accept),
                         applied=int(scores[chosen]["tickets"] != scores[fallback]["tickets"]))
    return scores


def replay(frames, rows):
    if not frames or len(frames) != len(rows)-START+1:
        raise ValueError("incomplete history")
    results, trace = [], []
    for d, f in enumerate(frames, START):
        if f["draw"] != d:
            raise ValueError("target index mismatch")
        layouts = plans(f["parents"], f["order"], rows[:d-1], trace=trace)
        actual = rows[d-1]
        if actual["回別"] != f"第{d}回" or actual["抽せん日"] != f["date"]:
            raise ValueError("target date mismatch")
        scores = grade(layouts, actual)
        results.append({a: dict(draw=d, date=f["date"], arm=a, **v) for a, v in scores.items()})
    return results, trace


def contrast(seq, other, test):
    diff = paired.compare(seq, other, test=test)
    if test:
        for metric in METRICS:
            diff[metric]["adjusted"] = min(1., TESTS*diff[metric]["paired_p"])
    return diff


def summary(rows, *, test=False, group=None):
    if not rows or any(tuple(r) != ARMS for r in rows):
        raise ValueError("missing or misordered scores")
    seq = {a: [r[a] for r in rows] for a in ARMS}
    out = {a: paired.totals(seq[a]) for a in CONTROLS}
    for a, (_, proposal, fallback, q) in POLICIES.items():
        if group is not None and q != group:
            continue
        t = paired.totals(seq[a])
        n = sum(x["accepted"] for x in seq[a])
        out[a] = dict(**t, accepted=n, skipped=len(rows)-n, applied=sum(x["applied"] for x in seq[a]),
                      reasons=Counter(x["reason"] for x in seq[a]), proposal=proposal, fallback=fallback,
                      vs_propose=contrast(seq[a], seq[proposal], test),
                      vs_hold=contrast(seq[a], seq[fallback], test))
    return out


def summarize(rows, sha):
    protocol()
    if (len(rows) != END-START+1 or any(r[a]["draw"] != d for d, r in enumerate(rows, START) for a in ARMS)):
        raise ValueError("incomplete historical evaluation")
    slices = dict(all=rows, first_half=rows[:240], second_half=rows[240:])
    slices.update({f"quarter{i+1}": rows[120*i:120*(i+1)] for i in range(4)})
    slices.update({f"last_{n}": rows[-n:] for n in (104, 52, 26)})
    for name, omit in (("without307", (307,)), ("without583", (583,)), ("without_both", (307, 583))):
        slices[name] = [r for r in rows if r[PRIMARY]["draw"] not in omit]
    filters = {}
    for q in ("c3s2", "c2s3"):
        for k, flag in (("eligible", 1), ("expanded", 0)):
            label = k+"_"+q
            filters[label] = q
            slices[label] = [r for r in rows if r[prior.REFS[q]]["eligible"] == flag]
    sections = {}
    for key, seq in slices.items():
        sections[key] = dict(draws=[r[PRIMARY]["draw"] for r in seq], n=len(seq),
                             totals=summary(seq, test=key == "all", group=filters.get(key)))
    return dict(version=VERSION, primary=PRIMARY, reference=REFERENCE, source_sha256=sha,
                protocol_sha256=SPEC_HASH, comparisons=TESTS, tested_metrics=METRICS, sections=sections,
                research_only=True, production_promotion=False)


def check_previous(folder, inputs, results):
    for filename, generated in (("inputs.csv", inputs), ("layouts.csv", (r[a] for r in results for a in CONTROLS))):
        with (folder/filename).open(encoding="utf-8-sig", newline="") as f:
            for row, expected in zip(generated, csv.DictReader(f), strict=True):
                if {k: str(v) if v is not None else "" for k, v in row.items()} != expected:
                    raise ValueError("stage 17 "+filename+" mismatch")


def save(frames, rows, sha, folder, check=None):
    scores, trace = replay(frames, rows)
    report = summarize(scores, sha)
    inputs = [dict(draw=f["draw"], date=f["date"], through=f["draw"]-1,
                   order=" ".join(map(str, f["order"])),
                   **{code: old.pack(f["parents"][code]) for code in "CS"}) for f in frames]
    if check is not None:
        check_previous(check, inputs, scores)
    folder.mkdir(parents=True, exist_ok=False)
    old.timing.write_table(folder/"inputs.csv", inputs)
    old.timing.write_table(folder/"layouts.csv", [r[a] for r in scores for a in CONTROLS])
    old.timing.write_table(folder/"halves.csv", trace)
    fields = ("draw", "date", "arm", "pair", "selected", "reason", "accepted", "applied",
              *METRICS, "reference_yen")
    old.timing.write_table(folder/"decisions.csv", [{k: r[a][k] for k in fields} for r in scores for a in POLICIES])
    (folder/"summary.json").write_text(json.dumps(report, ensure_ascii=False, separators=(",", ":"),
                                                  allow_nan=False)+"\n", encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--check-stage17", type=Path)
    parser.add_argument("--verify-production", action="store_true")
    args = parser.parse_args()
    rows, sha = SOURCE()
    if len(rows) < END:
        raise ValueError("insufficient history")
    rows = rows[:END]
    frames = old.rebuild(rows, check=args.verify_production)[old.timing.WINDOW:]
    if SOURCE()[1] != sha:
        raise ValueError("source changed")
    report = save(frames, rows, sha, args.out_dir, args.check_stage17)
    print(json.dumps(report["sections"]["all"]["totals"][PRIMARY], ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()
