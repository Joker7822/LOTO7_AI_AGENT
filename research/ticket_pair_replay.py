"""Stage 17. Choose two positions before a draw and audit pool vs split losses."""
import argparse
from collections import Counter
import csv
from hashlib import sha256
from itertools import combinations
import json
from math import comb
from pathlib import Path

import numpy as np

from research import pair_window_replay as prior

old, split = prior.old, prior.prior
FIRST, LAST, START, END = prior.FIRST, prior.LAST, prior.START, prior.END
SOURCE, METRICS = prior.SOURCE, prior.METRICS
VERSION, WINDOW = "ticket-pair-selection-v1", 104
SPEC = Path(__file__).with_name("ticket_pair_protocol.json")
SPEC_HASH = "e951c4951d3aa7bd0788df2316e42a2b4e89bb41781de2b5793e22eab3f2bff9"
GROUPS = (*prior.RATIOS, "current")
BASES = dict(c3s2="alternate_c3s2", c2s3="alternate_c2s3", current="current")
REFS = dict(c3s2="w104_c3s2", c2s3="w104_c2s3", current="current")
CONTROLS = tuple(prior.CONTROLS)
PRIMARY, REFERENCE = "gain_c3s2", REFS["c3s2"]
PAIRS = {f"{i+1}{j+1}": (i, j) for i, j in combinations(range(5), 2)}
SELECTORS = ("gain", "rank")
RULES = (*SELECTORS, *("p"+p for p in PAIRS))
ARM_GROUP = {r+"_"+q: q for q in GROUPS for r in RULES}
ARMS = (*CONTROLS, *ARM_GROUP)
TESTS = len(ARM_GROUP) * len(METRICS)
THRESHOLDS = (5, 6)
REASONS = ("impossible", "pair_miss", "split_miss", "retained", "rebuilt")
# Each row lists the within-ticket edges of one canonical 7+7 partition.
EDGES = tuple(combinations(range(14), 2))
INCIDENCE = np.ascontiguousarray(
    np.stack([split.LEFT[:, i] == split.LEFT[:, j] for i, j in EDGES], axis=1), dtype=np.int16
)
INCIDENCE.setflags(write=False)


def protocol():
    raw = SPEC.read_bytes()
    if sha256(raw).hexdigest() != SPEC_HASH:
        raise ValueError("ticket pair protocol drift")
    return json.loads(raw)


def candidate(tickets, pair, ranks, counts):
    """One pair. Score before seeing the draw, without changing the 35 numbers."""
    i, j = PAIRS[pair]
    pool = sorted(tickets[i]+tickets[j])
    weights = np.array([counts[pool[a], pool[b]] for a, b in EDGES], dtype=np.int16)
    points = INCIDENCE @ weights  # 42 edges x at most 104, fits int16
    original = np.array([n in tickets[i] for n in pool], dtype=np.int16)
    overlap = split.LEFT @ original
    moved = 2*np.minimum(overlap, 7-overlap)
    base_ids = np.flatnonzero(moved == 0)
    if len(base_ids) != 1:
        raise ValueError("ambiguous initial split")
    before = int(points[base_ids[0]])
    tied = np.flatnonzero(points == points.max())
    idx = int(tied[np.argmin(moved[tied])])
    mask = split.LEFT[idx] if overlap[idx] >= 4 else 1-split.LEFT[idx]
    layout = list(tickets)
    layout[i] = tuple(n for n, v in zip(pool, mask, strict=True) if v)
    layout[j] = tuple(n for n, v in zip(pool, mask, strict=True) if not v)
    old.validate_portfolio(layout)
    return dict(tickets=tuple(layout), pair=pair, split=idx+1, before=before, score=int(points[idx]),
                gain=int(points[idx])-before, tied=len(tied), moved=int(moved[idx]),
                rank_sum=sum(ranks[n] for n in pool))


def select(menu):
    if set(menu) != set(PAIRS):
        raise ValueError("incomplete menu")

    def cost(p):
        x = menu[p]
        return -x["gain"], x["moved"], p

    return dict(gain=min(menu, key=cost),
                rank=min(menu, key=lambda p: (menu[p]["rank_sum"], *cost(p))))


