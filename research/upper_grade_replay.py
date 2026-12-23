"""Research-only upper-tier and cash comparison on the same 35 labels per draw."""
import argparse
import csv
import json
from collections import Counter
from math import comb
from pathlib import Path

import numpy as np

from balanced_uniform_portfolio import validate_portfolio
from production_pair_ridge import WARMUP, pair_plans, fixed_tickets
from production_roi_cash35_v2 import training_arrays_from_canonical_rows
from production_roi_cooccurrence35_v4 import candidate_from_canonical_rows
import production_subset32 as subset
from research import seat_swap_replay as previous
from research.roi_cash_agent_v2 import _public_cash
from research.subset32_draw_replay import evaluate
from research.exclusion_pair_replay import upper_tail, fair_win_rate

VERSION = "upper-grade-paired-v1"
PRIMARY = "joint"
STRATEGIES = ("four", "five", PRIMARY)
ARMS = ("fixed", "swap2", *STRATEGIES, "gated")
METRICS = ("any_prize", "main_ge4", "main_ge5", "capped_yen")
WIN, FOUR, FIVE, CASH = range(4)
WINDOW, HALF, CAP = 104, 52, 10_000
L, R, A, B = previous.L, previous.R, previous.A, previous.B


def half_totals(data):
    return data.reshape(*data.shape[:-1], 2, HALF).sum(axis=-1, dtype=np.float64)


def training(seats, main, bonus, payouts):
    """Two 52-draw blocks, four outcomes. Sum tickets before capping the portfolio."""
    hits, bh = previous.counts(seats, main, bonus)
    cash = _public_cash(hits, bh, payouts, CAP)
    if not np.isfinite(cash).all():
        raise ValueError("unknown training payout for a held ticket")
    values = [previous.win(hits, bh).any(axis=0), (hits >= 4).any(axis=0),
              (hits >= 5).any(axis=0), np.minimum(cash.sum(axis=0), CAP)]
    return np.stack([half_totals(v) for v in values])


def changes(seats, main, bonus, payouts):
    """All exchanges, metric and half. Missing historical awards disqualify a move."""
    if main.shape != (WINDOW, 37) or bonus.shape != main.shape or payouts.shape != (WINDOW, 7):
        raise ValueError("expected two 52-draw training blocks")
    hits, bh = previous.counts(seats, main, bonus)
    flat = np.array(seats, dtype=int).reshape(-1)-1
    leave, enter = flat[L], flat[R]
    dh = main[:, enter].T.astype(int) - main[:, leave].T
    db = bonus[:, enter].T.astype(int) - bonus[:, leave].T
    ha, hb = hits[A]+dh, hits[B]-dh
    ba, bb = bh[A]+db, bh[B]-db

    def difference(old, left, right):
        untouched = old.sum(axis=0) - old[A] - old[B]
        combined = (untouched > 0) | left | right
        return half_totals(combined) - half_totals(old.any(axis=0))

    cash = _public_cash(hits, bh, payouts, CAP)
    if not np.isfinite(cash).all():
        raise ValueError("unknown training payout for a held ticket")
    replaced = (cash.sum(axis=0)-cash[A]-cash[B]
                + _public_cash(ha, ba, payouts, CAP) + _public_cash(hb, bb, payouts, CAP))
    return np.stack([
        difference(previous.win(hits, bh), previous.win(ha, ba), previous.win(hb, bb)),
        difference(hits >= 4, ha >= 4, hb >= 4),
        difference(hits >= 5, ha >= 5, hb >= 5),
        half_totals(np.minimum(replaced, CAP)) - half_totals(np.minimum(cash.sum(axis=0), CAP)),
    ], axis=1)


