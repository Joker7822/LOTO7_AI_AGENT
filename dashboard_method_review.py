"""Read-only comparison of the locked portfolio and paired reference scores."""
import csv
import json
import math
from datetime import datetime
from pathlib import Path

from future_holdout_evidence import build_report
from production_model_adoption_audit import audit

KEYS = ("random", "champion", "matched_ensemble")


def require(ok):
    if not ok:
        raise ValueError("inconsistent prospective comparison")


def score(value):
    x = float(value)
    require(math.isfinite(x) and abs(x) < 100)
    return x


def decision(n, registered, passed, means):
    if n < 26:
        return "diagnostic_only" if not registered else "collecting"
    if not registered or not passed or min(means) <= 0:
        return "stop_review"
    return "human_review"


def compare(state, champion, rows, matched, latest):
    report, locked = build_report(state)
    require(locked and report["progress"]["round_sequence_valid"] is True)
    require(state["horizon_trusted_draws"] == 26)
    candidate = state["locked_candidate_version"]
    require(candidate and champion and candidate != champion)
    rounds = state["graded_rounds"]
    require(rounds == state["matched_ensemble_graded_rounds"] and rounds
            and rounds == list(range(state["start_target_round"], rounds[-1]+1))
            and rounds[-1] <= latest and len(rows) == len(matched) == len(rounds))
    history = []
    last = None
    for number, row, ref in zip(rounds, rows, matched):
        require(row["champion_version"] == champion and ref["ensemble_size"] == "32")
        require(all(row[k] == ref[k] for k in ("draw_date", "trusted", "source_verification", "holdout_score")))
        deadline = datetime.fromisoformat(row["draw_date"]+"T20:00:00+09:00")
        for item in (row, ref):
            freeze = datetime.fromisoformat(item["frozen_at_jst"])
            require(freeze.tzinfo is not None and freeze < deadline and (last is None or last < freeze))
            require(int(item["round"]) == number and item["holdout_version"] == candidate)
        last = deadline
        require(row["trusted"] in ("true","false") and
                (row["trusted"] == "true") == (row["source_verification"] == "verified_two_result_sources"))
        if row["trusted"] == "false":
            continue
        value = score(row["holdout_score"])
        point = {"round": number}
        for key in KEYS:
            source, field = (ref, "ensemble_mean_score") if key == "matched_ensemble" else (row, key+"_score")
            delta = score(source["delta_vs_"+key])
            require(abs(value - score(source[field]) - delta) <= 0.0000016)
            point[key] = delta
        history.append(point)
    n = len(history)
    require(0 < n <= 26 and n == state["trusted_draws"] == state["matched_ensemble_trusted_draws"])
    summaries = {}
    for key in KEYS:
        vals = [x[key] for x in history]
        wins = sum(v > 0 for v in vals)
        total = state["sum_delta_vs_"+key]
        require(abs(sum(vals)-total) <= n*0.00000051 and wins == state["wins_vs_"+key])
        summaries[key] = {"mean":round(total/n, 7), "wins":wins}
    gate = audit(champion={"model_version":champion}, holdout=report, issued={}, proposal=candidate)
    registered = report["confirmation_policy_timing"]["eligible_for_confirmatory_claim"] is True
    means = [s["mean"] for s in summaries.values()]
    half = n//2
    reversal = [k for k in KEYS if half and sum(p[k] for p in history[:half]) > 0
                and sum(p[k] for p in history[-half:]) <= 0]
    return {"weakening":reversal, "status":decision(n, registered, gate["candidate_review_ready"], means),
            "candidate":candidate, "champion":champion, "history":history, "summary":summaries,
            "excluded":len(rows)-n, "registered_before_results":registered,
            "reference_disagreement":min(means) < 0 < max(means),
            "automatic_promotion":False, "automatic_stop":False}


def project(out: Path, latest):
    def read(name):
        return json.loads((out/name).read_bytes())
    def ledger(name):
        with (out/name).open(encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))
    try:
        return compare(read("future_holdout_state.json"), read("model_champion.json")["model_version"],
                       ledger("future_holdout_results.csv"), ledger("future_holdout_matched_ensemble_results.csv"), latest)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError, csv.Error, IndexError):
        return {"status":"unverified"}
