"""Five disjoint tickets. Compare whole-ticket mixing and protected swaps on strict prefixes."""
import argparse
from collections import Counter
import csv
import json
from math import comb
from pathlib import Path

import numpy as np

from balanced_uniform_portfolio import validate_portfolio
from production_pair_ridge import WARMUP, pair_plans, fixed_tickets
from production_roi_cash35_v2 import training_arrays_from_canonical_rows
from production_roi_cooccurrence35_v4 import candidate_from_canonical_rows
import production_subset32 as subset
from research import seat_swap_replay as old
from research import upper_grade_replay as upper
from research.subset32_draw_replay import evaluate

VERSION = "role-mix-disjoint-v1"
PRIMARY = "guard2"
ARMS = ("fixed", "swap1", "swap2", "blend", PRIMARY, "guard3")
WINDOW, HALF, CAP = upper.WINDOW, upper.HALF, upper.CAP
L, R, A, B = old.L, old.R, old.A, old.B
METRICS = (*upper.METRICS, "six_only", "miss_three")
WIN, FOUR, FIVE, CASH, SIX, MISS = range(6)
FIRST, LAST = 709, 734


def ticket_ids(base, tickets):
    return [j+1 for j, (t, u) in enumerate(zip(base, tickets, strict=True)) if t != u]


def fit(tickets, main, bonus, payouts):
    """Each decision is trained on the immediately preceding 52 + 52 draws."""
    hits, extra = old.counts(tickets, main, bonus)
    top = hits.max(axis=0)
    paid = old.win(hits, extra).any(axis=0)
    return np.vstack((upper.training(tickets, main, bonus, payouts),
                      upper.half_totals((top == 3) & paid),
                      upper.half_totals((top == 3) & ~paid)))


def blend(base, donor, main, bonus):
    """Check all 32 assignments. Copied tickets must be intact and change exactly two slots."""
    validate_portfolio(base)
    validate_portfolio(donor)
    if set().union(*base) != set().union(*donor):
        raise ValueError("different number pools")
    pool = {}
    for mask in range(32):
        layout = tuple(donor[j] if (mask >> j) & 1 else base[j] for j in range(5))
        if len(ticket_ids(base, layout)) != 2 or len(set().union(*layout)) != 35:
            continue
        pool.setdefault(layout, mask)
    if not pool:
        return base
    def counts(layout):
        hits, extra = old.counts(layout, main, bonus)
        return upper.half_totals(old.win(hits, extra).any(axis=0)), int((hits >= 4).any(axis=0).sum())
    start, _ = counts(base)
    def key(layout):
        value, high = counts(layout)
        change = value - start
        return min(change), sum(change), high, -pool[layout]
    return list(max(pool, key=key))


def move_scores(seats, main, bonus, payouts):
    """All 490 exchanges. Count true missed-three to sixth conversions separately."""
    core = upper.changes(seats, main, bonus, payouts)
    h, b = old.counts(seats, main, bonus)
    labels = np.asarray(seats).reshape(-1)-1
    x, y = labels[L], labels[R]
    dh = main[:, y].T.astype(int)-main[:, x].T
    db = bonus[:, y].T.astype(int)-bonus[:, x].T
    left, right = h[A]+dh, h[B]-dh
    def after(before, a, c):
        unaffected = before.sum(axis=0) - before[A] - before[B]
        return (unaffected > 0) | a | c
    paid = old.win(h, b)
    now = after(paid, old.win(left, b[A]+db), old.win(right, b[B]-db))
    three = after(h >= 3, left >= 3, right >= 3)
    four = after(h >= 4, left >= 4, right >= 4)
    missed = three & ~now
    prior_miss = (h.max(axis=0) == 3) & ~paid.any(axis=0)
    six = now & ~four
    # P(best prize = sixth) is P(any) minus P(>=4 mains) for each half.
    delta = np.concatenate((core, (core[:, WIN] - core[:, FOUR])[:, None, :],
                            (upper.half_totals(missed)-upper.half_totals(prior_miss))[:, None, :]), axis=1)
    return delta, (prior_miss & six).sum(axis=1)


