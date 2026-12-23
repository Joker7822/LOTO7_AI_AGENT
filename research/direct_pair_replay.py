"""Stage 19. Compare a proposed five-ticket layout directly to the stage 16 incumbent."""
import argparse
from collections import Counter
import csv
from hashlib import sha256
from itertools import combinations
import json
from math import comb
from pathlib import Path

from research import pair_hold_replay as prior

old, pairs, stats = prior.old, prior.prior, prior.paired
FIRST, LAST, START, END = prior.FIRST, prior.LAST, prior.START, prior.END
SOURCE, METRICS, RATIOS = prior.SOURCE, prior.METRICS, stats.RATIOS
VERSION = "direct-pair-v1"
SPEC = Path(__file__).with_name("direct_pair_protocol.json")
SPEC_HASH = "de6a0cacca44b813c7d438730cd21b2d844a243c9dafe5915c261b815acdf18b"
PRIMARY, REFERENCE = "direct_gain_c3s2", "w104_c3s2"
CONTROLS = prior.ARMS
POLICIES = {
    f"{gate}_{rule}_{q}": (gate, rule+"_"+q, pairs.REFS[q], f"{prev}_{rule}_incumbent_{q}", q)
    for q in RATIOS
    for gate, prev in (("direct", "positive"), ("aligned", "stable"))
    for rule in (pairs.RULES if gate == "direct" else ("gain",))
}
ARMS = (*CONTROLS, *POLICIES)
TESTS = len(POLICIES)*3*len(METRICS)
PRIOR_FIELDS = ("draw", "date", "arm", "pair", "selected", "reason", "accepted", "applied",
                *METRICS, "reference_yen")
FIELDS = (*PRIOR_FIELDS, "through", "proposal", "incumbent", "previous", "previous_accepted",
          "incumbent_changed", "identical", "early_pair", "late_pair",
          *(f"{a}_{b}" for a in ("base", "hold", "offer", "delta") for b in ("early", "late")))


def protocol():
    raw = SPEC.read_bytes()
    if sha256(raw).hexdigest() != SPEC_HASH:
        raise ValueError("direct pair protocol drift")
    prior.protocol()
    return json.loads(raw)


def support(tickets, halves):
    """All five tickets matter when the old and proposed swaps involve different seats."""
    old.validate_portfolio(tickets)
    edges = [edge for t in tickets for edge in combinations(sorted(t), 2)]
    return tuple(sum(counts[edge] for edge in edges) for counts in halves)


def decide(gate, x):
    if gate not in ("direct", "aligned"):
        raise ValueError("unknown decision rule")
    if x["identical"]:
        return "identical"
    a, b = x["delta_early"], x["delta_late"]
    if a <= 0 and b <= 0:
        return "neither"
    if a <= 0:
        return "early"
    if b <= 0:
        return "late"
    if gate == "aligned" and not x["early_pair"] == x["late_pair"] == x["pair"]:
        return "positions"
    return "accept"


def plans(parents, order, prefix, *, trace=None):
    halves = prior.blocks(prefix)
    details = []
    controls = prior.plans(parents, order, prefix, trace=details)
    lookup = {(r["group"], r["pair"]): r for r in details}
    result, cache = controls.copy(), {}

    def points(arm):
        if arm not in cache:
            cache[arm] = support(controls[arm]["tickets"], halves)
        return cache[arm]

    for arm, (gate, proposal, incumbent, previous, q) in POLICIES.items():
        base = pairs.BASES[q]
        pair = controls[proposal]["pair"]
        info = lookup[q, pair]
        hold, offer = (controls[k]["tickets"] for k in (incumbent, proposal))
        if set().union(*hold) != set().union(*offer):
            raise ValueError("35-number coverage changed")
        x = dict(through=len(prefix), pair=pair, early_pair=info["early_pair"],
                 late_pair=info["late_pair"], proposal=proposal, incumbent=incumbent,
                 previous=previous, previous_accepted=int(controls[previous]["reason"] == "accept"),
                 incumbent_changed=int(hold != controls[base]["tickets"]), identical=int(hold == offer))
        for i, half in enumerate(("early", "late")):
            b, h, p = (points(k)[i] for k in (base, incumbent, proposal))
            if p-b != info[half]:
                raise ValueError("proposal gain disagrees with stage 18")
            x.update({f"base_{half}": b, f"hold_{half}": h, f"offer_{half}": p, f"delta_{half}": p-h})
        reason = decide(gate, x)
        selected = proposal if reason == "accept" else incumbent
        if not x["incumbent_changed"] and x["previous_accepted"] != int(reason == "accept"):
            raise ValueError("unexpected change on a common baseline")
        result[arm] = dict(**x, reason=reason, selected=selected, tickets=controls[selected]["tickets"])
    if trace is not None:
        trace.extend(details)
    return result


