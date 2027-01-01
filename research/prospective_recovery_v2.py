"""Research-only primitives; no production or legacy ledger writes."""
import hashlib
import json
import math
from datetime import datetime, time, timezone, timedelta

JST = timezone(timedelta(hours=9))
FIRST_TARGET = 707
ALPHA = 0.05

def digest(record):
    return hashlib.sha256(json.dumps(record, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()

def validate_vector(p):
    if len(p) != 37 or any(not math.isfinite(v) or not 0 < v < 1 for v in p) or not math.isclose(sum(p), 7, rel_tol=0, abs_tol=1e-9):
        raise ValueError("invalid inclusion vector")

def seal(target, latest, draw_date, now, p, manifest_sha, history_sha, previous_sha):
    if target < FIRST_TARGET or target != latest + 1:
        raise ValueError("not next prospective target")
    if now.tzinfo is None or now.astimezone(JST) >= datetime.combine(draw_date, time(0), JST):
        raise ValueError("conservative pre-draw deadline passed")
    validate_vector(p)
    for value in (manifest_sha, history_sha, previous_sha):
        if len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
            raise ValueError("invalid SHA256")
    record = dict(target=target, latest=latest, draw_date=draw_date.isoformat(), frozen_at=now.astimezone(JST).isoformat(), inclusion=list(p), manifest_sha=manifest_sha, history_sha=history_sha, previous_sha=previous_sha, research_only=True)
    return dict(record, record_sha=digest(record))

def factor(p, actual):
    validate_vector(p)
    if len(actual) != 7 or len(set(actual)) != 7 or any(type(n) is not int or not 1 <= n <= 37 for n in actual):
        raise ValueError("invalid result")
    return sum(p[n-1] for n in actual) / (49/37)

def monitor(first, pairs, manifest_sha, *, include_series=False):
    if first < FIRST_TARGET:
        raise ValueError("legacy target prohibited")
    previous = "0"*64
    level = peak = 1.0
    series = []
    for i, (frozen, grade) in enumerate(pairs):
        record = dict(frozen)
        sha = record.pop("record_sha")
        if digest(record) != sha or record["previous_sha"] != previous or record["manifest_sha"] != manifest_sha or record["target"] != first+i:
            raise ValueError("invalid freeze chain")
        if seal(record["target"], record["latest"], datetime.fromisoformat(record["draw_date"]).date(), datetime.fromisoformat(record["frozen_at"]), record["inclusion"], manifest_sha, record["history_sha"], previous) != frozen:
            raise ValueError("invalid freeze")
        if grade["target"] != record["target"] or grade["freeze_sha"] != sha or grade["verification"] != "verified_two_result_sources":
            raise ValueError("untrusted or mismatched grade")
        level *= factor(record["inclusion"], grade["actual"])
        if not math.isfinite(level):
            raise ValueError("e-value overflow")
        peak = max(peak, level)
        if include_series:
            series.append({"round": record["target"], "e_value": level})
        previous = sha
    result = dict(verified_draws=len(pairs), current_e_value=level, max_e_value=peak, threshold=1/ALPHA, threshold_crossed=peak>=1/ALPHA, production_promotion=False, research_only=True)
    if include_series:
        result["series"] = series
    return result
