"""Reproduce the 2026-12-24 retrospective comparison. No writes or next-draw predictions."""
import json
from pathlib import Path

import audit_ledger as ledger
from bonus_pair_comparison import score, metrics
from production_pair_ridge import WARMUP, pair_plans, fixed_tickets
from production_roi_cash35_v2 import training_arrays_from_canonical_rows
from production_roi_cooccurrence35_v4 import candidate_from_canonical_rows
from production_subset32 import rank_prefix, resolve_layout_rank


def prepared_layouts(rows):
    """Share the original v4 order and final seats before grading a draw."""
    if len(rows) <= WARMUP:
        raise ValueError("insufficient completed draws")
    main, bonus, _ = training_arrays_from_canonical_rows(rows)
    old = pair_plans(main, bonus)
    new = pair_plans(main, bonus, bonus_aware=True)
    for before, after in zip(old, new, strict=True):
        i, _, pair, _ = after
        if before[0] != i or rows[i]["回別"] != f"第{i+1}回":
            raise ValueError("mismatched comparison draw")
        order = resolve_layout_rank(rows[:i], rank_prefix(main[:i]))[1]
        base = candidate_from_canonical_rows(rows[:i], order)[0]
        baskets = {"base": base, "previous": fixed_tickets(order, before[2], base)[0],
                   "bonus": fixed_tickets(order, pair, base)[0]}
        yield i+1, order, baskets


def replay(rows):
    for target, _, baskets in prepared_layouts(rows):
        observed = rows[target-1]
        hits = ledger.nums(observed["本数字"])
        extras = ledger.nums(observed["ボーナス数字"])
        grades = {k: score(v, hits, extras, observed) for k, v in baskets.items()}
        yield target, baskets, grades


if __name__ == "__main__":
    source = ledger.read_csv(Path("loto7.csv"))[:708]
    if len(source) != 708 or source[-1]["抽せん日"] != "2026-12-18":
        raise ValueError("the historical comparison requires draws 1 through 708")
    results = {n: grades for n, _, grades in replay(source)}
    print(json.dumps({"period": [125, 708], "historical_only": True,
                      "full": metrics(results),
                      "last104": metrics({n:v for n,v in results.items() if n>=605})},
                     ensure_ascii=False, indent=2))
