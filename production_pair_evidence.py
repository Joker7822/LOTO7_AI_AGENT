"""Standard-library checks shared by the publisher, watchdog and ledger audit."""
import csv
import hashlib
import io
import math
import json

from production_disjoint35_policy import ROI_COOCCURRENCE_VERSION, validate_issued_rows

FIRST_TARGET = 709
LEGACY_VERSION = "pair-ridge-fixed-v1"
LEGACY_AUTHORITY = "explicit_operator_instruction_2026-12-21_no_proven_future_advantage"
VERSION = "pair-ridge-bonus-v2"
SELECTION_AUTHORITY = "explicit_operator_instruction_2026-12-24_no_proven_future_advantage"
OBJECTIVE = "conditional_any_prize_given_retained_main_and_bonus_v1"


def evidence_digest(info):
    payload = {k: v for k, v in info.items() if k != "evidence_sha256"}
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def render_layout(tickets):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(["ticket", "numbers", "sum", "odd_count"])
    for i, ticket in enumerate(tickets, 1):
        writer.writerow([i, " ".join(f"{n:02d}" for n in ticket),
                         sum(ticket), sum(n % 2 for n in ticket)])
    return "\ufeff" + stream.getvalue()


def _digest(tickets):
    return hashlib.sha256(render_layout(tickets).encode("utf-8")).hexdigest()


def verify_frozen(rows, publication, target):
    """Check the issued seats and undo each substitution to verify the original layout."""
    model = str(publication.get("model_version", ""))
    info = publication.get("production_pair_fixed")
    if ("+pair-ridge-" not in model and info is None
            and not any("+pair-ridge-" in str(r.get("model_version", "")) for r in rows)):
        return
    legacy = f"+{LEGACY_VERSION}+" in model
    version = LEGACY_VERSION if legacy else VERSION
    authority = LEGACY_AUTHORITY if legacy else SELECTION_AUTHORITY
    marker = f"+{version}+"
    validate_issued_rows(rows, target)
    ordered = sorted(rows, key=lambda r: int(r["ticket"]))
    tickets = [tuple(map(int, r["predicted_numbers"].split())) for r in ordered]
    excluded = sorted(set(range(1, 38)).difference(*tickets))
    if (target < FIRST_TARGET or not model.endswith(marker + ROI_COOCCURRENCE_VERSION)
            or any(r["model_version"] != model for r in ordered)
            or not isinstance(info, dict) or info.get("version") != version
            or info.get("selection_authority") != authority
            or info.get("target") != target or info.get("trained_through") != target-1
            or info.get("target_outcome_used") is not False
            or info.get("excluded") != excluded or info.get("final_layout_sha256") != _digest(tickets)):
        raise ValueError("pair-fixed evidence does not match the issued layout")
    before = info.get("base_excluded")
    swaps = info.get("replacements")
    weights = info.get("weights")
    if (not isinstance(before, list) or len(before) != 2
            or not all(type(n) is int and 1 <= n <= 37 for n in before) or before[0] >= before[1]
            or not isinstance(weights, list) or len(weights) != 6
            or not all(type(x) is float and math.isfinite(x) for x in weights)
            or not isinstance(swaps, list) or len(swaps) > 2
            or any(not isinstance(s, list) or len(s) != 2 or any(type(x) is not int for x in s)
                   for s in swaps)
            or sorted(s[0] for s in swaps) != sorted(set(excluded)-set(before))
            or sorted(s[1] for s in swaps) != sorted(set(before)-set(excluded))):
        raise ValueError("invalid pair-fixed exchange record")
    reverse = {added: removed for removed, added in swaps}
    original = [tuple(sorted(reverse.get(n, n) for n in t)) for t in tickets]
    if info.get("base_layout_sha256") != _digest(original):
        raise ValueError("pair-fixed base layout mismatch")
    if legacy:
        return
    if (info.get("objective") != OBJECTIVE or info.get("pair_count") != 666
            or info.get("features") != ["avoid26", "avoid52", "avoid104", "both104", "gap_sum", "bonus26"]
            or info.get("lookback") != 104 or info.get("penalty") != 10.0
            or info.get("evidence_sha256") != evidence_digest(info)):
        raise ValueError("pair-fixed bonus model evidence mismatch")
    control = info.get("control")
    if not isinstance(control, dict) or control.get("version") != LEGACY_VERSION:
        raise ValueError("pair-fixed control identity mismatch")
    pair = control.get("excluded")
    changes = control.get("replacements")
    coefficients = control.get("weights")
    if (not isinstance(pair, list) or len(pair) != 2
            or not all(type(n) is int and 1 <= n <= 37 for n in pair) or pair[0] >= pair[1]
            or not isinstance(coefficients, list) or len(coefficients) != 6
            or not all(type(x) is float and math.isfinite(x) for x in coefficients)
            or not isinstance(changes, list) or len(changes) > 2
            or any(not isinstance(s, list) or len(s) != 2 or any(type(x) is not int for x in s)
                   for s in changes)
            or sorted(s[0] for s in changes) != sorted(set(pair)-set(before))
            or sorted(s[1] for s in changes) != sorted(set(before)-set(pair))):
        raise ValueError("invalid pair-fixed control exchange")
    forward = dict(changes)
    prior = [tuple(sorted(forward.get(n, n) for n in t)) for t in original]
    if _digest(prior) != control.get("layout_sha256"):
        raise ValueError("pair-fixed control layout mismatch")
    return {"bonus": tickets, "previous": prior, "base": original}