def best_move(delta, rescued, used=()):
    """Keep the same ordering as swap1 after applying the protection conditions."""
    ok = (np.isfinite(delta).all(axis=(1, 2))
          & (delta[:, WIN] > 0).all(axis=1)
          & (delta[:, [FOUR, FIVE, SIX]] >= 0).all(axis=(1, 2))
          & (delta[:, CASH].sum(axis=1) >= 0)
          & (delta[:, MISS].sum(axis=1) < 0)
          & (rescued > 0))
    if used:
        # One of the two previous tickets must take part. Three changed tickets at most.
        ok &= np.isin(A, used) | np.isin(B, used)
    available = np.flatnonzero(ok)
    if not len(available):
        return None
    d = delta[available]
    order = np.lexsort((available, -d[:, FOUR].sum(axis=1),
                        -d[:, WIN].sum(axis=1), -d[:, WIN].min(axis=1)))
    return int(available[order[0]])


def protected(base, main, bonus, payouts):
    seats = np.array(base, dtype=int).reshape(-1)
    used, moves, result = (), [], {}
    for name in (PRIMARY, "guard3"):
        if name == PRIMARY or moves:
            idx = best_move(*move_scores(seats, main, bonus, payouts), used)
            if idx is not None:
                i, j = L[idx], R[idx]
                used = (int(A[idx]), int(B[idx]))
                moves.append([int(seats[i]), int(seats[j])])
                seats[i], seats[j] = seats[j], seats[i]
        tickets = [tuple(sorted(map(int, t))) for t in seats.reshape(5, 7)]
        result[name] = tickets, moves.copy()
    return result


def layouts(base, main, bonus, payouts):
    validate_portfolio(base)
    if not (len(main) == len(bonus) == len(payouts) >= WINDOW):
        raise ValueError("incomplete training window")
    args = main[-WINDOW:], bonus[-WINDOW:], payouts[-WINDOW:]
    swaps = old.limited(base, *args[:2])
    donor = swaps["swap2"][0]
    result = {"fixed": (base, []), "swap1": (swaps["swap1"][0], swaps["swap1"][2]),
              "swap2": (donor, swaps["swap2"][2]), "blend": (blend(base, donor, *args[:2]), [])}
    result.update(protected(base, *args))
    for arm, (group, moves) in result.items():
        validate_portfolio(group)
        if set().union(*group) != set().union(*base) or len(moves) > 2:
            raise ValueError("changed number pool or exceeded swap limit")
        if len(ticket_ids(base, group)) > {"guard2": 2, "guard3": 3, "blend": 2}.get(arm, 5):
            raise ValueError("changed too many ticket roles")
    return result


def decide(prefix, main, bonus, payouts, pair):
    if not (len(prefix) == len(main) == len(bonus) == len(payouts) >= WARMUP):
        raise ValueError("prediction history is not aligned")
    _, order, _, _ = subset.resolve_layout_rank(prefix, subset.rank_prefix(main))
    before = candidate_from_canonical_rows(prefix, order)[0]
    return layouts(fixed_tickets(order, pair, before)[0], main, bonus, payouts)


def grade(tickets, row):
    r = evaluate(tickets, row)
    if r["reference_yen"] is None:
        raise ValueError("unknown actual payout")
    r.update(capped_yen=min(CAP, r["reference_yen"]), six_only=int(r["best_grade"] == "6等"),
             miss_three=int(r["main_ge3"] and not r["any_prize"]),
             six_tickets=r["ticket_grades"].split("|").count("6等"))
    return r