def choose(delta, strategy):
    """The joint arm protects all four metrics in each half, with a strict upper-tier gain."""
    valid = np.isfinite(delta).all(axis=(1, 2))
    totals = delta.sum(axis=2)
    if strategy == PRIMARY:
        valid &= (delta >= 0).all(axis=(1, 2))
        high = delta[:, FOUR]+delta[:, FIVE]
        priorities = [high.min(axis=1), high.sum(axis=1), totals[:, FIVE],
                      totals[:, WIN], totals[:, CASH]]
    elif strategy in ("four", "five"):
        k, other = (FOUR, FIVE) if strategy == "four" else (FIVE, FOUR)
        high = delta[:, k]
        priorities = [high.sum(axis=1), high.min(axis=1), totals[:, other],
                      totals[:, WIN], totals[:, CASH]]
    else:
        raise ValueError("unknown strategy")
    eligible = np.flatnonzero(valid & (high.sum(axis=1) > 0))
    if not eligible.size:
        return None
    # The smallest canonical seat pair breaks exact ties.
    keys = [eligible, *[-p[eligible] for p in reversed(priorities)]]
    return int(eligible[np.lexsort(tuple(keys))[0]])


def paths(start, main, bonus, payouts):
    validate_portfolio(start)
    if not (len(main) == len(bonus) == len(payouts) >= WINDOW):
        raise ValueError("unaligned training history")
    window = (main[-WINDOW:], bonus[-WINDOW:], payouts[-WINDOW:])
    initial = np.array(start, dtype=int).reshape(-1)
    first = changes(initial, *window)
    result = {}
    for strategy in STRATEGIES:
        seats = initial.copy()
        moves = []
        for step in range(2):
            delta = first if step == 0 else changes(seats, *window)
            index = choose(delta, strategy)
            if index is None:
                break
            i, j = L[index], R[index]
            moves.append([int(seats[i]), int(seats[j])])
            seats[i], seats[j] = seats[j], seats[i]
        layout = [tuple(sorted(map(int, t))) for t in seats.reshape(5, 7)]
        result[strategy] = (layout, moves)
    return result


def gate_open(differences):
    """Only previously *scored* next draws can open the gate, no in-sample scores."""
    tail = differences[-WINDOW:]
    if len(tail) != WINDOW or any(row is None for row in tail):
        return False
    total = np.asarray(tail, dtype=np.int64).sum(axis=0)
    return bool((total >= 0).all() and total[FOUR]+total[FIVE] > 0)


def decisions(prefix, main, bonus, payouts, pair, prior_differences):
    if not (WARMUP <= len(prefix) == len(main) == len(bonus) == len(payouts)):
        raise ValueError("unaligned prediction prefix")
    _, order, _, _ = subset.resolve_layout_rank(prefix, subset.rank_prefix(main))
    base = candidate_from_canonical_rows(prefix, order)[0]
    start = fixed_tickets(order, pair, base)[0]
    prev, _, moves = previous.limited(start, main, bonus)["swap2"]
    result = {"fixed": (start, []), "swap2": (prev, moves)}
    result.update(paths(start, main, bonus, payouts))
    result["gated"] = result[PRIMARY] if gate_open(prior_differences) else result["fixed"]
    for tickets, steps in result.values():
        validate_portfolio(tickets)
        if len(steps) > 2 or set(range(1, 38)).difference(*tickets) != set(pair):
            raise ValueError("changed the seat budget or excluded pair")
    return result


def outcomes(i, row, layouts, history, bonus, payouts, enabled):
    results = {}
    prior = [a[-WINDOW:] for a in (history, bonus, payouts)]
    for name, (tickets, moves) in layouts.items():
        r = dict(draw=i+1, date=row["抽せん日"], arm=name, tickets=previous.pack(tickets),
                 swaps=len(moves), path=json.dumps(moves, separators=(",", ":")),
                 gate_enabled=int(enabled), changed=int(tickets != layouts["fixed"][0]))
        r.update(evaluate(tickets, row))
        r["capped_yen"] = None if r["reference_yen"] is None else min(r["reference_yen"], CAP)
        r["max_main"] = max(len(set(t).intersection(map(int, row["本数字"].split()))) for t in tickets)
        score = training(tickets, *prior)
        for k, metric in enumerate(METRICS):
            for h, label in enumerate(("early", "recent")):
                r[f"fit_{label}_{metric}"] = int(score[k, h])
        results[name] = r
    return results


def paired_change(results):
    current, base = results[PRIMARY], results["fixed"]
    if current["capped_yen"] is None or base["capped_yen"] is None:
        return None
    return [current[k]-base[k] for k in METRICS]


