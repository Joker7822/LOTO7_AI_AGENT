"""Historical walk-forward diagnostics. No forecast or candidate-selection authority."""
import hashlib
from pathlib import Path

import numpy as np
from production_subset32 import (SIGNALS, MASKS, subset_name, subset_work, choose_subset, block_scores)

import recursive_self_evolution_runtime as rt

BUDGET = 64
BLOCK = 8
FOLDS = 3
HEADING = "## Historical walk-forward audit"


def select(prefix, random_only, budget=BUDGET, trial=0, *, exclude=()):
    if type(budget) is not int or not 1 <= budget <= BUDGET:
        raise ValueError("invalid replay budget")
    # Never seed from the final CSV, the current archive or a validation outcome.
    source = dict(data_sha256=hashlib.sha256(prefix.tobytes()).hexdigest(),
                  latest_verification="historical_replay", recorded_rounds=len(prefix),
                  independent_source_verified=False)
    state, _ = rt._search(prefix, source, None, 4*budget, 0,
                          valid_limit=budget, random_only=random_only, replay_trial=trial,
                          exclude_families=exclude)
    stats = state["last_run_search"]
    if stats["assessment_attempts"] - stats["new_invalid_assessments"] != budget:
        raise ValueError("unequal search budgets")
    return state["research_champion"]


def edges(features, outcomes, expression):
    q = rt._window_inclusion(features, expression)
    y = outcomes.astype(np.float64)
    values = (y*np.log(q/rt.EXPECTED) + (1-y)*np.log((1-q)/(1-rt.EXPECTED))).mean(axis=1)
    if not np.isfinite(values).all():
        raise ValueError("invalid validation score")
    return values


def fold(x, end, budget=BUDGET, trial=0):
    if end < rt.MIN_TRAIN + rt.EVALUATION_ROUNDS or end+BLOCK > len(x):
        raise ValueError("invalid split")
    candidates = [select(x[:end], random_only, budget, trial) for random_only in (False, True)]
    features = [rt.feature_vectors(x[:t]) for t in range(end,end+BLOCK)]
    row = dict(train=[end-rt.EVALUATION_ROUNDS+1,end], test=[end+1,end+BLOCK], budget=budget)
    for label,c in zip(("evolution","random"),candidates):
        score = float(edges(features,x[end:end+BLOCK],c["expression"]).mean())
        train = c["assessment"]["mean_log_edge_vs_uniform"]
        row[label] = dict(formula=rt.digest(c["expression"]), train=train, test=score, gap=train-score)
    row["without"] = {
        family: float(edges(rt._neutral_rows(features, names), x[end:end+BLOCK],
                            candidates[0]["expression"]).mean())
        for family, names in rt.FAMILIES.items()
    }
    row["both_off"] = float(edges(rt._neutral_rows(features, rt.FAMILIES["frequency20"] +
                                                   rt.FAMILIES["frequency80"]),
                                  x[end:end+BLOCK], candidates[0]["expression"]).mean())
    return row


def screen(x, archive):
    # All three blocks have already been seen. A shortlist is for review only.
    features, outcomes = rt.evaluation_cache(x)
    rows = []
    for candidate in archive:
        values = edges(features,outcomes,candidate["expression"])
        if abs(float(values.mean())-candidate["assessment"]["mean_log_edge_vs_uniform"]) > 1e-10:
            raise ValueError("stale archive evaluation")
        blocks = values.reshape(FOLDS,BLOCK).mean(axis=1)
        rows.append((candidate["generation"],float(blocks.min()),bool(np.all(blocks > 0))))
    return rows


def diagnose(x, archive, budget=BUDGET):
    rows = [fold(x,len(x)-i*BLOCK,budget) for i in range(FOLDS,0,-1)]
    wins = sum(r["evolution"]["test"] > max(0,r["random"]["test"]) for r in rows)
    def avg(label, key):
        return float(np.mean([r[label][key] for r in rows]))
    ok = wins >= 2 and avg("evolution","test") > max(0,avg("random","test"))
    screened = screen(x,archive)
    return dict(folds=rows, wins=wins, train=avg("evolution","train"),
                test=avg("evolution","test"), gap=avg("evolution","gap"),
                random=avg("random","test"), screened=screened,
                shortlist=[g for g,_,passed in screened if passed and ok],
                decision="REVIEW_ONLY" if ok else "HOLD", promotion_authorized=False)


