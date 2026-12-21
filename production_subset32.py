"""Fixed subset ranking for new issues. No runtime formula execution or checkpoint reads."""
import hashlib
import json
import re
import numpy as np

FIRST_TARGET = 709
VERSION = "subset32-no20-v1"
NUMBERS, PICKS, MIN_TRAIN = 37, 7, 100
BLOCK, FOLDS = 8, 3
SIGNALS = ("hot20", "hot80", "decay", "gap", "pair")
MASKS = range(1 << len(SIGNALS))


def subset_name(mask):
    return "+".join(s for i, s in enumerate(SIGNALS) if mask & (1 << i)) or "uniform"



def subset_work(mask, end):
    terms = (20, 80, min(end, 160), end, end * NUMBERS)
    return sum(n for i, n in enumerate(terms) if mask & (1 << i))


def choose_subset(train, end, *, no20=False):
    if train.shape != (len(MASKS), FOLDS) or not np.isfinite(train).all():
        raise ValueError("invalid selection window")
    floor = train.min(axis=1)
    eligible = [m for m in MASKS[1:] if floor[m] > 1e-12 and not (no20 and m & 1)]
    return max(eligible, default=0, key=lambda m: (floor[m]/subset_work(m, end), -m))



def feature_vectors(prior: np.ndarray) -> dict[str, np.ndarray]:
    """All features depend solely on already-observed draws."""
    x = np.asarray(prior)
    if (x.ndim != 2 or x.shape[1] != NUMBERS or len(x) < MIN_TRAIN
            or not np.issubdtype(x.dtype, np.integer)
            or not np.all((x == 0) | (x == 1))
            or not np.all(x.sum(axis=1, dtype=np.int64) == PICKS)):
        raise ValueError("invalid prior seven-of-37 history")
    wide = x.astype(np.int64, copy=False)
    def norm(values):
        a = np.asarray(values, dtype=np.float64)
        if a.shape != (NUMBERS,) or not np.all(np.isfinite(a)) or np.any(a < 0):
            raise ValueError("invalid historical signal feature")
        return (a + 0.05) / (float(a.mean()) + 0.05)
    f20 = wide[-20:].mean(axis=0)
    f80 = wide[-80:].mean(axis=0)
    n = min(len(x), 160)
    weights = np.exp2(-np.arange(n - 1, -1, -1, dtype=float) / 30.0)
    decay = weights @ wide[-n:] / weights.sum()
    last_seen = np.where(wide != 0, np.arange(len(x))[:, None], -1).max(axis=0)
    gap = len(x) - 1 - last_seen
    co = wide.T @ wide  # int64 BEFORE multiply; no legacy int8 wrap
    last = np.flatnonzero(wide[-1])
    den = np.maximum(wide.sum(axis=0, dtype=np.int64)[last], 1)
    pair = (co[:, last] / den).mean(axis=1)
    return {
        "uniform": np.ones(NUMBERS, dtype=np.float64),
        "hot20": norm(f20),
        "hot80": norm(f80),
        "cold20": norm(1.0 - f20),
        "decay": norm(decay),
        "gap": norm(1.0 / (1.0 + gap / 15.0)),
        "pair": norm(pair),
    }



def probabilities(prior):
    f = feature_vectors(prior)
    inputs = np.stack([f[name] for name in SIGNALS])
    masks = np.arange(32)[:, None]
    weights = (masks >> np.arange(5)) & 1
    raw = (weights @ inputs) / np.maximum(1, weights.sum(axis=1, keepdims=True))
    odds = np.exp(np.clip((raw - raw.mean(axis=1, keepdims=True)) /
                          (1 + raw.std(axis=1, keepdims=True)), -5., 5.))
    lo = np.zeros((32, 1))
    hi = np.full_like(lo, 50.)
    for _ in range(58):
        mid = (lo + hi) / 2
        high = np.clip(odds * mid, 1e-9, 1-1e-9).sum(axis=1, keepdims=True) > PICKS
        hi = np.where(high, mid, hi)
        lo = np.where(high, lo, mid)
    q = np.clip(odds * ((lo+hi)/2), 1e-9, 1-1e-9)
    if not np.allclose(q.sum(axis=1), PICKS, atol=1e-8, rtol=0):
        raise ValueError("invalid subset scores")
    return q


def block_scores(x, blocks):
    start = len(x) - blocks*BLOCK
    if start < MIN_TRAIN:
        raise ValueError("insufficient combination history")
    expected = PICKS / NUMBERS
    scores = []
    for i in range(start, len(x)):
        p = probabilities(x[:i])
        y = x[i].astype(float)
        scores.append((y*np.log(p/expected) + (1-y)*np.log((1-p)/(1-expected))).mean(axis=1))
    result = np.array(scores).T.reshape(32, blocks, BLOCK).mean(axis=2)
    result[0] = 0
    return result


