# Recursive self-evolution (research-only)

- Total evolving program generations: **696885** (no global cap)
- Last-run mutation attempts: **9918**
- Historical assessment attempts: **7146**
- Exact duplicate skips: **2772** (known invalid: 0)
- Newly invalid assessments: **34**
- Mutation policy learned: **{'restart': 0.198, 'splice': 0.199, 'tune': 0.206, 'wrap': 0.198, 'crossover': 0.198}**
- Historical archive diversity: {'members': 10, 'pair_count': 45, 'effective_profiles': 5, 'feature_sets': 6, 'min_different_draws': 17, 'min_substitutions': 24}
- Historical selection fitness: **+0.00997260**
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
| 694552 | +0.00263553 | yes |
| 696322 | -0.00139933 | no |
| 696009 | +0.00083079 | yes |
| 692095 | +0.00121651 | yes |
| 693523 | +0.00419240 | yes |
| 694108 | +0.00369516 | yes |
| 696665 | -0.00228731 | no |
| 696133 | -0.00226606 | no |
| 690642 | +0.00349976 | yes |
| 695235 | +0.00210376 | yes |
