"""Historical study of two-number exclusions. Never publish or forecast a future draw."""
import argparse
import csv
import hashlib
import json
import math
from collections import Counter
from functools import cache
from pathlib import Path

from balanced_uniform_portfolio import validate_portfolio
from production_roi_cash35_v2 import training_arrays_from_canonical_rows
from production_roi_cooccurrence35_v4 import candidate_from_canonical_rows
import production_subset32 as subset
from production_ticket_geometry35 import verify_source
from research.subset32_draw_replay import evaluate
from production_pair_ridge import (
    VERSION, LEFT, RIGHT, BASE, LOOKBACK, PENALTY, FEATURES, WARMUP,
    features, safe_pairs, pair_plans, replace_pair, fixed_tickets,
)

ARMS = ("protected", "neutral", "ridge")


def portfolios(rows, main, neutral, ridge):
    """Compare the same final seats and a full v4 refit, using only prior rows."""
    if len(rows) != len(main):
        raise ValueError("rank history and payout rows disagree")
    initial = subset.rank_prefix(main)
    chosen = subset.resolve_layout_rank(rows, initial) if initial[3]["mask"] else initial
    order = chosen[1]
    cache_v4 = {}

    def fit(ranking):
        key = tuple(ranking[:35])
        if key not in cache_v4:
            if subset.unawarded_matches(rows, ranking):
                cache_v4[key] = None
            else:
                cache_v4[key] = candidate_from_canonical_rows(rows, ranking)[0]
        return cache_v4[key]

    base = fit(order)
    result = {}
    for name, pair in zip(ARMS, (tuple(sorted(order[-2:])), neutral, ridge), strict=True):
        swapped, _ = replace_pair(order, pair)
        fixed = None if base is None else fixed_tickets(order, pair, base)[0]
        reflow = fit(swapped) if base is not None else None
        for tickets in (fixed, reflow):
            if tickets is not None:
                validate_portfolio(tickets)
                if set(range(1, 38)).difference(*tickets) != set(pair):
                    raise ValueError("layout changed the intended exclusion")
        result[name] = (pair, fixed, reflow)
    return result, int("payout_retry" in chosen[3])


@cache
def random_layout_rate(mains, bonuses):
    """Exact any-prize rate for random placement of retained mains/bonuses in 35 seats."""
    if not (5 <= mains <= 7 and 0 <= bonuses <= 2 and mains+bonuses >= 7):
        raise ValueError("impossible retained counts")
    no_win = Counter({(0, 0): 1})
    for _ in range(5):
        nxt = Counter()
        for (m, b), count in no_win.items():
            # Four hits always win. Three hits win with at least one bonus.
            for h in range(min(3, mains-m)+1):
                for k in range((0 if h == 3 else bonuses-b)+1):
                    nxt[m+h, b+k] += count * math.comb(7, h) * math.comb(7-h, k)
        no_win = nxt
    total = math.comb(35, mains)*math.comb(35-mains, bonuses)
    return (total-no_win[mains, bonuses])/total


def replay(rows):
    if len(rows) <= WARMUP:
        raise ValueError("insufficient history for completed evaluation")
    main, bonus, _ = training_arrays_from_canonical_rows(rows)
    records = []
    for i, neutral, ridge, weights in pair_plans(main, bonus):
        arms, retry = portfolios(rows[:i], main[:i], neutral, ridge)
        for name, (pair, fixed, refit) in arms.items():
            a, b = [n-1 for n in pair]
            lost = int(main[i, a] + main[i, b])
            missed = int(bonus[i, a] + bonus[i, b])
            r = dict(draw=i+1, date=rows[i]["抽せん日"], arm=name, retry=retry,
                     pair=" ".join(f"{n:02d}" for n in pair), excluded_main=lost,
                     excluded_bonus=missed, avoided=int(lost == 0),
                     random_layout_rate=random_layout_rate(7-lost, 2-missed))
            for label, tickets in (("fixed", fixed), ("v4", refit)):
                result = evaluate(tickets, rows[i])
                for field in ("any_prize", "main_ge4", "main_ge5", "best_grade",
                              "winning_tickets", "ticket_grades", "reference_yen"):
                    r[f"{label}_{field}"] = result[field]
                r[f"{label}_tickets"] = None if tickets is None else "|".join(
                    " ".join(f"{n:02d}" for n in t) for t in tickets)
            r["same_groups"] = (None if fixed is None or refit is None
                                else len(set(fixed).intersection(refit)))
            r.update({"w_"+key: val if name == "ridge" else None
                      for key, val in zip(FEATURES, weights, strict=True)})
            records.append(r)
    return records


def fair_win_rate():
    """Average over the two omitted positions under independent uniform draws."""
    return math.fsum(
        math.comb(7, m)*math.comb(2, b)*math.comb(28, 2-m-b)/len(LEFT)
        * random_layout_rate(7-m, 2-b)
        for m in range(3) for b in range(3-m))


def upper_tail(k, n, p):
    """One-sided binomial diagnostic on draws (never on 666 correlated pairs)."""
    if k == 0:
        return 1.0
    return min(1.0, math.fsum(math.exp(
        math.lgamma(n+1)-math.lgamma(j+1)-math.lgamma(n-j+1)
        + j*math.log(p) + (n-j)*math.log1p(-p)) for j in range(k, n+1)))


def compare(rows, baseline, field, baseline_field=None):
    other = baseline_field or field
    pairs = [(r[field], b[other]) for r, b in zip(rows, baseline, strict=True)
             if r[field] is not None and b[other] is not None]
    return dict(matched=len(pairs), gained=pairs.count((1, 0)), lost=pairs.count((0, 1)),
                both=pairs.count((1, 1)), neither=pairs.count((0, 0)))


