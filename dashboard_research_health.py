"""Read-only, minimal public projection of the four-axis research monitor."""
from __future__ import annotations

import math
from research_health_monitor import collect, WORKERS, timestamp

VERSION = "dashboard-research-health-v1"
AUTHORITY = ("forecast_skill_established", "production_change_authorized", "new_trials_authorized")
OP = set("UNCONFIRMED RUNNING PENDING RUN_OVERDUE SUCCESS FAILED CANCELLED SKIPPED TIMED_OUT OTHER_CONCLUSION SUCCESS_BUT_OVERDUE".split())
SAFETY = set("UNCONFIRMED SOURCE_UNVERIFIED PROVENANCE_INVALID BLOCKED_MISSING_PREFROZEN_701 WAIT_FOR_RESEARCH_GUARD WAIT_FOR_INDEPENDENT_SOURCE REFRESH_REGISTERED_SCIENCE INVALID_SCIENTIFIC_REVIEW READY_FOR_BOUNDED_RESEARCH WAIT_FOR_NEW_DATA WAITING_FOR_RESULT READY_TO_GRADE RECOVERY_EVIDENCE_INVALID RESEARCH_ONLY attention checked_healthy healthy ok pass warning blocked".split())
ARTIFACT = set("MISSING_OR_INVALID CURRENT SOURCE_UNVERIFIED STALE_SAFETY_HELD STALE_OR_MISMATCHED CURRENT_PREFROZEN GRADE_PENDING UNCONFIRMED".split())
SCIENCE = set("FORECAST_SKILL_NOT_ESTABLISHED ORIGINAL_PROTOCOL_BLOCKED PROSPECTIVE_MONITORING UNCONFIRMED HISTORICAL_ONLY EVIDENCE_NOT_CURRENT_OR_UNCONFIRMED NOT_A_FORECAST_TEST".split())


def code(value, allowed):
    return value if isinstance(value, str) and value in allowed else "UNCONFIRMED"


def integer(value):
    return value if type(value) is int and 0 <= value <= 2**53 - 1 else None


def finite(value):
    return value if type(value) in (int, float) and 0 <= value <= 1e300 and math.isfinite(value) else None


def dated(value, now):
    try:
        return value if timestamp(value) <= now else None
    except (AttributeError, ValueError, TypeError, OverflowError):
        return None


def item(value, now):
    return {"status": code(value["status"], ARTIFACT),
            "round": integer(value.get("reported_round", value.get("latest"))),
            "pending_target": integer(value.get("pending_target")),
            "last_activity_at": dated(value.get("last_activity_at"), now)}


def project(root, runs, now, source_round):
    base = {"version": VERSION, "checked_at": now.isoformat(timespec="seconds"),
            "status": "unavailable", **dict.fromkeys(AUTHORITY, False)}
    try:
        report = collect(root, runs or {}, now)
        if (any(report.get(k) is not False for k in AUTHORITY)
                or type(report.get("source_trusted")) is not bool
                or type(source_round) is not int or report.get("latest_source_round") != source_round
                or set(report["workers"]) != set(WORKERS)):
            return base
        rows = {}
        for name in WORKERS:
            row = report["workers"][name]
            op, safe, artifact, science = (row[k] for k in ("operation", "safety", "artifact", "science"))
            if science.get("promotion_authorized") is not False or science.get("forecast_skill_established", False) is not False:
                return base
            checked_artifact = ({k: item(artifact[k], now) for k in ("heartbeat", "readiness", "priority_queue")}
                                if name == "always_on" else {"main": item(artifact, now)})
            checked_safety = ({k: code(safe[k], SAFETY) for k in ("legacy", "independent")}
                              if name == "accuracy_extension" else {"main": code(safe, SAFETY)})
            created = dated(op.get("created_at"), now)
            run_id = integer(op.get("run_id"))
            op_status = code(op["status"], OP) if created and run_id else "UNCONFIRMED"
            rows[name] = {
                "operation": {"status": op_status, "run_id": run_id if created and run_id else None,
                              "created_at": created if run_id else None, "tolerance_hours": WORKERS[name][1]},
                "safety": checked_safety, "artifact": checked_artifact,
                "science": {"status": code(science["status"], SCIENCE),
                            "verified_draws": integer(science.get("verified_draws")),
                            "current_e_value": finite(science.get("current_e_value")),
                            "threshold": finite(science.get("threshold"))},
            }
        return {**base, "status": "available", "latest_source_round": source_round,
                "source_trusted": report["source_trusted"], "workers": rows}
    except (OSError, ValueError, TypeError, KeyError, AttributeError, ImportError, OverflowError):
        # Missing legacy artifacts may not suppress other public dashboard data.
        return base
