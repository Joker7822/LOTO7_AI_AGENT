# Recursive self-evolution (research-only)

- Total evolving program generations: **721715** (no global cap)
- Last-run mutation attempts: **9591**
- Historical assessment attempts: **6911**
- Exact duplicate skips: **2680** (known invalid: 0)
- Newly invalid assessments: **23**
- Mutation policy learned: **{'restart': 0.198, 'splice': 0.198, 'tune': 0.209, 'wrap': 0.198, 'crossover': 0.198}**
- Historical archive diversity: {'members': 10, 'pair_count': 45, 'effective_profiles': 5, 'feature_sets': 6, 'min_different_draws': 18, 'min_substitutions': 24}
- Historical selection fitness: **+0.01203316**
- Independent draw-source verified: **True**
- Draw history SHA256: 32f6e1595f52a5abc316631f82262cb44b9aaf52c022e71bf708de3f78fe6576

**Research only.** It mutates executable mathematical expressions and mutation choices, not its Production privileges or safety evidence. No future lottery prediction improvement is proven.

## Historical walk-forward audit

Historical diagnostic only. No prospective evidence or promotion.
Scores are mean marginal log-score differences versus uniform. Higher is better.
Each search starts from uniform with 64 valid assessments per fold, including uniform.
The 24-round selection window precedes each 8-round test. No live archive seeds.

| Selection | Test | Evolution train | Evolution test | Random search test | Train minus test |
|---|---|---:|---:|---:|---:|
| 661-684 | 685-692 | +0.00086344 | -0.00351447 | +0.00053644 | +0.00437791 |
| 669-692 | 693-700 | +0.00165190 | -0.00287067 | -0.00049533 | +0.00452258 |
| 677-700 | 701-708 | +0.00008504 | +0.00043667 | -0.00304650 | -0.00035163 |

Mean test edge -0.00198282, random search -0.00100180, train minus test +0.00284962.
Beat both baselines in 1/3 folds. Method: HOLD.
Historical review shortlist (generation IDs): []
The archive screen reuses selected history. It is not validation of those formulas.
Require a positive worst 8-round block and a method beating both baselines on average and in 2/3 folds.
No feedback to evolution, budget, registered evidence or production.

| Archive generation | Worst 8-draw edge | Positive in all three blocks |
|---:|---:|---|
| 719768 | +0.00230336 | yes |
| 720403 | +0.00559381 | yes |
| 721543 | +0.00327122 | yes |
| 721527 | +0.00245164 | yes |
| 719751 | +0.00458289 | yes |
| 706387 | +0.00200868 | yes |
| 716713 | +0.00120274 | yes |
| 718220 | +0.00405373 | yes |
| 718783 | +0.00013917 | yes |
| 720552 | +0.00403509 | yes |

### Search reliability

12 seeds on the same 24 test draws. Seed 0 is the replay above.
96.14% median confidence intervals over search seeds conditional on fixed history.
No interval for future draws. Two marginal intervals, no joint coverage claim.

| Evolution minus | Lower | Median | Upper |
|---|---:|---:|---:|
| Uniform | -0.00210601 | -0.00167819 | -0.00120830 |
| Random search | -0.00116464 | -0.00022996 | +0.00045116 |

Both margins positive in 0/12 seeds.
Archive IDs positive after removing any one draw per block: [720403, 721543, 719751, 718220, 720552]
Review requires both positive lower bounds and deletion stability in addition to the original rules.

### Uniform synthetic histories

32 paired simulations. One final 8-draw test per history. Descriptive only.
Apparent gain means positive selection score and nonpositive test score.

| Valid assessments | Positive selection | Apparent gain | Mean selection | Mean test |
|---:|---:|---:|---:|---:|
| 16 | 32 | 15 | +0.00050252 | -0.00044038 |
| 64 | 32 | 20 | +0.00143786 | -0.00092595 |

### Feature group audit

Fixed evolution formulas, one family replaced with uniform inputs at a time.
Delta = full minus neutralized log score. Positive favors keeping the family.
Block deltas follow the three test periods above, averaged over 12 seeds.
Changed counts score differences above 1e-12 among 36 paired evaluations.
RETEST / CHECK_REMOVAL require consistent block means and a strict seed majority in every block.
Losses counts negative deltas per block out of 12. MEANS labels lack majority support in at least one block.
Order favors RETEST then positive mean delta per estimated input term per number.
Work is a feature construction proxy, not elapsed time. Exploratory only. No automatic changes.

| Family | Without | Delta | Block 1 | Block 2 | Block 3 | Changed | Losses | Work | Priority | Status |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| recency | -0.00215450 | +0.00035985 | +0.00137715 | -0.00008683 | -0.00021077 | 17/36 | 1/4/2 | 160.0 | 2.249e-06 | MIXED |
| interval | -0.00186688 | +0.00007222 | -0.00027251 | +0.00018482 | +0.00030436 | 15/36 | 4/3/1 | 695.5 | 1.038e-07 | MIXED |
| cooccurrence | -0.00132700 | -0.00046765 | -0.00177031 | -0.00011754 | +0.00048489 | 24/36 | 9/4/1 | 25733.5 | 0.000e+00 | MIXED |
| frequency20 | -0.00099252 | -0.00080214 | -0.00215510 | -0.00014224 | -0.00010907 | 27/36 | 10/5/4 | 20.0 | 0.000e+00 | NEGATIVE_MEANS |
| frequency80 | -0.00166992 | -0.00012474 | -0.00028042 | -0.00004677 | -0.00004702 | 9/36 | 3/3/1 | 80.0 | 0.000e+00 | NEGATIVE_MEANS |

### Frequency exclusion before selection

Same 12 seeds and three blocks. Each restricted search starts from uniform with 64 valid assessments.
Excluded inputs become uniform before duplicate detection and scoring. Feature calculation still runs.
Frozen masks the original winner only. Refit searches again. Higher scores favor the variant.
Gain = refit minus full. Wins count positive gains by block. Bounds cover the conditional median seed gain.
Exploratory reuse of known draws. No multiple comparison adjustment or automatic promotion.

| Excluded | Full | Frozen | Refit | Gain | Gain vs random search | Wins by block | 96.14% lower | Upper |
|---|---:|---:|---:|---:|---:|---|---:|---:|
| frequency20 | -0.00179465 | -0.00099252 | -0.00059745 | +0.00119720 | +0.00105887 | 10/6/6 | +0.00030962 | +0.00192747 |
| frequency80 | -0.00179465 | -0.00166992 | -0.00159335 | +0.00020131 | +0.00006298 | 7/5/2 | -0.00138773 | +0.00118102 |
| frequency20 + frequency80 | -0.00179465 | -0.00087470 | -0.00093337 | +0.00086129 | +0.00072296 | 9/6/7 | +0.00039724 | +0.00179824 |