def plans(parents, order, prefix):
    """Return only pre-draw quantities. The target is not a parameter."""
    if WINDOW != split.refill.WINDOW or len(prefix) < max(prior.WINDOWS)+1:
        raise ValueError("invalid pair history length")
    controls, _, _ = prior.plans(parents, order, prefix)
    layouts = {a: controls[a] for a in CONTROLS}
    ranks = {int(n): k for k, n in enumerate(order, 1)}
    counts = split.refill.pair_counts(prefix)
    for q in GROUPS:
        base = layouts[BASES[q]]
        menu = {p: candidate(base["tickets"], p, ranks, counts) for p in PAIRS}
        if q != "current":
            previous = layouts[REFS[q]]["tickets"]
            chosen = legacy_pair(base)
            expected = menu[chosen]["tickets"] if chosen else base["tickets"]
            if expected != previous:
                raise ValueError("stage 16 pair mismatch")
        for rule, p in select(menu).items():
            layouts[rule+"_"+q] = menu[p]
        for p, item in menu.items():
            layouts["p"+p+"_"+q] = item
    return layouts


def legacy_pair(base):
    if base["edits"].count(0) == 3 and split.third.third(base):
        return "".join(str(i) for i, m in enumerate(base["edits"], 1) if m)
    return ""


def grade(layouts, actual):
    if tuple(layouts) != ARMS:
        raise ValueError("missing or misordered layouts")
    result = {}
    numbers, extras = old.nums(actual["本数字"]), old.nums(actual["ボーナス数字"])
    main, bonus = set(numbers), set(extras)
    if (len(numbers) != 7 or len(extras) != 2 or len(main | bonus) != 9
            or not (main | bonus) <= set(range(1, 38))):
        raise ValueError("invalid outcome")
    for a, p in layouts.items():
        tickets = p["tickets"]
        if a in ARM_GROUP:
            base = layouts[BASES[ARM_GROUP[a]]]
            eligible = 1
        else:
            base = layouts[split.reference(a)]
            eligible = int(bool(legacy_pair(base)))
        v = old.evaluate(tickets, actual)
        result[a] = dict(tickets=old.pack(tickets), eligible=eligible, moved=split.third.distance(p, base),
                         changed=int(tickets != base["tickets"]),
                         main_ge6=int(max(len(main.intersection(t)) for t in tickets) >= 6), **v)
    return result


def successful_splits(hits, threshold):
    """A qualifying side is unique for thresholds 5 and 6 since at most 7 mains occur."""
    if not 0 <= hits <= 7 or threshold not in THRESHOLDS:
        raise ValueError("invalid pool or threshold")
    return sum(comb(hits, n)*comb(14-hits, 7-n) for n in range(threshold, hits+1))


def diagnosis(layouts, scores, actual, draw):
    """After scoring only. Masks of feasible pairs may never be used by selectors."""
    main = set(old.nums(actual["本数字"]))
    records = []
    for q in GROUPS:
        base = layouts[BASES[q]]
        legacy = legacy_pair(base)
        initial = [len(main.intersection(t)) for t in base["tickets"]]
        chosen = {rule: layouts[rule+"_"+q]["pair"] for rule in SELECTORS}
        for pair, (i, j) in PAIRS.items():
            arm = "p"+pair+"_"+q
            item = layouts[arm]
            pool = initial[i]+initial[j]
            kept = max(v for k, v in enumerate(initial) if k not in (i, j))
            new = max(len(main.intersection(item["tickets"][k])) for k in (i, j))
            v = dict(draw=draw, group=q, through=draw-1, legacy=legacy,
                     **{k: x for k, x in item.items() if k != "tickets"},
                     pick_gain=int(pair == chosen["gain"]), pick_rank=int(pair == chosen["rank"]),
                     pool_hits=pool, kept_max=kept, rebuilt_max=new)
            for m in THRESHOLDS:
                if int(max(kept, new) >= m) != scores[arm][f"main_ge{m}"]:
                    raise ValueError("inconsistent split score")
                v[f"split_ge{m}"] = successful_splits(pool, m)
                v[f"all_ge{m}"] = split.COUNT if kept >= m else v[f"split_ge{m}"]
            records.append(v)
    return records