def summarize(records):
    grouped = {a: [r for r in records if r["arm"] == a] for a in ARMS}
    base = grouped["protected"]
    draws = [r["draw"] for r in base]
    n = len(base)
    if (not n or len(records) != n*len(ARMS) or draws != list(range(draws[0], draws[0]+n))
            or any([r["draw"] for r in group] != draws for group in grouped.values())):
        raise ValueError("incomplete paired draws")
    summary = dict(first=draws[0], last=draws[-1], draws=n)
    for name, group in grouped.items():
        successes = sum(r["avoided"] for r in group)
        stats = dict(avoided=successes, avoidance_rate=successes/n,
                     excluded_main=sum(r["excluded_main"] for r in group),
                     excluded_bonus=sum(r["excluded_bonus"] for r in group),
                     main_loss_histogram=[sum(r["excluded_main"] == n_lost for r in group)
                                          for n_lost in range(3)],
                     retained_ticket_histogram=[sum(r["same_groups"] == n_kept for r in group)
                                                for n_kept in range(6)],
                     random_layout_rate=math.fsum(r["random_layout_rate"] for r in group)/n,
                     avoidance_vs_protected=compare(group, base, "avoided"),
                     changed_pairs=sum(r["pair"] != b["pair"] for r, b in zip(group, base)))
        for policy in ("fixed", "v4"):
            field = policy+"_any_prize"
            valid = [r for r in group if r[field] is not None]
            wins = sum(r[field] for r in valid)
            grades = Counter(r[policy+"_best_grade"] for r in valid)
            stats[policy] = dict(
                generated=len(valid), held=n-len(valid), winning_draws=wins,
                win_rate=wins/len(valid) if valid else None, best_grade=dict(grades),
                at_least_5th=sum(r[policy+"_main_ge4"] for r in valid),
                at_least_4th=sum(r[policy+"_main_ge5"] for r in valid),
                vs_protected=compare(group, base, field))
        stats["v4_vs_fixed"] = compare(group, group, "v4_any_prize", "fixed_any_prize")
        summary[name] = stats
    return summary


def report(records, digest):
    full = summarize(records)
    n = full["draws"]
    ridge = full["ridge"]
    win = fair_win_rate()
    result = dict(version=VERSION, source_sha256=digest, historical_only=True,
                  production_promotion=False, future_test_draws=0,
                  model=dict(lookback=LOOKBACK, penalty=PENALTY, features=FEATURES,
                             warmup=WARMUP, pairs=len(LEFT)),
                  uniform_null=dict(avoidance=BASE, any_prize=win), all=full,
                  exploratory_one_sided_p=dict(
                      ridge_avoidance=upper_tail(ridge["avoided"], n, BASE),
                      ridge_fixed_any_prize=upper_tail(ridge["fixed"]["winning_draws"], n, win)
                      if ridge["fixed"]["held"] == 0 else None,
                      ridge_v4_any_prize=upper_tail(ridge["v4"]["winning_draws"], n, win)
                      if ridge["v4"]["held"] == 0 else None))
    for window in (26, 52, 104):
        if n >= window:
            result[f"last_{window}"] = summarize(records[-window*len(ARMS):])
    return result


def check_reference(records, path):
    """Cross-check stage 1 outputs after replay. Never use these as training labels."""
    with path.open(encoding="utf-8-sig", newline="") as f:
        reference = list(csv.DictReader(f))
    base = [r for r in records if r["arm"] == "protected"]
    for r, original in zip(base, reference, strict=True):
        fields = {"draw": "draw", "date": "date", "retry": "retry", "pair": "protected_excluded_pair",
                  "excluded_main": "protected_excluded_main", "excluded_bonus": "protected_excluded_bonus",
                  "v4_ticket_grades": "protected_ticket_grades", "v4_any_prize": "protected_any_prize"}
        if r["v4_any_prize"] is None:
            # Stage 1 cannot report a pair for a held layout.
            for missing in ("pair", "excluded_main", "excluded_bonus"):
                del fields[missing]
        for field, key in fields.items():
            if ("" if r[field] is None else str(r[field])) != original[key]:
                raise ValueError(f"stage 1 mismatch at draw {r['draw']} in {field}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", required=True, type=Path)
    parser.add_argument("--check-replay", type=Path)
    args = parser.parse_args()
    if args.out_dir.exists():
        raise FileExistsError(args.out_dir)
    path = Path("loto7.csv")
    snapshot = path.read_bytes()
    rows = list(csv.DictReader(snapshot.decode("utf-8-sig").splitlines()))
    verify_source(path, Path("loto7_agent_output/source_validation.json"), len(rows))
    if snapshot != path.read_bytes():
        raise ValueError("source changed during verification")
    records = replay(rows)
    if args.check_replay:
        check_reference(records, args.check_replay)
    data = report(records, hashlib.sha256(snapshot).hexdigest())
    if snapshot != path.read_bytes():
        raise ValueError("source changed during analysis")
    args.out_dir.mkdir(parents=True, exist_ok=False)
    with (args.out_dir/"pairs.csv").open("x", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)
    with (args.out_dir/"summary.json").open("x", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)
    print(f"Historical only, draws {data['all']['first']}..{data['all']['last']}")
    print(json.dumps(data["all"]["ridge"], ensure_ascii=False))


if __name__ == "__main__":
    main()
