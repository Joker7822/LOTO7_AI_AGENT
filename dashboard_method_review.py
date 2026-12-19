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
            "review_blockers":gate["reasons"], "excluded":len(rows)-n, "registered_before_results":registered,
            "reference_disagreement":min(means) < 0 < max(means),
            "automatic_promotion":False, "automatic_stop":False}


def overlap(picks):
    """Pairwise common numbers for the three historical candidates by draw."""
    require(len(picks) == 3 and all(len(series) == 24 for series in picks))
    counts = []
    for group in zip(*picks):
        require(all(len(row) == 7 and set(row) <= set(range(37)) for row in group))
        counts.extend(len(group[i] & group[j]) for i,j in ((0,1),(0,2),(1,2)))
    return {"common_total":sum(counts), "identical_pairs":counts.count(7), "pairs":len(counts)}


def cost(entry, previous):
    attempts, evaluated, skipped = (entry[k] for k in
        ("candidate_attempts", "candidates_evaluated", "duplicate_skips"))
    require(all(type(x) is int and x >= 0 for x in (attempts,evaluated,skipped))
            and attempts == evaluated + skipped and attempts > 0)
    gain = None
    if (evaluated and previous and previous["evaluation_data_sha256"] == entry["evaluation_data_sha256"]
            and previous["last_generation"] + attempts == entry["last_generation"]
            and previous["snapshot"].get("recent_candidate_memory",{}).get("scope")
            == entry["snapshot"]["recent_candidate_memory"]["scope"]):
        gain = (score(entry["best_historical_fitness"]) - score(previous["best_historical_fitness"])) * 1000 / evaluated
    return dict(attempts=attempts, evaluated=evaluated, skipped=skipped, gain_per_1000=gain)


def recursive_review(out, latest):
    """Replay already selected formulas on historical inputs, without executing generated programs."""
    import recursive_self_evolution_runtime as runtime
    import numpy as np

    state, chain = runtime.reload_checkpoint(out)
    require(state and chain and state == json.loads((out/runtime.STATE).read_bytes()))
    x, meta = runtime.history(out.parent)
    digest = meta["data_sha256"]
    require(len(x) == latest == state["recorded_rounds"] and state["evaluation_rounds"] == 24
            and state["evaluation_data_sha256"] == digest == chain[-1]["evaluation_data_sha256"]
            and meta["independent_source_verified"] is True and state["independent_source_verified"] is True
            and json.loads((out/"source_validation.json").read_bytes())["verification_provenance"]["draw_csv_sha256"] == digest
            and state["recent_candidate_memory"]["scope"] == runtime.evaluation_scope(x,digest))
    features, outcomes = runtime.evaluation_cache(x)
    best = state["hall_of_fame"][:3]
    require(len(best) == 3 and best[0] == state["research_champion"]
            and len({c["expression"] for c in best}) == 3)
    picks, scores, profiles = [], [], []
    unknown = 0
    for c in best:
        require(c["research_data_sha256"] == digest)
        expression = c["expression"]
        replay = runtime.assessment(features, outcomes, expression)
        require(c["assessment"]["historical_selection_only"] is True
                and c["assessment"]["prospective_improvement_proven"] is False)
        for field in ("fitness", "mean_log_edge_vs_uniform", "mean_top7_hits"):
            require(abs(score(replay[field])-score(c["assessment"][field])) < 1e-10)
        effects = runtime.input_profile(features,expression,replay)
        require(effects == c["input_effects"])
        profiles.append(runtime.profile_key(effects))
        unknown += sum(v is None for v in effects.values())
        scores.append(replay["fitness"])
        picks.append([set(np.argsort(-runtime.expression_inclusion(f,expression),kind="stable")[:7])
                      for f in features])
    require(scores == sorted(scores,reverse=True)
            and abs(scores[0]-score(chain[-1]["best_historical_fitness"])) < 1e-10)
    require(all(profiles.count(key) <= runtime.PROFILE_LIMIT for key in profiles))
    return dict(round=latest, historical_only=True, effective_profiles=len(set(profiles)),
                unknown_effects=unknown, fitness_spread=scores[0]-scores[-1],
                **overlap(picks), **cost(chain[-1],chain[-2] if len(chain)>1 else None))


def project(out: Path, latest):
    def read(name):
        return json.loads((out/name).read_bytes())
    def ledger(name):
        with (out/name).open(encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))
    try:
        result = compare(read("future_holdout_state.json"), read("model_champion.json")["model_version"],
                       ledger("future_holdout_results.csv"), ledger("future_holdout_matched_ensemble_results.csv"), latest)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError, csv.Error, IndexError):
        return {"status":"unverified"}
    try:
        result["recursive"] = recursive_review(out,latest)
    except (OSError, ImportError, ValueError, TypeError, KeyError, AttributeError, ArithmeticError, IndexError, RuntimeError):
        result["recursive"] = None
    return result
