"""Standard-library checks shared by the publisher, watchdog and ledger audit."""
import csv
import hashlib
import io
import math

from production_disjoint35_policy import ROI_COOCCURRENCE_VERSION, validate_issued_rows

FIRST_TARGET = 709
VERSION = "pair-ridge-fixed-v1"
SELECTION_AUTHORITY = "explicit_operator_instruction_2026-12-21_no_proven_future_advantage"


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
    marker = f"+{VERSION}+"
    if (marker not in model and info is None
            and not any(marker in str(r.get("model_version", "")) for r in rows)):
        return
    validate_issued_rows(rows, target)
    ordered = sorted(rows, key=lambda r: int(r["ticket"]))
    tickets = [tuple(map(int, r["predicted_numbers"].split())) for r in ordered]
    excluded = sorted(set(range(1, 38)).difference(*tickets))
    if (target < FIRST_TARGET or not model.endswith(marker + ROI_COOCCURRENCE_VERSION)
            or any(r["model_version"] != model for r in ordered)
            or not isinstance(info, dict) or info.get("version") != VERSION
            or info.get("selection_authority") != SELECTION_AUTHORITY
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
