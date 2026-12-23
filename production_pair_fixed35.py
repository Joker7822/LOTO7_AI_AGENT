"""Operator-selected post-v4 pair substitution, only for new 709+ publications.

The registered v4 ledger validator checks the complete original layout in a
temporary directory. Only the independently rechecked final five rows go to the
canonical append-only ledger. No research outputs or stored weights are inputs.
"""
from datetime import datetime
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import audit_ledger as ledger
import loto7_v4_runner as v4
import production_pair_ridge as ridge
from production_publication_deadline import check as check_deadline
import production_subset32 as subset
import production_ticket_geometry35 as geometry
from production_roi_cash35_v2 import training_arrays_from_canonical_rows

from production_pair_evidence import (
    FIRST_TARGET, VERSION, LEGACY_VERSION, SELECTION_AUTHORITY, OBJECTIVE,
    verify_frozen, evidence_digest,
)


def final_layout(rows, base, tickets):
    """Keep the subset rank and v4 provenance as the immutable pre-swap inputs."""
    target = len(rows) + 1
    policy = geometry.ROI_COOCCURRENCE_VERSION
    rank_model = base["production_rank_model_version"]
    if (target < FIRST_TARGET or base.get("target_round") != f"第{target}回"
            or base.get("production_ticket_policy_version") != policy
            or base.get("model_version") != f"{rank_model}+{policy}"
            or base.get("ticket_layout_sha256") != ledger.sha_text(geometry.render_ticket_csv(tickets))):
        raise RuntimeError("unexpected base for pair-fixed publication")
    main, bonus, _ = training_arrays_from_canonical_rows(rows)
    i, _, pair, weights = ridge.next_bonus_pair(main, bonus)
    previous_i, _, previous_pair, previous_weights = ridge.next_pair(main, bonus)
    if i != len(rows) or previous_i != i:
        raise RuntimeError("pair forecast does not match next target")
    final, swaps = ridge.fixed_tickets(base["production_rank_order"], pair, tickets)
    previous, previous_swaps = ridge.fixed_tickets(base["production_rank_order"], previous_pair, tickets)
    text = geometry.render_ticket_csv(final)
    details = {
        "version": VERSION, "selection_authority": SELECTION_AUTHORITY,
        "target": target, "trained_through": i, "target_outcome_used": False,
        "features": list(ridge.FEATURES), "weights": weights, "penalty": ridge.PENALTY,
        "objective": OBJECTIVE, "lookback": ridge.LOOKBACK,
        "control": {
            "version": LEGACY_VERSION, "weights": previous_weights,
            "excluded": list(previous_pair),
            "replacements": [[leave, enter] for leave, enter in previous_swaps.items()],
            "layout_sha256": ledger.sha_text(geometry.render_ticket_csv(previous)),
        },
        "pair_count": len(ridge.LEFT), "base_layout_sha256": base["ticket_layout_sha256"],
        "base_excluded": sorted(base["production_rank_excluded_numbers"]),
        "replacements": [[leave, enter] for leave, enter in swaps.items()],
        "excluded": list(pair), "final_layout_sha256": ledger.sha_text(text),
    }
    details["evidence_sha256"] = evidence_digest(details)
    state = dict(base, model_version=f"{rank_model}+{VERSION}+{policy}",
                 production_ticket_policy_role="v4_seats_then_bonus_aware_fixed_pair_substitution",
                 production_rank_scope="pre_substitution_subset32",
                 production_pair_fixed=details,
                 production_final_excluded_numbers=list(pair),
                 production_final_selected_numbers=sorted(set().union(*final)),
                 ticket_layout_sha256=details["final_layout_sha256"])
    return state, text


def freeze_new(csv_path, out_dir, rows, base_rows, base, digest):
    """Verify v4 first, rederive final seats and IDs, then append exactly once."""
    target = len(rows)+1
    preds = out_dir/"predictions.csv"
    corrections = out_dir/"prediction_corrections.csv"
    if target < FIRST_TARGET or ledger.sha_file(csv_path) != digest or ledger.read_csv(csv_path) != rows:
        raise RuntimeError("pair-fixed publication requires the exact source prefix")
    geometry.production_window_guard(datetime.fromisoformat(v4.now_jst()))
    if any(ledger.rno(r.get("target_round", "")) == target
           for r in ledger.active_prediction_rows(preds, corrections)):
        raise RuntimeError("target already frozen before pair-fixed validation")
    subset.verify_before_append(rows, base, target)
    base_tickets = [tuple(ledger.nums(r["numbers"])) for r in base_rows]
    proposed, text = final_layout(rows, base, base_tickets)
    # Use the unchanged v4 validator, including governance, full-history payout,
    # rank and layout checks. Its intermediate rows never reach predictions.csv.
    with TemporaryDirectory() as tmp:
        staging = Path(tmp)/"base.csv"
        count = ledger.append_current_predictions(rows, base_rows, staging, base, current_data_sha=digest)
        validated = ledger.read_csv(staging)
    if count != 5 or [r["ticket"] for r in validated] != list("12345"):
        raise RuntimeError("base ledger validation failed")
    prior = [tuple(ledger.nums(r["predicted_numbers"])) for r in validated]
    expected, expected_text = final_layout(ledger.read_csv(csv_path), base, prior)
    if (text != expected_text or json.dumps(proposed, sort_keys=True, allow_nan=False)
            != json.dumps(expected, sort_keys=True, allow_nan=False)):
        raise RuntimeError("pair-fixed recomputation mismatch")
    # Rank scores remain an input diagnostic. The final selection and full
    # ticket layout are recorded separately and bound to the publication.
    (out_dir/"candidate_tickets.csv").write_bytes(text.encode("utf-8"))
    v4.write_json(out_dir/"agent_state.json", proposed)
    if ((out_dir/"candidate_tickets.csv").read_bytes() != expected_text.encode("utf-8")
            or v4.load_json(out_dir/"agent_state.json", {}) != expected):
        raise RuntimeError("pair-fixed candidate or state changed before freeze")
    final = ledger.read_csv(out_dir/"candidate_tickets.csv")
    geometry.verify_source(csv_path, out_dir/"source_validation.json", target-1)
    if ledger.sha_file(csv_path) != digest:
        raise RuntimeError("source changed before pair-fixed freeze")
    if any(ledger.rno(r.get("target_round", "")) == target
           for r in ledger.active_prediction_rows(preds, corrections)):
        raise RuntimeError("target already frozen before pair-fixed append")
    created = v4.now_jst()
    # The verified publication day can differ from last_draw + 7 over holidays.
    source = json.loads((out_dir/"source_validation.json").read_text(encoding="utf-8"))
    if check_deadline(source, datetime.fromisoformat(created)) != target:
        raise RuntimeError("unexpected draw on publication day")
    issue_day = source["sources"]["official_schedule"]["date"]
    pending = []
    for row, ticket in zip(validated, final, strict=True):
        number, values = ticket["ticket"], ticket["numbers"]
        if number != row["ticket"]:
            raise RuntimeError("pair-fixed ticket index changed")
        pid = ledger.sha_text(f"{target}|{number}|{values}|{created}")[:20]
        pending.append(dict(row, prediction_id=pid, prediction_created_at_jst=created,
                            target_draw_date_estimate=issue_day, predicted_numbers=values,
                            model_version=expected["model_version"]))
    verify_frozen(pending, expected, target)
    geometry.production_window_guard(datetime.fromisoformat(created))
    ledger.append_csv(preds, pending, ledger.PRED_FIELDS)
    return expected, created, len(pending)
