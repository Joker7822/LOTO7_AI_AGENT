"""Read-only, per-draw comparison of subset ranking, recovery and allocation.

Only completed targets are considered. This module cannot publish predictions or
promote a model. Run from the checkout with python -m research.subset32_draw_replay.
"""
import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path

import numpy as np

from audit_ledger import grade_ticket, money, nums
from balanced_uniform_portfolio import validate_portfolio
from production_roi_cash35_v2 import training_arrays_from_canonical_rows
from production_roi_cooccurrence35_v4 import candidate_from_canonical_rows
import production_subset32 as subset
from production_ticket_geometry35 import verify_source

WARMUP = subset.MIN_TRAIN + subset.FOLDS * subset.BLOCK
ARMS = ("original", "protected", "uniform_v4", "same35")
COLUMNS = ("any_prize", "best_grade", "ticket_grades", "winning_tickets", "main_ge3",
           "main_ge4", "main_ge5", "excluded_pair", "excluded_main", "excluded_bonus",
           "reference_yen")


def evaluate(tickets, outcome):
    if tickets is None:
        return dict.fromkeys(COLUMNS)
    validate_portfolio(tickets)
    main, bonus = nums(outcome["本数字"]), nums(outcome["ボーナス数字"])
    results = [grade_ticket(t, main, bonus) for t in tickets]
    grades = [g for _, _, g in results if g != "はずれ"]
    rewards = [money(outcome.get(g + "当選金額")) for g in grades]
    top = max(h for h, _, _ in results)
    excluded = set(range(1, 38)).difference(*tickets)
    return dict(any_prize=int(bool(grades)), best_grade=min(grades, default="はずれ"),
                ticket_grades="|".join(g for _, _, g in results),
                winning_tickets=len(grades), main_ge3=int(top >= 3),
                main_ge4=int(top >= 4), main_ge5=int(top >= 5),
                excluded_pair=" ".join(f"{n:02d}" for n in sorted(excluded)),
                excluded_main=len(excluded.intersection(main)),
                excluded_bonus=len(excluded.intersection(bonus)),
                reference_yen=None if None in rewards else sum(rewards))


def portfolios(rows, history):
    """All arguments contain only the strictly preceding prefix."""
    initial = subset.rank_prefix(history)
    neutral = subset.rank_order(np.ones(37), len(rows)+1)
    # An unawarded jackpot in the neutral arm itself has no alternative.
    neutral_blocked = bool(subset.unawarded_matches(rows, neutral))
    if initial[3]["mask"] == 0 and neutral_blocked:
        chosen, retry = initial, None
    else:
        chosen = subset.resolve_layout_rank(rows, initial)
        retry = chosen[3].get("payout_retry")
    order = chosen[1]
    control = None if neutral_blocked else candidate_from_canonical_rows(rows, neutral)[0]
    current = control if order == neutral else candidate_from_canonical_rows(rows, order)[0]
    # Hold the 35 numbers fixed and split them with a data-independent ordering.
    selected = set(order[:35])
    shuffled = [n for n in neutral if n in selected]
    plain = [tuple(sorted(shuffled[j:j+7])) for j in range(0, 35, 7)]
    arms = dict(original=None if retry else current, protected=current,
                uniform_v4=control, same35=plain)
    return initial[3]["signals"], retry, arms


def summarize(records):
    summary = {"draws": len(records), "retries": sum(r["retry"] for r in records),
               "initial_uniform": sum(r["signal"] == "uniform" for r in records)}
    for name in ARMS:
        valid = [r for r in records if r[name+"_any_prize"] is not None]

        def values(col):
            return [r[name+"_"+col] for r in valid]

        total = len(valid)
        paid = values("reference_yen")
        skipped = len(records)-total
        payout = None if None in paid or not total else sum(paid)
        wins = sum(values("any_prize"))
        counts = Counter(g for ticket_row in values("ticket_grades") for g in ticket_row.split("|"))
        avoided = values("excluded_main").count(0)
        summary[name] = dict(generated=total, held=skipped, winning_draws=wins,
                             win_rate=wins/total if total else None,
                             best_grade=dict(Counter(values("best_grade"))),
                             tickets_by_grade={k: counts[k] for k in
                                               ("1等", "2等", "3等", "4等", "5等", "6等", "はずれ")},
                             winning_tickets=sum(values("winning_tickets")),
                             main_ge3=sum(values("main_ge3")), top5=sum(values("main_ge4")),
                             top4=sum(values("main_ge5")),
                             neither_excluded_main=avoided,
                             exclusion_success_rate=avoided/total if total else None,
                             excluded_main_hits=sum(values("excluded_main")),
                             excluded_bonus_hits=sum(values("excluded_bonus")),
                             reference_yen=payout,
                             payout_ratio=None if payout is None else payout/(1500*total))
    for name in ("original", "uniform_v4", "same35"):
        paired = [(r["protected_any_prize"], r[name+"_any_prize"]) for r in records
                  if r["protected_any_prize"] is not None and r[name+"_any_prize"] is not None]
        summary["protected_vs_"+name] = dict(
            matched=len(paired), protected_only=paired.count((1, 0)), other_only=paired.count((0, 1)),
            both=paired.count((1, 1)), neither=paired.count((0, 0)))
    return summary


def replay(rows):
    history, _, _ = training_arrays_from_canonical_rows(rows)
    if len(rows) <= WARMUP:
        raise ValueError("insufficient history for a completed test draw")
    records = []
    for i in range(WARMUP, len(rows)):
        signal, retry, arms = portfolios(rows[:i], history[:i])
        record = dict(draw=i+1, date=rows[i]["抽せん日"], signal=signal,
                      retry=int(retry is not None), matches=json.dumps(
                          retry["matches"] if retry else [], ensure_ascii=False))
        for name, tickets in arms.items():
            record.update({name+"_"+k: v for k, v in evaluate(tickets, rows[i]).items()})
        records.append(record)
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", required=True, type=Path)
    args = parser.parse_args()
    path = Path("loto7.csv")
    snapshot = path.read_bytes()
    rows = list(csv.DictReader(snapshot.decode("utf-8-sig").splitlines()))
    verify_source(path, Path("loto7_agent_output/source_validation.json"), len(rows))
    if snapshot != path.read_bytes():
        raise ValueError("source changed during verification")
    data = replay(rows)
    report = dict(source_sha256=hashlib.sha256(snapshot).hexdigest(),
                  first=data[0]["draw"], last=data[-1]["draw"],
                  historical_only=True, production_promotion=False,
                  recovered=[r["draw"] for r in data if r["retry"] and r["protected_any_prize"] is not None],
                  all=summarize(data))
    for n in (26, 52, 104):
        if len(data) >= n:
            report[f"last_{n}"] = summarize(data[-n:])
    args.out_dir.mkdir(parents=True, exist_ok=False)
    with (args.out_dir/"draws.csv").open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(data[0]))
        writer.writeheader()
        writer.writerows(data)
    with (args.out_dir/"summary.json").open("x", encoding="utf-8") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2, allow_nan=False)
    print(f"Historical draws {report['first']}..{report['last']}, recovered {report['recovered']}")
    print(json.dumps(report["all"]["protected"], ensure_ascii=False))


if __name__ == "__main__":
    main()