def grade(layouts, actual):
    if tuple(layouts) != ARMS:
        raise ValueError("incomplete or misordered plans")
    scores = prior.grade({a: layouts[a] for a in CONTROLS}, actual)
    for arm, (gate, proposal, incumbent, previous, q) in POLICIES.items():
        x = layouts[arm]
        reason = decide(gate, x)
        selected = proposal if reason == "accept" else incumbent
        identical = int(layouts[proposal]["tickets"] == layouts[incumbent]["tickets"])
        if (x["reason"] != reason or x["selected"] != selected or x["tickets"] != layouts[selected]["tickets"]
                or x["pair"] != layouts[proposal]["pair"] or x["identical"] != identical
                or (x["proposal"], x["incumbent"], x["previous"]) != (proposal, incumbent, previous)
                or x["previous_accepted"] != scores[previous]["accepted"]
                or x["incumbent_changed"] != int(layouts[incumbent]["tickets"] != layouts[pairs.BASES[q]]["tickets"])
                or any(x["delta_"+k] != x["offer_"+k]-x["hold_"+k] for k in ("early", "late"))):
            raise ValueError("invalid direct decision")
        scores[arm] = dict(scores[selected], **{k: v for k, v in x.items() if k != "tickets"},
                           accepted=int(reason == "accept"),
                           applied=int(layouts[selected]["tickets"] != layouts[incumbent]["tickets"]))
    return scores


def replay(frames, rows):
    if not frames or len(frames) != len(rows)-START+1:
        raise ValueError("incomplete history")
    results, trace = [], []
    for n, frame in enumerate(frames, START):
        if frame["draw"] != n:
            raise ValueError("target index mismatch")
        choices = plans(frame["parents"], frame["order"], rows[:n-1], trace=trace)
        actual = rows[n-1]
        if actual["回別"] != f"第{n}回" or frame["date"] != actual["抽せん日"]:
            raise ValueError("target date mismatch")
        scores = grade(choices, actual)
        results.append({a: dict(draw=n, date=frame["date"], arm=a, **v) for a, v in scores.items()})
    return results, trace


def switch_counts(gains, losses, ties, k):
    """Counts of ways to draw k distinct dates, keyed by signed improvement."""
    values = gains, losses, ties, k
    if any(type(v) is not int or v < 0 for v in values) or k > gains+losses+ties:
        raise ValueError("invalid switch counts")
    ways = Counter()
    for a in range(max(0, k-losses-ties), min(k, gains)+1):
        for b in range(max(0, k-a-ties), min(k-a, losses)+1):
            ways[a-b] += comb(gains, a)*comb(losses, b)*comb(ties, k-a-b)
    if sum(ways.values()) != comb(gains+losses+ties, k):
        raise ValueError("sampling mass mismatch")
    return ways


def timing_check(rows):
    """Descriptive, conditional on this history. Only genuinely different layouts can switch."""
    metrics = {}
    _, proposal, hold, _, _ = POLICIES[PRIMARY]
    for metric in METRICS:
        observed = sum(r[PRIMARY][metric]-r[hold][metric] for r in rows)
        distribution, strata = Counter({0: 1}), []
        for changed in (0, 1):
            candidates = [r for r in rows if r[PRIMARY]["incumbent_changed"] == changed
                          and not r[PRIMARY]["identical"]]
            k = sum(r[PRIMARY]["applied"] for r in candidates)
            diff = Counter(r[proposal][metric]-r[hold][metric] for r in candidates)
            strata.append(dict(incumbent_changed=changed, n=len(candidates), k=k,
                               gains=diff[1], losses=diff[-1], ties=diff[0]))
            block = switch_counts(diff[1], diff[-1], diff[0], k)
            joint = Counter()
            for a, left in distribution.items():
                for b, right in block.items():
                    joint[a+b] += left*right
            distribution = joint
        total = sum(distribution.values())
        if not distribution[observed]:
            raise ValueError("impossible benchmark")
        below = sum(w for x, w in distribution.items() if x < observed)
        equal = distribution[observed]
        metrics[metric] = dict(observed=observed, mean=sum(x*w for x, w in distribution.items())/total,
                               below=below/total, equal=equal/total, above=(total-below-equal)/total,
                               counts={str(x): str(w) for x, w in sorted(distribution.items())},
                               total=str(total), strata=strata)
    return metrics


def contrast(left, right, test):
    diff = stats.compare(left, right, test=test)
    if test:
        for metric in METRICS:
            diff[metric]["adjusted"] = min(1., TESTS*diff[metric]["paired_p"])
    return diff