def replay(frames, rows):
    if not frames or len(frames) != len(rows)-START+1:
        raise ValueError("incomplete history")
    results, trace = [], []
    for d, frame in enumerate(frames, START):
        if frame["draw"] != d:
            raise ValueError("target index mismatch")
        layouts = plans(frame["parents"], frame["order"], rows[:d-1])
        actual = rows[d-1]
        if actual["回別"] != f"第{d}回" or actual["抽せん日"] != frame["date"]:
            raise ValueError("target date mismatch")
        scores = grade(layouts, actual)
        results.append({a: dict(draw=d, date=frame["date"], arm=a, **v) for a, v in scores.items()})
        trace.extend(diagnosis(layouts, scores, actual, d))
    return results, trace


def summary(rows, *, test=False):
    if not rows or any(set(r) != set(ARMS) for r in rows):
        raise ValueError("incomplete scores")
    values = {}
    for a in ARMS:
        seq = [r[a] for r in rows]
        t = prior.totals(seq)
        if a in ARM_GROUP:
            ref = REFS[ARM_GROUP[a]]
            diff = prior.compare(seq, [r[ref] for r in rows], test=test)
            if test:
                for k in METRICS:
                    diff[k]["adjusted"] = min(1., diff[k]["paired_p"]*TESTS)
            t.update(reference=ref, vs_reference=diff)
        values[a] = t
    return values


def opportunities(menus, threshold):
    """Count draws, not candidate tickets. Hindsight bounds are never rankings."""
    key = f"all_ge{threshold}"
    counts = {rule: Counter({k: 0 for k in REASONS}) for rule in RULES}
    potential, pool, upper, total = [], [], [], 0
    for menu in menus:
        if tuple(x["pair"] for x in menu) != tuple(PAIRS):
            raise ValueError("pair coverage")
        d = menu[0]["draw"]
        possible = any(x[key] for x in menu)
        if possible:
            upper.append(d)
        if any(x["pool_hits"] >= threshold for x in menu):
            pool.append(d)
        if any(max(x["kept_max"], x["rebuilt_max"]) >= threshold for x in menu):
            potential.append(d)
        total += sum(x[key] for x in menu)
        for x in menu:
            if x["kept_max"] >= threshold:
                reason = "retained"
            elif x["rebuilt_max"] >= threshold:
                reason = "rebuilt"
            elif x["pool_hits"] >= threshold:
                reason = "split_miss"
            else:
                reason = "pair_miss" if possible else "impossible"
            counts["p"+x["pair"]][reason] += 1
            for rule in SELECTORS:
                if x["pick_"+rule]:
                    counts[rule][reason] += 1
    if any(sum(v.values()) != len(menus) for v in counts.values()):
        raise ValueError("selector coverage")
    return dict(pool_draws=pool, any_split_draws=upper, any_preselected_draws=potential,
                uniform_mean=total/(len(PAIRS)*split.COUNT), successful=total, outcomes=counts)


def diagnostics(trace, rows):
    if len(trace) != len(rows)*len(GROUPS)*len(PAIRS):
        raise ValueError("incomplete opportunities")
    by_draw = {}
    for x in trace:
        by_draw.setdefault((x["group"], x["draw"]), []).append(x)
    output = {}
    for q in GROUPS:
        menus = [by_draw[q, r[PRIMARY]["draw"]] for r in rows]
        eligible = [i for i, menu in enumerate(menus) if menu[0]["legacy"]]
        audit = dict(eligible=len(eligible), selection={})
        for m in THRESHOLDS:
            k = f"main_ge{m}"
            v = opportunities(menus, m)
            for name, counts in v["outcomes"].items():
                if counts["retained"]+counts["rebuilt"] != sum(r[name+"_"+q][k] for r in rows):
                    raise ValueError("outcomes disagree with scores")
            audit[k] = v
        for rule in SELECTORS:
            picks = [next(x["pair"] for x in menu if x["pick_"+rule]) for menu in menus]
            detail = dict(frequency=Counter(picks))
            if q != "current":
                same = [i for i in eligible if picks[i] == menus[i][0]["legacy"]]
                for label, ix in (("same", same), ("different", sorted(set(eligible)-set(same))),
                                  ("expanded", sorted(set(range(len(rows)))-set(eligible)))):
                    left = [rows[i][rule+"_"+q] for i in ix]
                    right = [rows[i][REFS[q]] for i in ix]
                    detail[label] = dict(n=len(ix), candidate=prior.totals(left) if ix else None,
                                         reference=prior.totals(right) if ix else None)
                    if label == "same" and any(a["tickets"] != b["tickets"] for a, b in zip(left, right)):
                        raise ValueError("same pair produced different layouts")
            audit["selection"][rule] = detail
        output[q] = audit
    return output