def replay(rows):
    if len(rows) <= WARMUP:
        raise ValueError("not enough draws")
    main, bonus, payouts = training_arrays_from_canonical_rows(rows)
    data = []
    for i, _, pair, _ in pair_plans(main, bonus):
        arrays = main[:i], bonus[:i], payouts[:i]
        choices = decide(rows[:i], *arrays, pair)
        for name, (group, moves) in choices.items():
            changed = ticket_ids(choices["fixed"][0], group)
            r = dict(draw=i+1, date=rows[i]["抽せん日"], arm=name, tickets=old.pack(group),
                     changed=len(changed), changed_slots="|".join(map(str, changed)),
                     path=json.dumps(moves, separators=(",", ":")))
            r.update(grade(group, rows[i]))
            train = fit(group, *(a[-WINDOW:] for a in arrays))
            for k, field in enumerate(METRICS):
                for j, block in enumerate(("early", "recent")):
                    r[f"fit_{block}_{field}"] = int(train[k, j])
            data.append(r)
    return data


def occupancy(n):
    """Count placements of mains and bonuses inside n labelled positions."""
    return [(m, b, comb(n, m)*comb(n-m, b))
            for m in range(min(n, 7)+1) for b in range(min(n-m, 2)+1)]


def single_swap_opportunity(key):
    """Exact paired disagreement under fair draws, for a single cross-ticket exchange."""
    if key not in ("any_prize", "main_ge4", "main_ge5"):
        raise ValueError("unsupported event")
    def event(m, b):
        if key == "any_prize":
            return m >= 4 or (m == 3 and b >= 1)
        return m >= int(key[-1])
    # Two unselected numbers and three untouched tickets. A shared success cancels a difference.
    remain = Counter({(m, b): w for m, b, w in occupancy(2)})
    for _ in range(3):
        counts = Counter()
        for (m, b), ways in remain.items():
            for u, v, factor in occupancy(7):
                if m+u <= 7 and b+v <= 2 and not event(u, v):
                    counts[m+u, b+v] += ways*factor
        remain = counts
    # The last 14 positions consist of two cores of 6 and the two exchanged numbers.
    only_before = only_after = 0
    for m, b, w in occupancy(6):
        for n, c, z in occupancy(6):
            for x, u, _ in occupancy(1):
                for y, v, _ in occupancy(1):
                    before = event(m+x, b+u) or event(n+y, c+v)
                    after = event(m+y, b+v) or event(n+x, c+u)
                    if before == after:
                        continue
                    weight = w*z*remain[7-m-n-x-y, 2-b-c-u-v]
                    if before:
                        only_before += weight
                    else:
                        only_after += weight
    total = comb(37, 7)*comb(30, 2)
    if only_before != only_after or not 0 < 2*only_after < total:
        raise ValueError("invalid exchange symmetry")
    prob = (only_before+only_after)/total
    return dict(all_outcomes=total, fixed_only=only_before, swapped_only=only_after,
                disagreement=prob, no_difference_lower_bound_26=(1-prob)**(LAST-FIRST+1))