def summary(rows, *, test=False, group=None):
    if not rows or any(tuple(r) != ARMS for r in rows):
        raise ValueError("missing or misordered scores")
    seq = {a: [r[a] for r in rows] for a in ARMS}
    out = {a: stats.totals(seq[a]) for a in CONTROLS}
    for arm, (_, proposal, incumbent, previous, q) in POLICIES.items():
        if group is not None and q != group:
            continue
        items = seq[arm]
        n = sum(r["accepted"] for r in items)
        if n != sum(r["applied"] for r in items):
            raise ValueError("switch with no effect")
        out[arm] = dict(
            **stats.totals(items), accepted=n, skipped=len(rows)-n, applied=n,
            reasons=Counter(r["reason"] for r in items), proposal=proposal, incumbent=incumbent,
            previous=previous, newly_switched=[r["draw"] for r in items if r["accepted"] > r["previous_accepted"]],
            newly_held=[r["draw"] for r in items if r["accepted"] < r["previous_accepted"]],
            vs_hold=contrast(items, seq[incumbent], test), vs_propose=contrast(items, seq[proposal], test),
            vs_previous=contrast(items, seq[previous], test))
    return out


def summarize(rows, sha):
    protocol()
    if len(rows) != END-START+1 or any(r[a]["draw"] != n for n, r in enumerate(rows, START) for a in ARMS):
        raise ValueError("incomplete historical evaluation")
    slices = dict(all=rows, first_half=rows[:240], second_half=rows[240:])
    slices.update({f"quarter{i+1}": rows[120*i:120*(i+1)] for i in range(4)})
    slices.update({f"last_{n}": rows[-n:] for n in (104, 52, 26)})
    for name, omit in (("without307", (307,)), ("without583", (583,)), ("without_both", (307, 583))):
        slices[name] = [r for r in rows if r[PRIMARY]["draw"] not in omit]
    groups = {}
    for q in RATIOS:
        for label, flag in (("changed", 1), ("unchanged", 0)):
            key = label+"_"+q
            groups[key] = q
            slices[key] = [r for r in rows if r["direct_gain_"+q]["incumbent_changed"] == flag]
    sections = {key: dict(draws=[r[PRIMARY]["draw"] for r in seq], n=len(seq),
                          totals=summary(seq, test=key == "all", group=groups.get(key)))
                for key, seq in slices.items()}
    return dict(version=VERSION, primary=PRIMARY, reference=REFERENCE, source_sha256=sha,
                protocol_sha256=SPEC_HASH, comparisons=TESTS, tested_metrics=METRICS,
                sections=sections, timing_check=timing_check(rows), research_only=True,
                production_promotion=False)


def subset(rows, arms, fields):
    return [{k: r[a][k] for k in fields} for r in rows for a in arms]


def check_previous(folder, tables, scores, sha):
    for filename, generated in tables.items():
        with (folder/filename).open(encoding="utf-8-sig", newline="") as f:
            for row, expected in zip(generated, csv.DictReader(f), strict=True):
                if {k: str(v) if v is not None else "" for k, v in row.items()} != expected:
                    raise ValueError("stage 18 "+filename+" mismatch")
    controls = [{a: r[a] for a in CONTROLS} for r in scores]
    expected = json.loads((folder/"summary.json").read_text(encoding="utf-8"))
    snapshot = json.dumps(prior.summarize(controls, sha), allow_nan=False)
    if json.loads(snapshot) != expected:
        raise ValueError("stage 18 summary mismatch")


def save(frames, rows, sha, folder, check=None):
    scores, trace = replay(frames, rows)
    inputs = [dict(draw=f["draw"], date=f["date"], through=f["draw"]-1,
                   order=" ".join(map(str, f["order"])),
                   **{code: old.pack(f["parents"][code]) for code in "CS"}) for f in frames]
    tables = {"inputs.csv": inputs, "layouts.csv": [r[a] for r in scores for a in prior.CONTROLS],
              "halves.csv": trace, "decisions.csv": subset(scores, prior.POLICIES, PRIOR_FIELDS)}
    if check is not None:
        check_previous(check, tables, scores, sha)
    report = summarize(scores, sha)
    folder.mkdir(parents=True, exist_ok=False)
    for name, items in tables.items():
        old.timing.write_table(folder/name, items)
    old.timing.write_table(folder/"direct.csv", subset(scores, POLICIES, FIELDS))
    (folder/"summary.json").write_text(json.dumps(report, ensure_ascii=False, separators=(",", ":"),
                                                  allow_nan=False)+"\n", encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--check-stage18", type=Path)
    parser.add_argument("--verify-production", action="store_true")
    args = parser.parse_args()
    protocol()
    rows, sha = SOURCE()
    if len(rows) < END:
        raise ValueError("insufficient history")
    rows = rows[:END]
    frames = old.rebuild(rows, check=args.verify_production)[old.timing.WINDOW:]
    if SOURCE()[1] != sha:
        raise ValueError("source changed")
    report = save(frames, rows, sha, args.out_dir, args.check_stage18)
    print(json.dumps(report["sections"]["all"]["totals"][PRIMARY], ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()