def replay(rows, *, final_window_only=False):
    """The short replay is only used to restore the next gate; it never scores that gate."""
    if len(rows) <= WARMUP:
        raise ValueError("not enough completed draws")
    main, bonus, payouts = training_arrays_from_canonical_rows(rows)
    data, past = [], []
    for i, _, pair, _ in pair_plans(main, bonus):
        if final_window_only and i < len(rows)-WINDOW:
            continue
        arrays = main[:i], bonus[:i], payouts[:i]
        layouts = decisions(rows[:i], *arrays, pair, past)
        scores = outcomes(i, rows[i], layouts, *arrays, gate_open(past))
        past.append(paired_change(scores))
        if not final_window_only:
            data.extend(scores.values())
    return past if final_window_only else data


def fair_threshold(k):
    """Two disjoint tickets cannot both have >=4 of the same seven main numbers."""
    if k not in (4, 5):
        raise ValueError("only the upper thresholds are disjoint")
    return 5*sum(comb(7, h)*comb(30, 7-h) for h in range(k, 8))/comb(37, 7)


def check_prior(data, path):
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        cached = [r for r in csv.DictReader(stream) if r["arm"] in ("fixed", "swap2")]
    current = [r for r in data if r["arm"] in ("fixed", "swap2")]
    for old, new in zip(cached, current, strict=True):
        for key in ("draw", "date", "arm", "tickets", "ticket_grades", "reference_yen", "excluded_pair"):
            if old[key] != ("" if new[key] is None else str(new[key])):
                raise ValueError(f"earlier result mismatch in draw {new['draw']} for {key}")


def summarize(data):
    grouped = {arm: [r for r in data if r["arm"] == arm] for arm in ARMS}
    base = grouped["fixed"]
    n = len(base)
    if not n or len(data) != n*len(ARMS):
        raise ValueError("incomplete results")
    if [r["draw"] for r in base] != list(range(base[0]["draw"], base[0]["draw"]+n)):
        raise ValueError("nonconsecutive results")
    out = dict(first=base[0]["draw"], last=base[-1]["draw"], start=base[0]["date"],
               end=base[-1]["date"], n=n, gate_open_draws=sum(r["gate_enabled"] for r in base))
    for name, group in grouped.items():
        pairs = list(zip(group, base, strict=True))
        if any((r["draw"], r["date"], r["excluded_pair"]) != (b["draw"], b["date"], b["excluded_pair"])
               for r, b in pairs):
            raise ValueError("comparison crossed dates or changed 35 labels")
        def total(key):
            values = [r[key] for r in group]
            return None if None in values else sum(values)
        amount = total("reference_yen")
        stats = dict(swaps=dict(Counter(str(r["swaps"]) for r in group)), changed=total("changed"),
                     best_grade=dict(Counter(r["best_grade"] for r in group)),
                     max_main=[sum(r["max_main"] == k for r in group) for k in range(8)],
                     ticket_grades=dict(Counter(g for r in group for g in r["ticket_grades"].split("|"))),
                     ge3=total("main_ge3"), winning_tickets=total("winning_tickets"),
                     missing_amounts=sum(r["reference_yen"] is None for r in group),
                     reference_yen=amount, capped_yen=total("capped_yen"),
                     without_best_draw_yen=None if amount is None else amount-max(r["reference_yen"] for r in group))
        for key in METRICS:
            fit = sum(total(f"fit_{part}_{key}") for part in ("early", "recent"))/(WINDOW*n)
            if key == "capped_yen":
                stats["fit_capped_per_draw_yen"] = fit
                continue
            wins = total(key)
            gained = sum(r[key] > b[key] for r, b in pairs)
            lost = sum(r[key] < b[key] for r, b in pairs)
            prob = fair_win_rate() if key == "any_prize" else fair_threshold(int(key[-1]))
            upper = upper_tail(wins, n, prob)
            stats[key] = dict(count=wins, rate=wins/n, gained=gained, lost=lost,
                              both=wins-gained, neither=n-wins-lost, delta=(gained-lost)/n,
                              fit_rate=fit, fair_upper_tail=upper)
            if name != "fixed" and key in ("main_ge4", "main_ge5"):
                stats[key]["bonferroni_ten"] = min(1., upper*2*(len(ARMS)-1))
        out[name] = stats
    for arm in ARMS:
        for key in METRICS[:3]:
            m = out[arm][key]
            m["fit_delta"] = m["fit_rate"] - out["fixed"][key]["fit_rate"]
            m["fit_gain_not_repeated"] = m["fit_delta"] > 0 and m["delta"] <= 0
    return out