def render(result):
    lines = [HEADING, "", "Historical diagnostic only. No prospective evidence or promotion.",
             "Scores are mean marginal log-score differences versus uniform. Higher is better.",
             f"Each search starts from uniform with {result['folds'][0]['budget']} valid assessments per fold, including uniform.",
             "The 24-round selection window precedes each 8-round test. No live archive seeds.",
             "", "| Selection | Test | Evolution train | Evolution test | Random search test | Train minus test |",
             "|---|---|---:|---:|---:|---:|"]
    for row in result["folds"]:
        a,b = row["train"]
        c,d = row["test"]
        e = row["evolution"]
        lines.append(f"| {a}-{b} | {c}-{d} | {e['train']:+.8f} | {e['test']:+.8f} | "
                     f"{row['random']['test']:+.8f} | {e['gap']:+.8f} |")
    lines += ["", f"Mean test edge {result['test']:+.8f}, random search {result['random']:+.8f}, "
              f"train minus test {result['gap']:+.8f}.",
              f"Beat both baselines in {result['wins']}/3 folds. Method: {result['decision']}.",
              f"Historical review shortlist (generation IDs): {result['shortlist']}",
              "The archive screen reuses selected history. It is not validation of those formulas.",
              "Require a positive worst 8-round block and a method beating both baselines on average and in 2/3 folds.",
              "No feedback to evolution, budget, registered evidence or production."]
    lines.extend(["", "| Archive generation | Worst 8-draw edge | Positive in all three blocks |",
                  "|---:|---:|---|"])
    for generation, worst, stable in result["screened"]:
        lines.append(f"| {generation} | {worst:+.8f} | {'yes' if stable else 'no'} |")
    return "\n".join(lines)


TRIALS = 12
NULL_RUNS = 32


def median_band(values):
    # P(Binomial(12, 0.5) <= 2) = 79/4096 in each tail.
    a = np.sort(np.asarray(values, dtype=float))
    if a.shape != (TRIALS,) or not np.isfinite(a).all():
        raise ValueError("incomplete seed panel")
    return float(a[2]), float(np.median(a)), float(a[-3])


def null_panel(length):
    rng = np.random.default_rng(20261220)
    counts = {}
    for _ in range(NULL_RUNS):
        x = np.zeros((length, 37), dtype=np.int8)
        for row in x:
            row[rng.choice(37, 7, replace=False)] = 1
        end = length - BLOCK
        features = [rt.feature_vectors(x[:t]) for t in range(end, length)]
        for budget in (16, BUDGET):
            c = select(x[:end], False, budget)
            train = c["assessment"]["mean_log_edge_vs_uniform"]
            test = float(edges(features, x[end:], c["expression"]).mean())
            if not np.isfinite(train):
                raise ValueError("invalid null score")
            counts.setdefault(budget, []).append((train, test))
    return counts


def robust_blocks(values):
    blocks = np.asarray(values).reshape(FOLDS, BLOCK)
    return bool(np.all(blocks.sum(axis=1) - blocks.max(axis=1) > 0))


