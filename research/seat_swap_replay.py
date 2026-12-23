"""Compare layouts of the same 35 numbers, strictly before each completed draw."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

import numpy as np

from balanced_uniform_portfolio import validate_portfolio
from production_pair_ridge import WARMUP, pair_plans, replace_pair, fixed_tickets
from production_roi_cash35_v2 import training_arrays_from_canonical_rows
from production_roi_cooccurrence35_v4 import candidate_from_canonical_rows
import production_subset32 as subset
from production_ticket_geometry35 import verify_source
from research.exclusion_pair_replay import fair_win_rate, upper_tail
from research.roi_cash_cooccurrence_v4 import refine_cooccurrence
from research.subset32_draw_replay import evaluate

VERSION = "disjoint35-swap-study-v1"
PRIMARY = "swap1"
ARMS = ("fixed", PRIMARY, "swap2", "swap4", "co2", "refit", "shuffle")
WINDOW = 104
HALF = WINDOW//2
L, R = np.triu_indices(35, 1)
CROSS = (L//7 != R//7)
L, R = L[CROSS], R[CROSS]
A, B = L//7, R//7


def win(hits, bonuses):
    return (hits >= 4) | ((hits == 3) & (bonuses >= 1))


def counts(seats, main, bonus):
    groups = np.asarray(seats, dtype=int).reshape(5, 7)-1
    return main[:, groups].sum(axis=2).T, bonus[:, groups].sum(axis=2).T


def swap_scores(seats, main, bonus):
    """Score all 490 inter-ticket exchanges, counting each past draw only once."""
    hits, extra = counts(seats, main, bonus)
    flat = np.asarray(seats).reshape(35)-1
    left, right = flat[L], flat[R]
    change = main[:, right].T.astype(int) - main[:, left].T
    change_b = bonus[:, right].T.astype(int) - bonus[:, left].T
    pa, pb = hits[A]+change, hits[B]-change
    ba, bb = extra[A]+change_b, extra[B]-change_b
    prev = win(hits, extra)
    other = prev.sum(axis=0) - prev[A] - prev[B]
    after = (other > 0) | win(pa, ba) | win(pb, bb)
    delta = (after.astype(int) - prev.any(axis=0)).reshape(len(L), 2, HALF).sum(axis=2)
    ge4 = hits >= 4
    extra4 = (ge4.sum(axis=0)-ge4[A]-ge4[B] > 0) | (pa >= 4) | (pb >= 4)
    return delta, extra4.sum(axis=1)


def limited(start, main, bonus):
    """Snapshot the same greedy path at 1/2/4 exchanges. Stop if either half stalls."""
    validate_portfolio(start)
    if main.shape != bonus.shape or main.shape[1:] != (37,) or len(main) < WINDOW:
        raise ValueError("104 completed draws required")
    main, bonus = main[-WINDOW:], bonus[-WINDOW:]
    seats = np.array(start, dtype=int).reshape(-1)
    path, snapshots = [], {}
    stopped = False
    for cap in (1, 2, 4):
        while not stopped and len(path) < cap:
            delta, ge4 = swap_scores(seats, main, bonus)
            floor = delta.min(axis=1)
            # Highest worst half, then total prize draws, then >=4 draws, then first seat pair.
            best = int(np.lexsort((np.arange(len(L)), -ge4, -delta.sum(axis=1), -floor))[0])
            if floor[best] <= 0:
                stopped = True
                break
            i, j = int(L[best]), int(R[best])
            path.append([int(seats[i]), int(seats[j])])
            seats[i], seats[j] = seats[j], seats[i]
        tickets = [tuple(sorted(map(int, row))) for row in seats.reshape(5, 7)]
        snapshots[f"swap{cap}"] = (tickets, len(path), list(path))
    return snapshots


def plans(prefix, main, bonus, payouts, pair):
    """Source and feature matrices must all stop immediately before the target."""
    if not (WARMUP <= len(prefix) == len(main) == len(bonus) == len(payouts)):
        raise ValueError("unaligned layout prefix")
    target = len(prefix)+1
    initial = subset.rank_prefix(main)
    _, order, _, _ = subset.resolve_layout_rank(prefix, initial)
    original = candidate_from_canonical_rows(prefix, order)[0]
    start = fixed_tickets(order, pair, original)[0]
    ranking, _ = replace_pair(order, pair)
    result = {"fixed": (start, 0, [])}
    result.update(limited(start, main, bonus))
    co, meta = refine_cooccurrence(main, bonus, payouts, ranking, start=start)
    result["co2"] = (co, meta["swaps"], None)
    # A missing payout is never imputed. Block just the full refit if its initial group collides.
    fresh = None if subset.unawarded_matches(prefix, ranking) else candidate_from_canonical_rows(
        prefix, ranking)[0]
    result["refit"] = (fresh, None, None)
    def key(n):
        return hashlib.sha256(f"{VERSION}|shuffle|{target}|{n}".encode()).digest()
    order35 = sorted(ranking[:35], key=key)
    result["shuffle"] = ([tuple(sorted(order35[j:j+7])) for j in range(0, 35, 7)], None, None)
    for tickets, _, _ in result.values():
        if tickets is not None:
            validate_portfolio(tickets)
            if set(range(1, 38)).difference(*tickets) != set(pair):
                raise ValueError("comparison changed selected numbers")
    return result


def pack(tickets):
    return "|".join(" ".join(f"{n:02d}" for n in row) for row in tickets)


def score_draw(i, date, arms, main, bonus, actual):
    start = arms["fixed"][0]
    records = []
    for arm in ARMS:
        tickets, swaps, moves = arms[arm]
        scored = evaluate(tickets, actual)
        row = dict(draw=i+1, date=date, arm=arm, swaps=swaps,
                   path=None if moves is None else json.dumps(moves, separators=(",", ":")),
                   tickets=None, changed_groups=None, fit_first=None, fit_last=None, max_main=None)
        if tickets is not None:
            fit = win(*counts(tickets, main[-WINDOW:], bonus[-WINDOW:])).any(axis=0)
            top = max(len(set(t).intersection(map(int, actual["本数字"].split()))) for t in tickets)
            row.update(tickets=pack(tickets), changed_groups=5-len(set(start).intersection(tickets)),
                       fit_first=int(fit[:HALF].sum()), fit_last=int(fit[HALF:].sum()), max_main=top)
        row.update(scored)
        records.append(row)
    return records


def replay(rows):
    if len(rows) <= WARMUP:
        raise ValueError("insufficient completed outcomes")
    main, bonus, payouts = training_arrays_from_canonical_rows(rows)
    records = []
    for i, _, pair, _ in pair_plans(main, bonus):
        arms = plans(rows[:i], main[:i], bonus[:i], payouts[:i], pair)
        records.extend(score_draw(i, rows[i]["抽せん日"], arms, main[:i], bonus[:i], rows[i]))
    return records


def source():
    path = Path("loto7.csv")
    raw = path.read_bytes()
    rows = list(csv.DictReader(raw.decode("utf-8-sig").splitlines()))
    verify_source(path, Path("loto7_agent_output/source_validation.json"), len(rows))
    if path.read_bytes() != raw:
        raise ValueError("source changed during verification")
    return rows, hashlib.sha256(raw).hexdigest()


def reference_check(records, path):
    """A post-run equality check. The earlier study never feeds the optimizer."""
    with Path(path).open(encoding="utf-8-sig", newline="") as src:
        reference = [row for row in csv.DictReader(src) if row["arm"] == "ridge"]
    for name, before in (("fixed", "fixed"), ("refit", "v4")):
        group = [r for r in records if r["arm"] == name]
        for r, past in zip(group, reference, strict=True):
            if (str(r["draw"]) != past["draw"] or r["date"] != past["date"]
                    or (r["tickets"] or "") != past[before+"_tickets"]
                    or (r["ticket_grades"] or "") != past[before+"_ticket_grades"]):
                raise ValueError(f"layout replay mismatch at {r['draw']} {name}")


def summarize(records):
    groups = {k: [r for r in records if r["arm"] == k] for k in ARMS}
    base = groups["fixed"]
    n = len(base)
    if not n or len(records) != n*len(ARMS):
        raise ValueError("incomplete comparison")
    draws = list(range(base[0]["draw"], base[0]["draw"]+n))
    if any([r["draw"] for r in group] != draws for group in groups.values()):
        raise ValueError("misaligned draws")
    if any(r["any_prize"] is None for r in base):
        raise ValueError("missing production baseline")
    out = dict(first=draws[0], last=draws[-1], start=base[0]["date"], end=base[-1]["date"], draws=n)
    for arm, group in groups.items():
        matched = [(r, b) for r, b in zip(group, base, strict=True) if r["any_prize"] is not None]
        if any(r["excluded_pair"] != b["excluded_pair"] or r["date"] != b["date"] for r, b in matched):
            raise ValueError("not the same 35 numbers or draw")
        size = len(matched)
        def avg(value):
            return value/size if size else None
        def total(key):
            return sum(r[key] for r, _ in matched)
        wins = total("any_prize")
        gained = sum(r["any_prize"] > b["any_prize"] for r, b in matched)
        lost = sum(r["any_prize"] < b["any_prize"] for r, b in matched)
        fit = sum(r["fit_first"]+r["fit_last"] for r, _ in matched)
        fit_gain = sum(r["fit_first"]+r["fit_last"]-b["fit_first"]-b["fit_last"] for r, b in matched)
        metrics = dict(
            generated=size, held=n-size, wins=wins, win_rate=avg(wins),
            ge3=total("main_ge3"), ge4=total("main_ge4"), ge5=total("main_ge5"),
            max_main_histogram=[sum(r["max_main"] == k for r, _ in matched) for k in range(8)],
            match3_missed_bonus=sum(r["max_main"] == 3 and not r["any_prize"] for r, _ in matched),
            changed_draws=sum(r["changed_groups"] > 0 for r, _ in matched),
            all_groups_changed=sum(r["changed_groups"] == 5 for r, _ in matched),
            avg_swaps=avg(total("swaps")) if all(r["swaps"] is not None for r, _ in matched) else None,
            past_104_rate=avg(fit/WINDOW), past_difference=avg(fit_gain/WINDOW),
            same_draw_base_wins=sum(b["any_prize"] for _, b in matched),
            gained=gained, lost=lost, both=wins-gained, neither=size-wins-lost,
            win_difference=avg(gained-lost),
            fit_gain_not_repeated=bool(fit_gain > 0 and gained <= lost),
            reference_yen=(total("reference_yen") if size and all(
                r["reference_yen"] is not None for r, _ in matched) else None))
        if size == n:
            upper = upper_tail(wins, n, fair_win_rate())
            metrics["fair_upper_tail"] = upper
            if arm != "fixed":
                metrics["bonferroni_six"] = min(1., upper*(len(ARMS)-1))
        out[arm] = metrics
    return out


def report(records, digest):
    full = summarize(records)
    summary = dict(version=VERSION, primary=PRIMARY, baseline="fixed", source_sha256=digest,
                   any_prize_fair_rate=fair_win_rate(), historical_only=True,
                   future_observations=0, production_promotion=False, all=full)
    for k in (26, 52, 104):
        if full["draws"] >= k:
            summary[f"last_{k}"] = summarize(records[-len(ARMS)*k:])
    if full["draws"] > 104:
        summary["before_last_104"] = summarize(records[:-len(ARMS)*104])
    return summary


def save(records, digest, out):
    summary = report(records, digest)
    out.mkdir(parents=True, exist_ok=False)
    with (out/"layouts.csv").open("x", encoding="utf-8-sig", newline="") as dst:
        writer = csv.DictWriter(dst, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)
    with (out/"summary.json").open("x", encoding="utf-8") as dst:
        json.dump(summary, dst, ensure_ascii=False, indent=2, allow_nan=False)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--check-pairs", type=Path)
    args = parser.parse_args()
    if args.out_dir.exists():
        raise FileExistsError(args.out_dir)
    rows, digest = source()
    data = replay(rows)
    if args.check_pairs:
        reference_check(data, args.check_pairs)
    if source()[1] != digest:
        raise ValueError("source changed during replay")
    summary = save(data, digest, args.out_dir)
    for arm in ARMS:
        stats = summary["all"][arm]
        print(arm, stats["wins"], "/", stats["generated"], "held", stats["held"])


if __name__ == "__main__":
    main()