def sensitivity(data):
    """Leave the same draw out of both totals, rather than dropping different jackpots."""
    base = [r for r in data if r["arm"] == "fixed"]
    result = {}
    for arm in ARMS:
        group = [r for r in data if r["arm"] == arm]
        if any(r["reference_yen"] is None for r in base+group):
            result[arm] = None
            continue
        differences = [r["reference_yen"]-b["reference_yen"]
                       for r, b in zip(group, base, strict=True)]
        total = sum(differences)
        result[arm] = dict(
            difference_yen=total,
            drop_one_low_yen=total-max(differences),
            drop_one_high_yen=total-min(differences),
            drop_one_wins=sum(total-v > 0 for v in differences),
            drop_one_losses=sum(total-v < 0 for v in differences))
    return result


def gate_audit(data):
    """Check that each decision reproduced the rule using earlier next-draw results only."""
    differences, available, protected, opened = [], 0, 0, 0
    for i in range(0, len(data), len(ARMS)):
        rows = {r["arm"]: r for r in data[i:i+len(ARMS)]}
        enabled = gate_open(differences)
        expected = rows[PRIMARY if enabled else "fixed"]["tickets"]
        if rows["gated"]["tickets"] != expected or any(
                r["gate_enabled"] != int(enabled) for r in rows.values()):
            raise ValueError("gate result disagrees with strict past")
        if len(differences) >= WINDOW and None not in differences[-WINDOW:]:
            available += 1
            protected += int((np.sum(differences[-WINDOW:], axis=0) >= 0).all())
        opened += int(enabled)
        differences.append(paired_change(rows))
    return dict(complete_windows=available, nondeclining_all_four=protected, enabled=opened)


def report(data, sha):
    summary = summarize(data)
    result = dict(version=VERSION, primary=PRIMARY, comparison="fixed",
                  source_sha256=sha, historical_only=True, future_observations=0,
                  promotion=False, purchase_automation=False, training_cap_yen=CAP,
                  fair_rates=dict(any_prize=fair_win_rate(), main_ge4=fair_threshold(4),
                                  main_ge5=fair_threshold(5)), all=summary)
    for n in (26, 52, 104):
        if summary["n"] >= n:
            result[f"last_{n}"] = summarize(data[-len(ARMS)*n:])
    if summary["n"] > WINDOW:
        result["before_last_104"] = summarize(data[:-len(ARMS)*WINDOW])
    result["gate_audit"] = gate_audit(data)
    result["paired_omission"] = sensitivity(data)
    if summary["n"] >= 4:
        # Disjoint consecutive quarters. Retain all remaining rows in the final quarter.
        end = summary["n"]
        result["quarters"] = [
            summarize(data[(end*k//4)*len(ARMS):(end*(k+1)//4)*len(ARMS)])
            for k in range(4)]
    return result


def save(data, sha, out):
    summary = report(data, sha)
    out.mkdir(parents=True, exist_ok=False)
    with (out/"upper_grades.csv").open("x", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(data[0]))
        writer.writeheader()
        writer.writerows(data)
    with (out/"summary.json").open("x", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, allow_nan=False, ensure_ascii=False)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", required=True, type=Path)
    parser.add_argument("--check-layouts", type=Path)
    args = parser.parse_args()
    if args.out_dir.exists():
        raise FileExistsError(args.out_dir)
    rows, sha = previous.source()
    data = replay(rows)
    if args.check_layouts:
        check_prior(data, args.check_layouts)
    if previous.source()[1] != sha:
        raise ValueError("historical source changed")
    summary = save(data, sha, args.out_dir)
    for name in ARMS:
        s = summary["all"][name]
        print(name, "wins / >=4 / >=5 / yen", *(s[k]["count"] for k in METRICS[:3]), s["reference_yen"])


if __name__ == "__main__":
    main()