def feature_audit(panel, length):
    if len(panel) != TRIALS or any(len(rows) != FOLDS for rows in panel):
        raise ValueError("incomplete ablation panel")
    ends = list(range(length - BLOCK*FOLDS, length, BLOCK))
    if any([row["test"] for row in rows] != [[n+1, n+BLOCK] for n in ends]
           or any(set(row["without"]) != set(rt.FAMILIES) for row in rows)
           for rows in panel):
        raise ValueError("unaligned ablation panel")
    # Dominant input terms per number, averaged across the 24 prediction prefixes.
    n = length - (BLOCK*FOLDS+1)/2
    costs = dict(frequency20=20, frequency80=80, interval=n,
                 recency=np.mean([min(i, 160) for i in range(ends[0], length)]),
                 cooccurrence=n*rt.NUMBERS)
    full = np.array([[r["evolution"]["test"] for r in rows] for rows in panel])
    results = []
    for name in rt.FAMILIES:
        off = np.array([[r["without"][name] for r in rows] for rows in panel])
        delta = full - off
        if not np.isfinite(delta).all():
            raise ValueError("invalid ablation score")
        delta[np.abs(delta) <= 1e-12] = 0
        blocks = delta.mean(axis=0)
        active = int(np.count_nonzero(delta))
        status = "MIXED" if active else "NO_CHANGE"
        for sign, label in ((1, "RETEST"), (-1, "CHECK_REMOVAL")):
            if np.all(sign*blocks > 0):
                status = "POSITIVE_MEANS" if sign == 1 else "NEGATIVE_MEANS"
                if np.all((sign*delta > 0).sum(axis=0) > TRIALS//2):
                    status = label
        results.append(dict(name=name, off=off.mean(), diff=delta.mean(), blocks=blocks,
                            losses="/".join(map(str, (delta < 0).sum(axis=0))),
                            active=active, cost=costs[name], status=status,
                            priority=max(0., delta.mean()) / costs[name]))
    return sorted(results, key=lambda a: (a["status"] != "RETEST", -a["priority"], a["name"]))


def feature_report(panel, length):
    rows = feature_audit(panel, length)
    lines = ["### Feature group audit", "",
             "Fixed evolution formulas, one family replaced with uniform inputs at a time.",
             "Delta = full minus neutralized log score. Positive favors keeping the family.",
             "Block deltas follow the three test periods above, averaged over 12 seeds.",
             "Changed counts score differences above 1e-12 among 36 paired evaluations.",
             "RETEST / CHECK_REMOVAL require consistent block means and a strict seed majority in every block.",
             "Losses counts negative deltas per block out of 12. MEANS labels lack majority support in at least one block.",
             "Order favors RETEST then positive mean delta per estimated input term per number.",
             "Work is a feature construction proxy, not elapsed time. Exploratory only. No automatic changes.",
             "", "| Family | Without | Delta | Block 1 | Block 2 | Block 3 | Changed | Losses | Work | Priority | Status |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|"]
    for a in rows:
        blocks = " | ".join(f"{b:+.8f}" for b in a["blocks"])
        lines.append(f"| {a['name']} | {a['off']:+.8f} | {a['diff']:+.8f} | {blocks} | "
                     f"{a['active']}/36 | {a['losses']} | {a['cost']:.1f} | {a['priority']:.3e} | {a['status']} |")
    return lines


def restricted_score(x, end, trial, exclude):
    candidate = select(x[:end], False, BUDGET, trial, exclude=exclude)
    features = [rt.feature_vectors(x[:t]) for t in range(end, end+BLOCK)]
    return float(edges(features, x[end:end+BLOCK], candidate["expression"]).mean())


def refit_report(x, panel):
    lines = ["### Frequency exclusion before selection", "",
             "Same 12 seeds and three blocks. Each restricted search starts from uniform with 64 valid assessments.",
             "Excluded inputs become uniform before duplicate detection and scoring. Feature calculation still runs.",
             "Frozen masks the original winner only. Refit searches again. Higher scores favor the variant.",
             "Gain = refit minus full. Wins count positive gains by block. Bounds cover the conditional median seed gain.",
             "Exploratory reuse of known draws. No multiple comparison adjustment or automatic promotion.",
             "", "| Excluded | Full | Frozen | Refit | Gain | Gain vs random search | Wins by block | 96.14% lower | Upper |",
             "|---|---:|---:|---:|---:|---:|---|---:|---:|"]
    full = np.array([[r["evolution"]["test"] for r in rows] for rows in panel])
    control = np.array([[r["random"]["test"] for r in rows] for rows in panel])
    for groups in (("frequency20",), ("frequency80",), ("frequency20", "frequency80")):
        frozen = np.array([[r["without"][groups[0]] if len(groups) == 1 else r["both_off"]
                            for r in rows] for rows in panel])
        refit = np.array([[restricted_score(x, r["train"][1], trial, groups) for r in rows]
                          for trial, rows in enumerate(panel)])
        if refit.shape != (TRIALS, FOLDS) or not np.isfinite([refit, full, frozen, control]).all():
            raise ValueError("invalid frequency comparison")
        gain = refit - full
        low, _, high = median_band(gain.mean(axis=1))
        wins = "/".join(map(str, (gain > 1e-12).sum(axis=0)))
        lines.append(f"| {' + '.join(groups)} | {full.mean():+.8f} | {frozen.mean():+.8f} | "
                     f"{refit.mean():+.8f} | {gain.mean():+.8f} | {(refit-control).mean():+.8f} | "
                     f"{wins} | {low:+.8f} | {high:+.8f} |")
    return lines


def reliability(x, archive):
    result = diagnose(x, archive)
    panel = [result["folds"]]
    scores = [(result["test"], result["test"] - result["random"])]
    for trial in range(1, TRIALS):
        rows = [fold(x, row["train"][1], BUDGET, trial) for row in result["folds"]]
        panel.append(rows)
        edge = np.mean([r["evolution"]["test"] for r in rows])
        control = np.mean([r["random"]["test"] for r in rows])
        scores.append((edge, edge-control))
    bands = [median_band(series) for series in zip(*scores)]
    counts = null_panel(len(x))
    features, outcomes = rt.evaluation_cache(x)
    stable = [c["generation"] for c in archive
              if robust_blocks(edges(features, outcomes, c["expression"]))]
    passed = all(b[0] > 0 for b in bands)
    result["shortlist"] = [g for g in result["shortlist"] if passed and g in stable]
    if not result["shortlist"]:
        result["decision"] = "HOLD"
    lines = [render(result), "", "### Search reliability", "",
             "12 seeds on the same 24 test draws. Seed 0 is the replay above.",
             "96.14% median confidence intervals over search seeds conditional on fixed history.",
             "No interval for future draws. Two marginal intervals, no joint coverage claim.",
             "", "| Evolution minus | Lower | Median | Upper |", "|---|---:|---:|---:|"]
    for label, (low, mid, high) in zip(("Uniform", "Random search"), bands):
        lines.append(f"| {label} | {low:+.8f} | {mid:+.8f} | {high:+.8f} |")
    wins = sum(min(pair) > 0 for pair in scores)
    lines += ["", f"Both margins positive in {wins}/{TRIALS} seeds.",
              f"Archive IDs positive after removing any one draw per block: {stable}",
              "Review requires both positive lower bounds and deletion stability in addition to the original rules.",
              "", "### Uniform synthetic histories", "",
              f"{NULL_RUNS} paired simulations. One final 8-draw test per history. Descriptive only.",
              "Apparent gain means positive selection score and nonpositive test score.",
              "", "| Valid assessments | Positive selection | Apparent gain | Mean selection | Mean test |",
              "|---:|---:|---:|---:|---:|"]
    for budget, pairs in counts.items():
        train, test = np.asarray(pairs).T
        positive = train > 0
        lines.append(f"| {budget} | {positive.sum()} | {(positive & (test <= 0)).sum()} | "
                     f"{train.mean():+.8f} | {test.mean():+.8f} |")
    lines.extend(["", *feature_report(panel, len(x))])
    try:
        lines.extend(["", *refit_report(x, panel)])
    except (ArithmeticError, ValueError, TypeError) as exc:
        print("::warning::Frequency comparison unavailable", type(exc).__name__)
        lines.extend(["", "### Frequency exclusion before selection", "", "HOLD: incomplete comparison."])
    return "\n".join(lines)


# A fixed reference model per subset keeps formula search out of the comparison.
WINDOWS = 12


def subset_scores(x):
    return block_scores(x, WINDOWS + FOLDS)


def pair_effects(means):
    for i in range(len(SIGNALS)):
        for j in range(i+1, len(SIGNALS)):
            a, b = 1 << i, 1 << j
            pair = a | b
            effects = [means[k | pair] - means[k | a] - means[k | b] + means[k]
                       for k in MASKS if not k & pair]
            rescue = (max(means[a], means[b]) <= 0 and means[pair] > 1e-12)
            yield pair, means[pair] - max(means[a], means[b]), np.mean(effects), rescue


def subset_report(x):
    scores = subset_scores(x)
    if scores.shape != (len(MASKS), WINDOWS+FOLDS) or not np.isfinite(scores).all():
        raise ValueError("invalid combination scores")
    start = len(x) - WINDOWS*BLOCK
    test = scores[:, FOLDS:]
    means = test.mean(axis=1)
    work = [np.mean([subset_work(m, t) for t in range(start, len(x))]) for m in MASKS]
    lines = ["### All 32 feature subsets", "",
             "Fixed equal-weight averages of active signals. Empty = uniform. No evolution or fitting.",
             "Forward selector requires three positive preceding 8-draw blocks, maximizing worst edge per work unit.",
             "Fallback is uniform. Only prior scores determine each choice. Historical audit only.",
             "", "| Test draws | All subsets | Test edge | Production no20 | Test edge |", "|---|---|---:|---|---:|"]
    selected, restricted = [], []
    for i in range(WINDOWS):
        end = start + i*BLOCK
        m = choose_subset(scores[:, i:i+FOLDS], end)
        k = choose_subset(scores[:, i:i+FOLDS], end, no20=True)
        restricted.append(test[k, i])
        selected.append(test[m, i])
        lines.append(f"| {end+1}-{end+BLOCK} | {subset_name(m)} | {test[m,i]:+.8f} | {subset_name(k)} | {test[k,i]:+.8f} |")
    lines += ["", f"Selector mean {np.mean(selected):+.8f} versus uniform over {WINDOWS*BLOCK} draws.",
              f"Production no20 replay mean {np.mean(restricted):+.8f} versus uniform.",
              "Retrospective means by active family count, equally weighted across subsets.",
              "", "| Families | Count | Mean edge |", "|---:|---:|---:|"]
    for size in range(len(SIGNALS)+1):
        group = [means[m] for m in MASKS if bin(m).count('1') == size]
        lines.append(f"| {size} | {len(group)} | {np.mean(group):+.8f} |")
    lines += ["", "Priority = positive mean edge per estimated construction term, zero for nonpositive results.",
              "This descriptive ranking does not feed the forward selector. Work is not elapsed time.",
              "", "| Subset | Mean edge | Last 24 | Positive blocks | Work | Priority |",
              "|---|---:|---:|---:|---:|---:|"]
    priority = [max(0., means[m])/work[m] if m else 0. for m in MASKS]
    for m in sorted(MASKS, key=lambda m: (-priority[m], -means[m], m)):
        lines.append(f"| {subset_name(m)} | {means[m]:+.8f} | {test[m,-FOLDS:].mean():+.8f} | "
                     f"{int((test[m] > 1e-12).sum())}/{WINDOWS} | {work[m]:.1f} | {priority[m]:.3e} |")
    lines += ["", "Pair contrast averages the second difference over eight backgrounds, including weight dilution.",
              "Rescue requires both singles nonpositive and their pair positive. No significance or promotion claim.",
              "", "| Pair | Gain vs better single | Mean contrast | Rescue |", "|---|---:|---:|---|"]
    for pair, gain, contrast, rescue in pair_effects(means):
        lines.append(f"| {subset_name(pair)} | {gain:+.8f} | {contrast:+.8f} | {'yes' if rescue else 'no'} |")
    return "\n".join(lines)


def publish(root):
    out = root/"loto7_agent_output"
    path = out/rt.REPORT
    body = path.read_text(encoding="utf-8").split(HEADING,1)[0].rstrip()
    state, _ = rt.reload_checkpoint(out)
    x, source = rt.history(root)
    if (state["recent_candidate_memory"]["scope"] != rt.evaluation_scope(x,source["data_sha256"])
            or source["data_sha256"] != state["evaluation_data_sha256"]
            or source["recorded_rounds"] != state["recorded_rounds"]
            or f"**{state['generations_total']}**" not in body
            or source["data_sha256"] not in body):
        raise ValueError("report and history disagree")
    if not (source["independent_source_verified"] and state["independent_source_verified"]):
        section = HEADING+"\n\nHOLD: awaiting verified history."
    else:
        try:
            section = reliability(x,state["hall_of_fame"])
        except (ValueError, ArithmeticError, TypeError) as exc:
            section = HEADING+"\n\nHOLD: incomplete replay. No shortlist."
            print("::warning::Historical replay unavailable",type(exc).__name__)
        try:
            section += "\n\n" + subset_report(x)
        except (ValueError, ArithmeticError, TypeError) as exc:
            section += "\n\n### All 32 feature subsets\n\nHOLD: incomplete subset audit."
            print("::warning::Subset audit unavailable", type(exc).__name__)
    rt.atomic(path,body+"\n\n"+section+"\n")


if __name__ == "__main__":
    publish(Path.cwd())