def summarize(rows, trace, sha):
    protocol()
    if (len(rows) != END-START+1 or any(r[a]["draw"] != d for d, r in enumerate(rows, START) for a in ARMS)):
        raise ValueError("incomplete historical evaluation")
    slices = dict(all=rows, without307=[r for r in rows if r[PRIMARY]["draw"] != 307],
                  first_half=rows[:240], second_half=rows[240:])
    slices.update({f"quarter{i+1}": rows[120*i:120*(i+1)] for i in range(4)})
    slices.update({f"last_{n}": rows[-n:] for n in (104, 52, 26)})
    sections = {}
    for key, seq in slices.items():
        start, end = seq[0][PRIMARY], seq[-1][PRIMARY]
        sections[key] = dict(first=start["draw"], last=end["draw"], start=start["date"], end=end["date"],
                             n=len(seq), totals=summary(seq, test=key == "all"))
    subsets = {}
    for q in prior.RATIOS:
        for label, flag in (("eligible", 1), ("expanded", 0)):
            seq = [r for r in rows if r[REFS[q]]["eligible"] == flag]
            sub = summary(seq)
            arms = (BASES[q], REFS[q], *(rule+"_"+q for rule in RULES))
            subsets[label+"_"+q] = dict(n=len(seq), totals={a: sub[a] for a in arms})
    return dict(version=VERSION, primary=PRIMARY, reference=REFERENCE, source_sha256=sha,
                protocol_sha256=SPEC_HASH, comparisons=TESTS, tested_metrics=METRICS, sections=sections,
                subsets=subsets, diagnostics=diagnostics(trace, rows), research_only=True,
                production_promotion=False)


def check_previous(folder, inputs, results):
    with (folder/"inputs.csv").open(encoding="utf-8-sig", newline="") as f:
        for a, b in zip(inputs, csv.DictReader(f), strict=True):
            if {k: str(v) for k, v in a.items()} != b:
                raise ValueError("stage 16 inputs differ")
    with (folder/"layouts.csv").open(encoding="utf-8-sig", newline="") as f:
        expected = (r for r in csv.DictReader(f) if r["arm"] in CONTROLS)
        observed = (r[a] for r in results for a in CONTROLS)
        for a, b in zip(observed, expected, strict=True):
            if any(b[k] != (str(v) if v is not None else "") for k, v in a.items()):
                raise ValueError("stage 16 scoring or tickets changed")


def save(frames, rows, sha, folder, check=None):
    scores, trace = replay(frames, rows)
    report = summarize(scores, trace, sha)
    inputs = [dict(draw=f["draw"], date=f["date"], through=f["draw"]-1,
                   order=" ".join(map(str, f["order"])),
                   **{code: old.pack(f["parents"][code]) for code in "CS"}) for f in frames]
    if check is not None:
        check_previous(check, inputs, scores)
    folder.mkdir(parents=True, exist_ok=False)
    old.timing.write_table(folder/"inputs.csv", inputs)
    old.timing.write_table(folder/"pairs.csv", trace)
    old.timing.write_table(folder/"layouts.csv", [r[a] for r in scores for a in ARMS])
    (folder/"summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2,
                                                  allow_nan=False)+"\n", encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--check-stage16", type=Path)
    parser.add_argument("--verify-production", action="store_true")
    args = parser.parse_args()
    rows, sha = SOURCE()
    if len(rows) < END:
        raise ValueError("insufficient history")
    rows = rows[:END]
    frames = old.rebuild(rows, check=args.verify_production)[old.timing.WINDOW:]
    if SOURCE()[1] != sha:
        raise ValueError("source changed")
    report = save(frames, rows, sha, args.out_dir, args.check_stage16)
    print(json.dumps(report["sections"]["all"]["totals"][PRIMARY], ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()