def check_previous(data, path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        past = [r for r in csv.DictReader(f) if r["arm"] in ARMS[:3]]
    current = [r for r in data if r["arm"] in ARMS[:3]]
    for a, b in zip(current, past, strict=True):
        for k in ("draw", "date", "arm", "tickets", "ticket_grades", "reference_yen", "excluded_pair"):
            if str(a[k]) != b[k]:
                raise ValueError(f"prior study mismatch for {k} in draw {a['draw']}")


def band(r):
    if r["main_ge5"]:
        return "ge5"
    if r["main_ge4"]:
        return "four"
    if r["six_only"]:
        return "six"
    return "miss" if r["miss_three"] else "low"


def paired(group, base):
    aligned = list(zip(group, base, strict=True))
    n = len(base)
    if not n or any((r["draw"], r["date"], r["excluded_pair"]) !=
                    (b["draw"], b["date"], b["excluded_pair"]) for r, b in aligned):
        raise ValueError("unaligned comparison")
    transitions = Counter(f"{band(b)}_to_{band(r)}" for r, b in aligned)
    amounts = [r["reference_yen"]-b["reference_yen"] for r, b in aligned]
    delta = sum(amounts)
    counts = dict(changed_draws=sum(r["tickets"] != b["tickets"] for r, b in aligned),
                  changed_ticket_counts=dict(Counter(str(sum(a != c for a, c in zip(
                      r["tickets"].split("|"), b["tickets"].split("|"), strict=True))) for r,b in aligned)),
                  reference_yen=sum(r["reference_yen"] for r in group),
                  cash_delta_yen=delta, drop_one_min_yen=delta-max(amounts),
                  drop_one_max_yen=delta-min(amounts), transitions=dict(transitions),
                  ticket_grades=dict(Counter(g for r in group for g in r["ticket_grades"].split("|"))),
                  winning_tickets=sum(r["winning_tickets"] for r in group),
                  rescued_to_six=transitions["miss_to_six"], six_to_miss=transitions["six_to_miss"],
                  rescued_to_any=sum(b["miss_three"]*r["any_prize"] for r,b in aligned),
                  lost_to_miss=sum(r["miss_three"]*b["any_prize"] for r,b in aligned))
    for key in METRICS:
        amount = sum(r[key] for r in group)
        fit_sum = sum(r["fit_early_"+key]+r["fit_recent_"+key] for r in group)
        d = [r[key]-b[key] for r,b in aligned]
        counts[key] = dict(total=amount, delta=sum(d), mean=amount/n, fit_mean=fit_sum/(WINDOW*n),
                           increased=sum(v > 0 for v in d), decreased=sum(v < 0 for v in d))
    return counts


def summarize(data):
    n, rest = divmod(len(data), len(ARMS))
    if rest or not n:
        raise ValueError("incomplete results")
    start = data[0]["draw"]
    if [(r["draw"], r["arm"]) for r in data] != [(start+i, a) for i in range(n) for a in ARMS]:
        raise ValueError("results are out of order")
    base = data[::len(ARMS)]
    result = dict(n=n, first=start, last=start+n-1, start=base[0]["date"], end=base[-1]["date"])
    for j, name in enumerate(ARMS):
        result[name] = paired(data[j::len(ARMS)], base)
    return result


def report(data, sha):
    overall = summarize(data)
    n, size = overall["n"], len(ARMS)
    table = dict(version=VERSION, primary=PRIMARY, reference="fixed", source_sha256=sha,
                 historical_only=True, future_observations=0, production_promotion=False,
                 training_cap_yen=CAP, all=overall, windows={}, quarters=[],
                 single_swap_fair={k: single_swap_opportunity(k) for k in METRICS[:3]})
    table["primary_vs_swap1"] = paired(data[ARMS.index(PRIMARY)::size], data[ARMS.index("swap1")::size])
    for width in (26, 52, 104):
        if n >= width:
            table["windows"][f"last_{width}"] = summarize(data[-width*size:])
    if n > 104:
        table["windows"]["before_last_104"] = summarize(data[:-104*size])
    if n >= 4:
        table["quarters"] = [summarize(data[(n*j//4)*size:(n*(j+1)//4)*size]) for j in range(4)]
    return table


def save(data, sha, out):
    summary = report(data, sha)
    out.mkdir(parents=True, exist_ok=False)
    with (out/"role_mix.csv").open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(data[0]))
        writer.writeheader()
        writer.writerows(data)
    (out/"summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False,
                                              allow_nan=False), encoding="utf-8")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--check-layouts", type=Path)
    args = parser.parse_args()
    if args.out_dir.exists():
        raise FileExistsError(args.out_dir)
    rows, sha = old.source()
    data = replay(rows)
    if args.check_layouts:
        check_previous(data, args.check_layouts)
    if old.source()[1] != sha:
        raise ValueError("source changed during replay")
    summary = save(data, sha, args.out_dir)
    for name in ARMS:
        s = summary["all"][name]
        print(name, *(s[k]["total"] for k in ("any_prize", "main_ge4", "main_ge5",
                                               "six_only", "miss_three")), s["reference_yen"])


if __name__ == "__main__":
    main()
