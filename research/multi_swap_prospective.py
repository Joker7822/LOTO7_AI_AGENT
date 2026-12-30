"""Read-only, predeclared transform of verified Plan A issues. No ticket writes."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

import audit_ledger as ledger
import bonus_pair_comparison as plan
from first_prize_research import checked_source, load_json, numbers, sha_bytes, sha_object
from research import multi_swap_study as study

FIRST, LAST = 710, 734
POLICY = {
    "version": "plan-a-swap-ridge5-v1",
    "first_target": FIRST, "last_target": LAST,
    "baseline": "five officially frozen Plan A tickets",
    "candidate": "rolling ridge for grade 5 or better, up to two numbers per side",
    "update": "learn draw 709 once for initialization, then only after each decision",
    "primary": "draws with at least one prize, candidate minus baseline",
    "secondary": ["draws with grade 5 or better", "draws with grade 4 or better"],
    "analysis": "once after all 25 draws, report paired counts and descriptive two-sided sign p",
    "missing": "no backfill, no replacement, no partial inference",
    "automatic_promotion": False,
}
FILES = ("research/multi_swap_study.py", "research/multi_swap_prospective.py")
INPUT_DIGEST = "480250f2a8c4f2f54d056a885e8bf0350de71f8494e19c60ce3f102dc3b94df7"


def registration(repo):
    reg = load_json(repo/"research/multi_swap_oos/registration.json")
    if (reg["policy"] != POLICY or sha_object(reg["inputs"]) != INPUT_DIGEST
            or reg["code_sha256"] != {f: sha_bytes((repo/f).read_bytes()) for f in FILES}
            or (plan.FIRST_TARGET, plan.END, study.LAST, study.WINDOW, study.FOCUS)
            != (709, 734, 708, 104, 6)):
        raise ValueError("registered multi-swap protocol changed")
    return reg["inputs"]


def _initial_fit(inputs, history):
    if len(history) < FIRST-1 or sha_object(history[:FIRST-1]) != inputs["prefix_sha256"]:
        raise ValueError("history through draw 709 differs from registration")
    seed = inputs["through_708"]
    fit = study.RollingFit()
    fit.n, fit.gram, fit.rhs = seed["n"], np.array(seed["gram"]), np.array(seed["rhs"])
    if (fit.n != 584 or fit.gram.shape != (6, 6) or fit.rhs.shape != (6, 3)
            or not np.isfinite(fit.gram).all() or not np.isfinite(fit.rhs).all()):
        raise ValueError("invalid pre-study model")
    return fit


def _decision(fit, target, base, main, bonus, inputs):
    if len(main) != target-1 or len(bonus) != target-1 or fit.n != target-study.START:
        raise ValueError("decision requires the exact previous draw prefix")
    prior = study.levels(base, main[-study.WINDOW:], bonus[-study.WINDOW:])
    choices, x, _ = fit.choose(prior)
    index = choices[study.FOCUS]
    digest = sha_object([target, base, study.apply_move(base, index)])
    if target == FIRST and digest != inputs["first_comparison_sha256"]:
        raise ValueError("first comparison differs from the pre-draw commitment")
    return index, x, digest


def _finish(pairs):
    if list(pairs) != list(range(FIRST, LAST+1)):
        raise ValueError("all 25 consecutive paired draws required")
    result = {}
    for threshold, name in enumerate(("any_prize", "grade_5_or_better", "grade_4_or_better"), 1):
        flags = [(a >= threshold, b >= threshold) for a, b in pairs.values()]
        gain, loss = flags.count((False, True)), flags.count((True, False))
        result[name] = dict(plan_a=sum(a for a, _ in flags), candidate=sum(b for _, b in flags),
                            gained=gain, lost=loss, net=gain-loss)
        if threshold == 1:
            result[name]["paired_p"] = study.paired_p(gain, loss)
    return result


def evaluate(repo):
    """No interim effect estimates. Missing or inconsistent evidence blocks scoring."""
    inputs = registration(repo)
    out, path = repo/"loto7_agent_output", repo/"loto7.csv"
    history, _, digest = checked_source(path, out/"source_validation.json")
    fit = _initial_fit(inputs, history)
    raw = path.read_bytes()
    if sha_bytes(raw) != digest:
        raise ValueError("source changed during evaluation")
    lines = raw.splitlines(keepends=True)
    main, bonus, _ = study.training_arrays_from_canonical_rows(history[:LAST])
    corrections = out/"prediction_corrections.csv"
    if not corrections.is_file():
        raise ValueError("missing corrections ledger")
    rows = ledger.active_prediction_rows(out/"predictions.csv", corrections)
    actuals = {r["round"]: r for r in ledger.read_csv(out/"actual_results.csv")}
    pairs = {}
    for target in range(FIRST-1, LAST+1):
        i, key = target-1, f"第{target}回"
        issued = sorted((r for r in rows if r["target_round"] == key), key=lambda r: int(r["ticket"]))
        freeze, actual = plan._path(out, target), actuals.get(key)
        if not freeze.exists():
            if target > len(history) and not issued and not actual:
                return dict(status="awaiting_issuance", target=target, scored=len(pairs))
            raise ValueError(f"missing original Plan A freeze for draw {target}")
        snapshot = load_json(freeze)
        # Validate ledger, identity, timing and both portfolio hashes before selecting.
        plan._grade(target, snapshot, issued, None)
        if snapshot["publication"]["data_sha256"] != sha_bytes(b"".join(lines[:target])):
            raise ValueError(f"issuance source mismatch for draw {target}")
        base = [tuple(ledger.nums(r["predicted_numbers"])) for r in issued]
        index, x, commit = _decision(fit, target, base, main[:i], bonus[:i], inputs)
        if target > len(history):
            if actual:
                raise ValueError("actual ahead of verified source")
            return dict(status="awaiting_result", target=target, scored=len(pairs), comparison_sha256=commit)
        grades = plan._grade(target, snapshot, issued, actual)
        row = history[i]
        if (not grades or actual["draw_date"] != row["抽せん日"]
                or numbers(actual["main_numbers"], 7) != numbers(row["本数字"], 7)
                or numbers(actual["bonus_numbers"], 2) != numbers(row["ボーナス数字"], 2)):
            raise ValueError(f"unverified or inconsistent actual for draw {target}")
        observed = study.levels(base, main[i:i+1], bonus[i:i+1])[:, 0]
        if observed[0] != sum(grades["bonus"][k] for k in ("won", "ge4", "ge5")):
            raise ValueError("Plan A grade mismatch")
        if target >= FIRST:
            pairs[target] = int(observed[0]), int(observed[index])
        fit.learn(x, observed)
    return dict(status="complete", scored=len(pairs), comparison=_finish(pairs), automatic_promotion=False)


if __name__ == "__main__":
    print(json.dumps(evaluate(Path(".")), ensure_ascii=False, indent=2))
