"""Pair ridge v1. Shared pure arithmetic for prefix replay and weekly publication."""
import math

import numpy as np

from balanced_uniform_portfolio import validate_portfolio
import production_subset32 as subset

VERSION = "pair-ridge-v1"
WARMUP = subset.MIN_TRAIN + subset.FOLDS * subset.BLOCK
LEFT, RIGHT = np.triu_indices(37, k=1)
BASE = math.comb(30, 2) / len(LEFT)
LOOKBACK = 104
PENALTY = 10.0
FEATURES = ("avoid26", "avoid52", "avoid104", "both104", "gap_sum", "bonus26")


def safe_pairs(main):
    """A label is 1 when neither omitted number is one of this draw's seven mains."""
    return ((main[LEFT] == 0) & (main[RIGHT] == 0)).astype(float)


def features(main, bonus):
    """Supply only the prefix preceding the target. Standardize within this draw."""
    if main.shape != bonus.shape or main.shape[1:] != (37,) or len(main) < LOOKBACK:
        raise ValueError("expected at least 104 completed draws")
    x = main[-LOOKBACK:].astype(np.int64)
    joint = x.T @ x
    columns = []
    for window in (26, 52, 104):
        hits = x[-window:].sum(axis=0)
        co = joint if window == LOOKBACK else x[-window:].T @ x[-window:]
        columns.append(window - hits[LEFT] - hits[RIGHT] + co[LEFT, RIGHT])
    gap = np.where(x, np.arange(LOOKBACK-1, -1, -1)[:, None], LOOKBACK).min(axis=0)
    freq = bonus[-26:].sum(axis=0, dtype=np.int64)
    columns.extend((joint[LEFT, RIGHT], gap[LEFT]+gap[RIGHT], freq[LEFT]+freq[RIGHT]))
    matrix = np.column_stack(columns).astype(float)
    matrix -= matrix.mean(axis=0)
    std = matrix.std(axis=0)
    return matrix / np.where(std > 0, std, 1.0)


def pair_plans(main, bonus, *, next_only=False):
    """Expanding ridge with equal total weight per draw. Fit before observing y[t]."""
    gram = PENALTY * np.eye(len(FEATURES))
    rhs = np.zeros(len(FEATURES))
    if main.shape != bonus.shape or main.shape[1:] != (37,) or len(main) < WARMUP:
        raise ValueError("incomplete main/bonus history for pair ranking")
    if next_only and (not np.all((main == 0) | (main == 1))
                      or not np.all((bonus == 0) | (bonus == 1))
                      or not np.all(main.sum(axis=1) == 7) or not np.all(bonus.sum(axis=1) == 2)
                      or np.any(main * bonus)):
        raise ValueError("invalid draw in pair history")
    for i in range(LOOKBACK, len(main) + int(next_only)):
        design = features(main[:i], bonus[:i])
        if i == len(main) or (not next_only and i >= WARMUP):
            weights = np.linalg.solve(gram, rhs)
            scores = design @ weights
            if not np.isfinite(scores).all():
                raise ValueError("non-finite pair scores")
            # Ties go to the last two in the existing target-specific neutral order.
            neutral = subset.rank_order(np.ones(37), i+1)
            pos = np.argsort(neutral)
            priority = 37*np.minimum(pos[LEFT], pos[RIGHT]) + np.maximum(pos[LEFT], pos[RIGHT])
            top = np.lexsort((priority, np.round(scores, 12)))[-1]
            pair = (int(LEFT[top]+1), int(RIGHT[top]+1))
            yield i, tuple(sorted(neutral[-2:])), pair, weights.tolist()
        # The production target has no outcome. Never create an artificial row.
        if i == len(main):
            return
        gram += design.T @ design / len(LEFT)
        rhs += design.T @ (safe_pairs(main[i]) - BASE) / len(LEFT)


def replace_pair(order, pair):
    """Return a 37-number order, changing only the seats that need to be exchanged."""
    if (sorted(order) != list(range(1, 38)) or len(pair) != 2
            or len(set(pair)) != 2 or not set(pair).issubset(order)):
        raise ValueError("invalid ranking or pair")
    leaving = [n for n in order[:35] if n in pair]
    entering = [n for n in order[35:] if n not in pair]
    swaps = dict(zip(leaving, entering, strict=True))
    swapped = [swaps.get(n, n) for n in order[:35]] + sorted(pair)
    return swapped, swaps


def next_pair(main, bonus):
    """One next-draw prediction from a strictly preceding, complete prefix."""
    return next(pair_plans(main, bonus, next_only=True))


def fixed_tickets(order, pair, tickets):
    """Apply the same minimal substitution to the final v4 seats as in replay."""
    validate_portfolio(tickets)
    if set(range(1, 38)).difference(*tickets) != set(order[35:]):
        raise ValueError("base seats disagree with subset order")
    _, changes = replace_pair(order, pair)
    final = [tuple(sorted(changes.get(n, n) for n in t)) for t in tickets]
    validate_portfolio(final)
    if set(range(1, 38)).difference(*final) != set(pair):
        raise ValueError("fixed-seats exclusion mismatch")
    return final, changes
