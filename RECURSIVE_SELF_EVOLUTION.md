# Recursive code and meta-evolution researcher

**Research-only.** This agent adds a second evolving layer to the original
\`open_ended_evolution_agent.py\`. It evolves the *mathematical source expression*
of the model **and also the policy choosing its own mutation operators**.

## What self-evolves

1. Source formulas change structurally. Generated Python source contains a working
   \`predict_inclusion_probability(prior_history)\` and an updated versioned expression.
   Candidate expression ASTs may use arithmetic, finite constants, historical features,
   and pure transformations \`tanh\`, \`abs\`, \`sqrt\`, and \`log1p\`.
2. Its mutation policy adapts automatically: restart, AST feature splice,
   numerical parameter tuning, wrapping/complexifying code, and structural crossover.
   The trials and successes of each operation update its future selection probability.
   Each move keeps a nonzero probability, preventing total exploratory stagnation.
3. It performs strictly chronological prior-only diagnostics across 24 older
   outcome rounds. Fitness includes temporal block instability and small code
   complexity penalties, **not** true external holdout claims.
4. Cumulative generations and trials have no predefined global ceiling. Each
   25-second GitHub Actions slice resumes the hash-chained checkpoint, preserving
   learned mutation policy and diversity archive. Seeds depend on the CSV SHA
   and absolute generation, so identical work split across jobs is reproducible.
5. A draw-history update triggers re-evaluation against the new history and
   resets incompatible mutation-policy performance counters rather than
   comparing fitness values from different evaluation datasets.
6. Its access is limited to four new \`recursive_self_evolution_*\` report artifacts.
   Existing Champion, result sources, Future-OOS, published tickets, and algorithm
   registrations are not overwritten.

## Running

\`\`\`shell
python recursive_self_evolution_runtime.py --steps 15
python recursive_self_evolution_runtime.py --seconds 25
python -m pytest -q tests/test_recursive_self_evolution_agent.py
\`\`\`

The scheduled GitHub workflow is \`.github/workflows/recursive_self_evolution.yml\`.
Each execution is a time-slice, not a global research stop condition. The
checkpoint includes a SHA-256 hash chain but **is not cryptographically signed**
against an attacker able to rewrite the entire Git history.

## What "no restrictions" does and does not mean

There is no global count limit on new generations, repeated historical
experiments, the cumulative number of evolved mathematical expressions,
or mutation-policy updates. However:

- No finite computer or GitHub Actions account offers literally infinite memory,
  compute, storage, network, runtime, or money. GitHub scheduling is best-effort.
- Generated expressions can be executed only within the deliberately constrained
  mathematical AST and bounded *per-candidate* complexity. The agent cannot run
  arbitrary shell scripts, install packages, fetch arbitrary URLs, change
  governance code, or self-assign writing authority.
- A historical increase in mean log score does not establish improved lottery
  forecasting or future winning probability. Intensive repeated selection can
  **overfit the same historical draws**. Any future prediction improvement must
  be independently preregistered and evaluated on draws not yet observed.

Thus this implements an ongoing **recursive algorithmic self-evolution loop**,
not a general-purpose, unlimited, unconstrained artificial intelligence.

## Registered dependency isolation (2026-12-16 JST)

`recursive_self_evolution_agent.py` is retained byte-for-byte at the preregistered v3 scientific version. Live recursive research runs `recursive_self_evolution_runtime.py`, retaining the wide-integer feature calculation and duplicate-candidate memory. The next normal research checkpoint generates code importing the live runtime. Historical registered evidence is not rewritten. A changed evaluator identity invalidates the recent-candidate cache, not the historical journal.

## Validation priority (2026-12-19 JST)

For a verified same-history v4 plateau below the trial cap, the scheduler checks the partial 64-world calibration state and the latest recursive journal snapshot. While these agree, result-completion events defer optional recursive optimization. Scheduled starts are eligible at JST hours divisible by three, or six when the best historical candidate predates the entire last batch. This uses the actual start hour, so delayed schedules can miss a slot.

The Actions summary reports up to three generations for historical review only. Neither interim prospective scores nor the calibration p-value control allocation. Manual runs, code changes and new histories retain their existing checks. The independent v4 validation, publication, prospective scoring and model permissions remain unchanged. Inconsistent metadata falls back to full validation.

## Historical selection diversity (2026-12-19 JST)

Each formula is scored on the same 24 chronological prefixes. Record seven-bit sets (seven selected positions in a 37-bit mask) using stable ranking. Keep the best historical fitness first and scan lower-ranked candidates in descending fitness, breaking ties by earlier generation. Each new archive member must differ from **every** retained member on at least 12 draws, with at least 24 total number substitutions across those draws. These are exploratory design choices. They do not estimate winning probability. Leave unfilled slots empty. Prefer different input feature sets for recombination when possible. Different feature names alone do not prove independent strategies.

On evaluator or input changes, replay stored formulas before applying the filter. Old journal records remain immutable. Exact expression deduplication is independent of this historical output filter. The production model, prospective evaluation and trial limits are unchanged.

## Feature sensitivity (2026-12-20 JST)

For a candidate eligible by score and seven-number separation, replace each referenced input family with the uniform vector and recompute the top seven on the same 24 prefixes. Group hot20 with cold20, ignore constants and test hot80, decay, gap and pair separately. A family belongs to a candidate's profile if at least six sets change. An undefined calculation gives no credit for that family. Store the counts in the journal snapshot and prefer peers with a different profile. At most two members of one profile can occupy the ten archive slots. The original fitness ranking determines which survive.

These exploratory thresholds address concentration. They do not demonstrate causal independence or predictive improvement. Perturbation adds computation within the existing time slice. Evaluation counts still measure proposed formula assessments, excluding the extra feature perturbations.

## Batched historical evaluation (2026-12-20 JST)

The 24 prior-only rows share a compiled, validated expression. Each row retains its own normalized odds and independent 58-step calibration interval. Stable ordering, clipping, rejection rules, fitness and the diversity thresholds remain unchanged. The one-draw function is the regression reference. Tests compare probability arrays and fixed-generation snapshots against row-wise evaluation.

Cache limits are 256 validated programs and 1,024 immutable mask pairs. Neutralized feature views are created within a single cycle. Historical evaluations and their outcomes do not enter either process-wide cache. A fixed time slice may now explore more generations, so compare deterministic results at equal generation counts. An evaluator change starts a new cache scope.

## Walk-forward diagnostic (2026-12-20 JST)

After the 25-second search, the same workflow runs a separate historical check in memory. In each of three consecutive eight-draw test blocks, both searches start from uniform, using the preceding 24 outcomes for selection and earlier data for the features. The seed is derived solely from the training prefix. Earlier test results can enter later training windows. Each method receives 64 valid assessments including uniform within 256 attempts. Time and invalid proposal counts may differ. A failed selection or undefined validation score leaves no shortlist.

The selected formula stays fixed for each block. Its inputs advance one draw at a time. Compare mean per-number marginal log score against uniform and random formula search. Require positive margins over both on average and in at least two blocks. The archive screen separately requires positive historical edge in all three eight-draw slices. Both conditions are exploratory filters. Only the study report changes. No result controls selection, promotion or registered ledgers.

This is a small-budget method replay on already known results. It cannot establish statistical significance, measure the entire adaptive search's false discovery rate, or certify any current candidate. Future evidence still needs a separate prospective protocol.

## Conditional reliability audit (2026-12-20)

The existing report repeats the three-fold replay for trials 0 through 11. Trial 0 retains the original search stream. Each other trial derives a new stream from the prefix seed and trial index. For each trial, average the three test edges and compare with zero and with the paired random search. Only 24 distinct test draws are involved. Assuming independent pseudorandom trials, the third and tenth order statistics bound each conditional median with coverage at least 1 - 2(1 + 12 + 66)/4096, approximately 96.14%. This measures search variation for fixed historical data. It gives no prospective coverage or correction for repeated reporting.

Both lower bounds must exceed zero. In addition to the existing screen, each archived formula must retain positive total edge in each block after removing its strongest draw from the score. Features remain fixed. Only the review list is filtered. No live candidate is removed.

A separate control generates 32 uniform histories of matching length with RNG seed 20261220. Each draw samples seven distinct numbers from 37. On each history, repeat the same cold-start evolutionary search at 16 and 64 valid assessments using an identical prefix, then score its last eight draws. Count positive selection scores that fail to remain positive on test. These descriptive counts do not estimate a p-value for the live adaptive process. Replay adds computation after the live optimization window.

## Feature group audit (2026-12-20)

Reuse the 12 by 3 historical evolution winners. Freeze each expression and replace one input family with ones on the same eight test draws. The 20-draw frequency pair is removed together. Subtract the neutralized score from the full score. This measures dependence of fixed formulas, not retraining without an input. Interactions prevent adding these effects. All 36 comparisons reuse just 24 draws.

RETEST and CHECK_REMOVAL require all three block averages to agree in sign and at least seven of twelve seeds in each block to agree. Consistent averages alone receive POSITIVE_MEANS or NEGATIVE_MEANS. Effects within 1e-12 are zero. No formula, budget or production decision changes.

For exploratory ordering only, prioritize RETEST, then sort by positive mean contribution divided by estimated work, breaking ties by family name. Work counts dominant historical terms per number for feature construction. The two rolling means use 20 and 80 terms, exponential decay uses up to 160, interval scans the prefix and the full pair matrix uses 37 times the prefix length. Average over the 24 prefixes. Shared validation, normalization, caching and hardware are excluded. This approximation does not measure runtime savings.

## Frequency exclusions before selection (2026-12-20)

Repeat the paired historical evolution searches without 20-draw frequency (both hot and cold), without 80-draw frequency, and without either. Replace excluded input tokens with uniform before identity checks and assessment, including proposals from mutation and crossover. Shared historical arrays are still built. No runtime saving is assumed. Only bounded cold historical replays accept this option.

Each of 108 additional searches uses 64 valid assessments and the matching prefix and seed. Report the original, frozen-mask and fresh-search test scores against uniform, plus paired gains over full evolution and original random search. Wins exceed 1e-12. The order-statistic interval applies to the median paired gain over seeds for the fixed history. The exclusions were chosen after seeing the same data. These are exploratory comparisons with no prospective or family-wise inference. An incomplete comparison is marked HOLD separately. Results cannot change the archive, review gate, production, or registered evidence.

## Subset audit and operator release (2026-12-20)

All 32 subsets use equal averages of the active normalized hot20, hot80, decay, gap and pair inputs. Uniform is the empty set. The retrospective table reports 12 consecutive 8-draw blocks with a separate last-24 summary. The 10 pair diagnostics compare each pair with its better single and average the second difference over eight backgrounds. Dilution of the other weights contributes to this contrast. No multiple-testing or statistical significance claim follows.

For every test block use only the preceding three 8-draw scores. Require all three above 1e-12 and maximize the minimum divided by the estimated work at selection. Ties prefer the lower mask. Fall back to uniform if none qualify. Full and no20 policies are replayed independently. A historical ranking cannot update the production selector.

For new Production issues from 709, explicit operator adoption switches number ranking to subset32-no20-v1. Compute all masks from canonical history but exclude the 16 using hot20 from ranking selection. Never read the research report or execute evolved expressions. Resolve ties by ascending SHA-256 of version|target|number. Keep the existing approved Champion file check, source and time gates, ROI cooccurrence v4 layout and five disjoint tickets. The registered Champion remains unchanged. The new ranking model ID includes the mask, and the publisher recomputes it independently before the unchanged ledger append. Frozen targets always take precedence. No purchase automation or evidence of a future advantage. This release supersedes earlier descriptions of Champion ranking for new 709+ targets.

## Unawarded first-prize handling for new subset issues (2026-12-21)

For a new 709+ issue, check the five initial rank groups against the same
104 past draws used by the cash model. If a full group matches a past first
prize with both winner count and prize explicitly marked 該当なし, use the
existing target-specific uniform tie order once. Never invent a cash value.
The uniform order may change the two excluded numbers. A blocked uniform
layout, malformed prize data or a further failure stops publication.
Normal selection and the existing v2/v3/v4 layout remain unchanged.

The publisher records the initial selection, triggering draw and ticket slot in
`production_subset32.payout_retry`, and identifies the effective model with
`-m00-retry-mNN`. It recomputes the choice from the canonical history before
the existing layout and ledger checks. The time window, two-source checks,
frozen predictions, registered R25 dependencies and Champion are unchanged.

Run `python -m research.subset32_draw_replay --out-dir research_output/subset32`
from the repository with a new output directory. It checks the source snapshot,
selects on every prior prefix from draw 125 onward and compares four arms.
The original selector skips unavailable layouts. The protected arm applies
the above rule. The uniform_v4 control removes the ranking signal and the
same35 control splits the protected labels by the deterministic tie order.
Reports include grade counts, exclusions and paired results across all draws
and the trailing 26, 52 and 104 draws. Held rows have no score. Only matched
draws enter paired comparisons. Historical results cannot authorize promotion.

## Fixed pair substitution for new 709+ issues (2026-12-21)

An explicit operator decision adds `pair-ridge-fixed-v1` after the verified
subset32 and v4 steps. Fit a six-feature, expanding ridge predictor over all
666 pairs, with total weight one per draw and penalty 10. Start learning at
draw 105. For each target, use only the 26/52/104-draw avoidance counts,
104-draw joint hits, total capped gaps and 26-draw bonus frequency derived
from earlier draws. Keep all common labels in the same final v4 tickets.
The weekly publication state records both the exclusions and the exchanges.

Run `python -m research.exclusion_pair_replay --out-dir research_output/pairs
--check-replay research_output/subset32/draws.csv` after the subset32 replay.
The adopted arm is ridge/fixed. The ridge/v4 refit is a diagnostic only.
No research outputs are loaded by the weekly publisher. Frozen tickets,
the registered Champion and research protocols are unchanged.

## Bonus-aware substitution for new 709+ issues (2026-12-24)

The operator selected `pair-ridge-bonus-v2` for the final substitution.
The training label is the exact conditional probability of any prize under
uniform allocation of the retained main and bonus numbers to the five tickets.
Only completed prior draws enter a forecast. The v1 fixed layout and unswapped
v4 tickets remain controls. Run `python -m research.bonus_pair_replay` for the
historical comparison and `python bonus_pair_comparison.py` for the separate
prospective comparison of draws 709–734. No future advantage has been shown.
See [the production policy](PRODUCTION_DISJOINT35_POLICY.md) for the ledger,
schedule, and monitoring rules.