def rank_order(q, target):
    """Break ties identically for the selector, its control and the single retry."""
    def key(number):
        salt = f"{VERSION}|{target}|{number}".encode()
        return -q[number-1], hashlib.sha256(salt).digest()
    return sorted(range(1, NUMBERS+1), key=key)


def rank_prefix(x):
    """Pure historical selector. Each prefix is evaluated for its next draw only."""
    target = len(x) + 1
    current = probabilities(x)
    train = block_scores(x, FOLDS)
    mask = choose_subset(train, len(x), no20=True)
    q = current[mask] / PICKS
    ranking = rank_order(q, target)
    model = f"{VERSION}-m{mask:02d}"
    meta = dict(version=VERSION, target=target, mask=mask, signals=subset_name(mask),
                unrestricted_mask=choose_subset(train, len(x)), excluded="frequency20",
                window=[target-24, target-1], selected_edges=train[mask].tolist(),
                tie_break="sha256(version|target|number)", uniform_fallback=mask == 0)
    return q, ranking, model, meta


def production_rank(x, target):
    """Initial rank only. The v4 publisher must also check historical payouts."""
    if type(target) is not int or target < FIRST_TARGET or len(x) != target - 1:
        raise ValueError("invalid subset production boundary")
    return rank_prefix(x)


# A no-winner draw is explicitly labelled in both source columns. Empty,
# malformed or inconsistent prize data must never authorize a different model.
_AMOUNT = re.compile(r"(?:[1-9][0-9]*|[1-9][0-9]{0,2}(?:,[0-9]{3})+)円")
_COUNT = re.compile(r"(?:[1-9][0-9]*|[1-9][0-9]{0,2}(?:,[0-9]{3})+)口")
RETRY_POLICY = "unawarded-first-uniform-v1"


def _unawarded_draws(rows):
    from production_roi_cash35_v2 import CashAgentConfig

    for row in rows[-CashAgentConfig().lookback:]:
        count = row.get("1等口数")
        amount = row.get("1等当選金額")
        unawarded = count == amount == "該当なし"
        if not unawarded and "1等口数" in row and not _COUNT.fullmatch(count or ""):
            raise ValueError("invalid first-prize count for subset layout")
        for grade in range(2 if unawarded else 1, 7):
            raw = row.get(f"{grade}等当選金額") or ""
            if not _AMOUNT.fullmatch(raw) or int(raw[:-1].replace(",", "")) > 10**15:
                raise ValueError("missing or invalid public payout for subset layout")
        if unawarded:
            yield tuple(sorted(map(int, row["本数字"].split()))), row["回別"]


def unawarded_matches(rows, ranking):
    """Identify collisions before swaps, in chronological order."""
    groups = {tuple(sorted(ranking[i:i+PICKS])): i//PICKS+1
              for i in range(0, 35, PICKS)}
    return [{"draw": draw, "initial_ticket": groups[group]}
            for group, draw in _unawarded_draws(rows) if group in groups]


def resolve_layout_rank(rows, primary):
    """Preflight v2's five initial groups on validated, canonical prior rows.

    Only a confirmed unawarded first prize may change the initial order.
    The chosen order must still pass the unmodified v2/v3/v4 cash pipeline.
    """
    _, ranking, model, details = primary
    target = len(rows) + 1
    if details["target"] != target:
        raise ValueError("subset payout history and rank target disagree")
    matches = unawarded_matches(rows, ranking)
    if not matches:
        return primary
    if details["mask"] == 0:
        raise ValueError("unawarded first prize already in uniform layout")
    # No random restarts, outcome search or fallback after another failure.
    q = np.full(NUMBERS, 1.0 / NUMBERS)
    order = rank_order(q, target)
    retry = dict(policy=RETRY_POLICY, initial_model=model, initial_mask=details["mask"],
                 initial_signals=details["signals"], initial_edges=details["selected_edges"],
                 matches=matches)
    meta = dict(details, mask=0, signals="uniform", selected_edges=[0.0]*FOLDS,
                uniform_fallback=True, payout_retry=retry)
    return q, order, f"{VERSION}-m00-retry-m{details['mask']:02d}", meta


def verify_before_append(rows, state, target):
    """Recompute both the initial choice and any documented exception."""
    if target < FIRST_TARGET:
        return
    from production_roi_cash35_v2 import training_arrays_from_canonical_rows
    x, _, _ = training_arrays_from_canonical_rows(rows)
    _, order, model, details = resolve_layout_rank(rows, production_rank(x, target))
    if (state.get("production_rank_order") != order
            or state.get("production_rank_top35") != order[:35]
            or state.get("production_rank_excluded_numbers") != order[35:]
            or state.get("production_rank_model_version") != model
            or state.get("production_ranking_method") != VERSION
            or json.dumps(state.get("production_subset32"), sort_keys=True, allow_nan=False)
            != json.dumps(details, sort_keys=True, allow_nan=False)):
        raise RuntimeError("refusing ROI v4 Production with invalid subset ranking")
