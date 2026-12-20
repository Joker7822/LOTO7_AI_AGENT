# Recursive self-evolution (research-only)

- Total evolving program generations: **703037** (no global cap)
- Last-run mutation attempts: **6152**
- Historical assessment attempts: **4572**
- Exact duplicate skips: **1580** (known invalid: 0)
- Newly invalid assessments: **17**
- Mutation policy learned: **{'restart': 0.198, 'splice': 0.198, 'tune': 0.208, 'wrap': 0.198, 'crossover': 0.198}**
- Historical archive diversity: {'members': 10, 'pair_count': 45, 'effective_profiles': 6, 'feature_sets': 8, 'min_different_draws': 18, 'min_substitutions': 24}
- Historical selection fitness: **+0.01160563**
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
| 703000 | +0.00153870 | yes |
| 702870 | +0.00418709 | yes |
| 702869 | +0.00308030 | yes |
| 702598 | +0.00211497 | yes |
| 694552 | +0.00263553 | yes |
| 697426 | +0.00119838 | yes |
| 700049 | +0.00429269 | yes |
| 701779 | +0.00385274 | yes |
| 690642 | +0.00349976 | yes |
| 702740 | +0.00016146 | yes |

### Search reliability

12 seeds on the same 24 test draws. Seed 0 is the replay above.
96.14% median confidence intervals over search seeds conditional on fixed history.
No interval for future draws. Two marginal intervals, no joint coverage claim.

| Evolution minus | Lower | Median | Upper |
|---|---:|---:|---:|
| Uniform | -0.00210601 | -0.00167819 | -0.00120830 |
| Random search | -0.00116464 | -0.00022996 | +0.00045116 |

Both margins positive in 0/12 seeds.
Archive IDs positive after removing any one draw per block: [702870, 702869, 700049, 701779, 690642]
Review requires both positive lower bounds and deletion stability in addition to the original rules.

### Uniform synthetic histories

32 paired simulations. One final 8-draw test per history. Descriptive only.
Apparent gain means positive selection score and nonpositive test score.

| Valid assessments | Positive selection | Apparent gain | Mean selection | Mean test |
|---:|---:|---:|---:|---:|
| 16 | 32 | 15 | +0.00050252 | -0.00044038 |
| 64 | 32 | 20 | +0.00143786 | -0.00092595 |
