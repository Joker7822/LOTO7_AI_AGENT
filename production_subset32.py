"""Fixed subset ranking for new issues. No runtime formula execution or checkpoint reads."""
import hashlib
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


def production_rank(x, target):
    if type(target) is not int or target < FIRST_TARGET or len(x) != target - 1:
        raise ValueError("invalid subset production boundary")
    current = probabilities(x)
    train = block_scores(x, FOLDS)
    mask = choose_subset(train, len(x), no20=True)
    q = current[mask] / PICKS
    # Target-specific ties avoid always excluding 36 and 37 under uniform fallback.
    def key(number):
        salt = f"{VERSION}|{target}|{number}".encode()
        return -q[number-1], hashlib.sha256(salt).digest()
    ranking = sorted(range(1, NUMBERS+1), key=key)
    model = f"{VERSION}-m{mask:02d}"
    meta = dict(version=VERSION, target=target, mask=mask, signals=subset_name(mask),
                unrestricted_mask=choose_subset(train, len(x)), excluded="frequency20",
                window=[target-24, target-1], selected_edges=train[mask].tolist(),
                tie_break="sha256(version|target|number)", uniform_fallback=mask == 0)
    return q, ranking, model, meta


def verify_before_append(rows, state, target):
    """Recompute ranking from canonical rows just before the existing ledger gate."""
    if target < FIRST_TARGET:
        return
    from production_roi_cash35_v2 import training_arrays_from_canonical_rows
    x, _, _ = training_arrays_from_canonical_rows(rows)
    _, order, model, details = production_rank(x, target)
    if (state.get("production_rank_order") != order
            or state.get("production_rank_model_version") != model
            or state.get("production_ranking_method") != VERSION
            or state.get("production_subset32") != details):
        raise RuntimeError("refusing ROI v4 Production with invalid subset ranking")
