"""Separate, settled recovery archive projection; never an issued forecast."""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
from public_issued_prediction import checked_numbers, forecast_group, grade, parse_round, read_csv, trusted_draws, TRUST

VERSION = "recovered-unissued-result-public-v1"
REASON = "publication_failed_recovered_from_predraw_log_not_formally_issued"
NAMES = ("production_publication_recovery_ledger.jsonl", "predictions.csv",
         "prediction_corrections.csv", "actual_results.csv", "recovered_prediction_reconciliation.csv")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def stamp(value):
    t = datetime.fromisoformat(value)
    require(t.tzinfo is not None, "timezone required")
    return t


def yen(text):
    require(isinstance(text, str) and re.fullmatch(r"(?:0|[1-9]\d*|[1-9]\d{0,2}(?:,\d{3})+)円", text), "invalid payout")
    return int(text[:-1].replace(",", ""))


def preview(root: Path, source: dict) -> tuple[dict, dict]:
    out = root / "loto7_agent_output"
    paths = [out / name for name in NAMES]
    empty = {"version": VERSION, "status": "not_available", "tickets": []}
    if not paths[0].is_file():
        return empty, {}
    hashes = {}
    try:
        for path in paths:
            if path.is_file():
                hashes["recovery_" + path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
        events = [json.loads(line) for line in paths[0].read_text(encoding="utf-8").splitlines()]
        ids = {e["event_id"]: e for e in events}
        require(len(ids) == len(events), "duplicate recovery event")
        latest = source["latest"]["round"]
        require(type(latest) is int, "invalid source round")
        registrations = [e for e in events if e.get("event_type") == "register_actual_generated_predictions"
                         and type(e.get("target_round")) is int and e["target_round"] <= latest]
        if not registrations or source.get("status") != "ok" or source.get("verification") != TRUST:
            return empty, hashes
        target = max(e["target_round"] for e in registrations)
        matches = [e for e in registrations if e["target_round"] == target]
        require(len(matches) == 1, "duplicate recovery registration")
        reg = matches[0]
        archive = ids[reg["source_event_id"]]
        for e in (reg, archive):
            require(e["schema"] == "production-publication-recovery-ledger-v1"
                    and e["target_round"] == target and e["canonical_publication_status"] == "not_committed"
                    and e["official_publication_at_jst"] is None
                    and e["excluded_from_formal_issued_roi"] is True
                    and e["excluded_from_prospective_oos"] is True, "invalid archive scope")
        require(reg["actual_prediction_result"] is True and reg["separate_result_reconciliation"] is True
                and reg["reason"] == REASON and archive["event_type"] == "archive_failed_publication"
                and archive["workflow_conclusion"] == "failure" and archive["purchase_verified"] is False
                and archive["base_round"] == target-1 and archive["distinct_numbers"] == 35,
                "unverified recovery registration")
        date = archive["draw_date"]
        cutoff = stamp(date + "T18:00:00+09:00")
        made = stamp(archive["generated_at_jst"])
        registered = stamp(reg["archive_recorded_at_jst"])
        require(made < cutoff <= stamp(archive["archive_recorded_at_jst"]) <= registered,
                "invalid recovery timestamps")
        ids5 = reg["prediction_ids"]
        require(isinstance(ids5, list) and len(ids5) == len(set(ids5)) == 5, "invalid recovery IDs")
        predictions = read_csv(paths[1])
        corrections = read_csv(paths[2])
        raw = forecast_group([r for r in predictions if r["prediction_id"] in ids5], target, required=True)
        invalid = {r["prediction_id"] for r in corrections if r.get("action") == "invalidate"}
        require(not any(parse_round(r.get("target_round")) == target and r["prediction_id"] not in invalid
                        for r in predictions), "recovery conflicts with active issue")
        require([r["prediction_id"] for r in raw] == ids5, "recovery IDs disagree")
        digest = archive["source_data_sha256"]
        require(isinstance(digest, str) and re.fullmatch(r"[0-9a-f]{64}", digest), "invalid source SHA")
        numbers = [{"ticket": int(r["ticket"]), "numbers": checked_numbers(r["predicted_numbers"], 7)} for r in raw]
        require(numbers == archive["tickets"] and len({n for t in numbers for n in t["numbers"]}) == 35,
                "archive tickets differ")
        for r in raw:
            require(r["model_version"] == archive["model_version"] and r["data_sha256"] == digest
                    and stamp(r["prediction_created_at_jst"]) == made
                    and r["target_draw_date_estimate"] == date, "prediction metadata mismatch")
            event = [c for c in corrections if c["prediction_id"] == r["prediction_id"]]
            require(len(event) == 1 and event[0]["action"] == "invalidate" and event[0]["reason"] == REASON
                    and stamp(event[0]["corrected_at_jst"]) == registered
                    and event[0]["observed_data_sha256"] == event[0]["expected_data_sha256"] == digest,
                    "missing recovery exclusion")
        actual = trusted_draws(out).get(target)
        if actual is None or not paths[4].is_file():
            return empty, hashes
        require(actual["date"] == date, "draw date disagreement")
        if target == latest:
            require(all(actual[k] == source["latest"][k] for k in ("date", "main", "bonus")), "source result disagreement")
        actual_rows = [r for r in read_csv(paths[3]) if parse_round(r["round"]) == target and
                       r["source_status"] == "ok" and r["source_verification"] == TRUST]
        require(len(actual_rows) == 1, "trusted draw identity disagreement")
        actual_row = actual_rows[0]
        scored = grade(raw, actual)
        reconciled = [r for r in read_csv(paths[4]) if parse_round(r["target_round"]) == target]
        require(len(reconciled) == 5 and {r["prediction_id"] for r in reconciled} == set(ids5), "reconciliation IDs disagree")
        recon = {r["prediction_id"]: r for r in reconciled}
        tickets = []
        for i, (num, score) in enumerate(zip(numbers, scored)):
            row = recon[ids5[i]]
            require(int(row["ticket"]) == num["ticket"] and checked_numbers(row["predicted_numbers"], 7) == num["numbers"]
                    and row["result_id"] == actual_row["result_id"] and row["actual_draw_date"] == date
                    and checked_numbers(row["actual_main_numbers"], 7) == actual["main"]
                    and checked_numbers(row["actual_bonus_numbers"], 2) == actual["bonus"]
                    and row["model_version"] == archive["model_version"]
                    and int(row["main_hits"]) == score["main_hits"] and int(row["bonus_hits"]) == score["bonus_hits"]
                    and row["grade"] == score["grade"] and not row["purchase_cost"] and not row["net_result"],
                    "reconciliation disagreement")
            payout = 0 if score["grade"] == "はずれ" else yen(actual_row[score["grade"] + "当選金額"])
            require(yen(row["prize_amount"]) == payout, "payout disagreement")
            tickets.append({**num, **score, "reference_payout_yen": payout})
        payout = sum(t["reference_payout_yen"] for t in tickets)
        return {"version": VERSION, "status": "verified_recovered_unissued",
                "round": target, "draw_date": date, "generated_at_jst": archive["generated_at_jst"],
                "registered_at_jst": reg["archive_recorded_at_jst"],
                "main": actual["main"], "bonus": actual["bonus"], "tickets": tickets,
                "reference_payout_yen": payout, "reference_cost_yen": 1500,
                "officially_issued": False, "purchase_verified": False,
                "excluded_from_formal_issued_roi": True, "excluded_from_prospective_oos": True}, hashes
    except (OSError, ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError):
        # Hide numbers on any inconsistency without breaking the formal dashboard.
        return {**empty, "status": "inconsistent"}, hashes
