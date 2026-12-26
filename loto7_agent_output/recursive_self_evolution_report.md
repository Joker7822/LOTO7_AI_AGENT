# Recursive self-evolution (research-only)

- Total evolving program generations: **975530** (no global cap)
- Last-run mutation attempts: **13499**
- Historical assessment attempts: **9705**
- Exact duplicate skips: **3794** (known invalid: 0)
- Newly invalid assessments: **38**
- Mutation policy learned: **{'restart': 0.199, 'splice': 0.2, 'tune': 0.202, 'wrap': 0.2, 'crossover': 0.199}**
- Historical archive diversity: {'members': 10, 'pair_count': 45, 'effective_profiles': 5, 'feature_sets': 6, 'min_different_draws': 18, 'min_substitutions': 28}
- Historical selection fitness: **+0.01138124**
- Independent draw-source verified: **True**
- Draw history SHA256: e0bfa1d441d4cdb9b167469ace9688cdd5f93cce434af38e7abe2f704b84152a

**Research only.** It mutates executable mathematical expressions and mutation choices, not its Production privileges or safety evidence. No future lottery prediction improvement is proven.

## Historical walk-forward audit

Historical diagnostic only. No prospective evidence or promotion.
Scores are mean marginal log-score differences versus uniform. Higher is better.
Each search starts from uniform with 64 valid assessments per fold, including uniform.
The 24-round selection window precedes each 8-round test. No live archive seeds.

| Selection | Test | Evolution train | Evolution test | Random search test | Train minus test |
|---|---|---:|---:|---:|---:|
| 662-685 | 686-693 | +0.00085123 | -0.00121465 | -0.00084050 | +0.00206588 |
| 670-693 | 694-701 | +0.00212569 | +0.00043555 | +0.00050012 | +0.00169014 |
| 678-701 | 702-709 | +0.00122043 | -0.00252275 | -0.00728449 | +0.00374318 |

Mean test edge -0.00110062, random search -0.00254162, train minus test +0.00249973.
Beat both baselines in 0/3 folds. Method: HOLD.
Historical review shortlist (generation IDs): []
The archive screen reuses selected history. It is not validation of those formulas.
Require a positive worst 8-round block and a method beating both baselines on average and in 2/3 folds.
No feedback to evolution, budget, registered evidence or production.

| Archive generation | Worst 8-draw edge | Positive in all three blocks |
|---:|---:|---|
| 948754 | +0.00478464 | yes |
| 974402 | +0.00336750 | yes |
| 973629 | +0.00161903 | yes |
| 970388 | +0.00129652 | yes |
| 938557 | +0.00102235 | yes |
| 942078 | +0.00208935 | yes |
| 946933 | +0.00063062 | yes |
| 888080 | -0.00066114 | no |
| 951122 | -0.00051792 | no |
| 958385 | +0.00013041 | yes |

### Search reliability

12 seeds on the same 24 test draws. Seed 0 is the replay above.
96.14% median confidence intervals over search seeds conditional on fixed history.
No interval for future draws. Two marginal intervals, no joint coverage claim.

| Evolution minus | Lower | Median | Upper |
|---|---:|---:|---:|
| Uniform | -0.00269390 | -0.00038582 | +0.00032221 |
| Random search | -0.00158548 | +0.00146586 | +0.00222408 |

Both margins positive in 3/12 seeds.
Archive IDs positive after removing any one draw per block: [948754, 974402, 942078]
Review requires both positive lower bounds and deletion stability in addition to the original rules.

### Uniform synthetic histories

32 paired simulations. One final 8-draw test per history. Descriptive only.
Apparent gain means positive selection score and nonpositive test score.

| Valid assessments | Positive selection | Apparent gain | Mean selection | Mean test |
|---:|---:|---:|---:|---:|
| 16 | 32 | 12 | +0.00041651 | -0.00060007 |
| 64 | 32 | 18 | +0.00127769 | -0.00112305 |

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
| frequency80 | -0.00116351 | +0.00016158 | +0.00013888 | +0.00004369 | +0.00030218 | 12/36 | 1/1/1 | 80.0 | 2.020e-06 | POSITIVE_MEANS |
| recency | -0.00110488 | +0.00010295 | +0.00070148 | -0.00023895 | -0.00015369 | 12/36 | 1/4/2 | 160.0 | 6.434e-07 | MIXED |
| interval | -0.00122714 | +0.00022521 | +0.00022175 | +0.00021257 | +0.00024132 | 18/36 | 0/3/2 | 696.5 | 3.233e-07 | POSITIVE_MEANS |
| cooccurrence | -0.00073752 | -0.00026441 | -0.00125241 | -0.00002035 | +0.00047953 | 27/36 | 10/1/0 | 25770.5 | 0.000e+00 | MIXED |
| frequency20 | -0.00074833 | -0.00025360 | -0.00078002 | -0.00023032 | +0.00024954 | 26/36 | 5/5/1 | 20.0 | 0.000e+00 | MIXED |

### Frequency exclusion before selection

Same 12 seeds and three blocks. Each restricted search starts from uniform with 64 valid assessments.
Excluded inputs become uniform before duplicate detection and scoring. Feature calculation still runs.
Frozen masks the original winner only. Refit searches again. Higher scores favor the variant.
Gain = refit minus full. Wins count positive gains by block. Bounds cover the conditional median seed gain.
Exploratory reuse of known draws. No multiple comparison adjustment or automatic promotion.

| Excluded | Full | Frozen | Refit | Gain | Gain vs random search | Wins by block | 96.14% lower | Upper |
|---|---:|---:|---:|---:|---:|---|---:|---:|
| frequency20 | -0.00100193 | -0.00074833 | -0.00040578 | +0.00059615 | +0.00131945 | 6/5/5 | -0.00050519 | +0.00145087 |
| frequency80 | -0.00100193 | -0.00116351 | -0.00113346 | -0.00013152 | +0.00059178 | 5/3/2 | -0.00110836 | +0.00148019 |
| frequency20 + frequency80 | -0.00100193 | -0.00091398 | -0.00093625 | +0.00006568 | +0.00078898 | 5/5/5 | -0.00131477 | +0.00076838 |

### All 32 feature subsets

Fixed equal-weight averages of active signals. Empty = uniform. No evolution or fitting.
Forward selector requires three positive preceding 8-draw blocks, maximizing worst edge per work unit.
Fallback is uniform. Only prior scores determine each choice. Historical audit only.

| Test draws | All subsets | Test edge | Production no20 | Test edge |
|---|---|---:|---|---:|
| 614-621 | uniform | +0.00000000 | uniform | +0.00000000 |
| 622-629 | uniform | +0.00000000 | uniform | +0.00000000 |
| 630-637 | uniform | +0.00000000 | uniform | +0.00000000 |
| 638-645 | uniform | +0.00000000 | uniform | +0.00000000 |
| 646-653 | hot20 | -0.01043554 | decay | -0.00926902 |
| 654-661 | uniform | +0.00000000 | uniform | +0.00000000 |
| 662-669 | uniform | +0.00000000 | uniform | +0.00000000 |
| 670-677 | uniform | +0.00000000 | uniform | +0.00000000 |
| 678-685 | uniform | +0.00000000 | uniform | +0.00000000 |
| 686-693 | uniform | +0.00000000 | uniform | +0.00000000 |
| 694-701 | uniform | +0.00000000 | uniform | +0.00000000 |
| 702-709 | uniform | +0.00000000 | uniform | +0.00000000 |

Selector mean -0.00086963 versus uniform over 96 draws.
Production no20 replay mean -0.00077242 versus uniform.
Retrospective means by active family count, equally weighted across subsets.

| Families | Count | Mean edge |
|---:|---:|---:|
| 0 | 1 | +0.00000000 |
| 1 | 5 | -0.00337366 |
| 2 | 10 | -0.00218445 |
| 3 | 10 | -0.00175190 |
| 4 | 5 | -0.00152650 |
| 5 | 1 | -0.00138848 |

Priority = positive mean edge per estimated construction term, zero for nonpositive results.
This descriptive ranking does not feed the forward selector. Work is not elapsed time.

| Subset | Mean edge | Last 24 | Positive blocks | Work | Priority |
|---|---:|---:|---:|---:|---:|
| uniform | +0.00000000 | +0.00000000 | 0/12 | 0.0 | 0.000e+00 |
| decay+gap+pair | -0.00118659 | -0.00179999 | 3/12 | 25259.0 | 0.000e+00 |
| hot20+hot80+gap+pair | -0.00119329 | -0.00342738 | 4/12 | 25199.0 | 0.000e+00 |
| hot20+gap+pair | -0.00120298 | -0.00381917 | 4/12 | 25119.0 | 0.000e+00 |
| hot20+decay+gap+pair | -0.00128284 | -0.00374172 | 4/12 | 25279.0 | 0.000e+00 |
| decay+pair | -0.00129894 | -0.00282009 | 4/12 | 24598.5 | 0.000e+00 |
| hot80+gap+pair | -0.00131898 | -0.00156626 | 4/12 | 25179.0 | 0.000e+00 |
| hot20+hot80+decay+gap+pair | -0.00138848 | -0.00356127 | 4/12 | 25359.0 | 0.000e+00 |
| hot80+decay+gap+pair | -0.00142157 | -0.00209220 | 3/12 | 25339.0 | 0.000e+00 |
| gap+pair | -0.00146654 | -0.00142389 | 4/12 | 25099.0 | 0.000e+00 |
| hot20+hot80+pair | -0.00148852 | -0.00479183 | 5/12 | 24538.5 | 0.000e+00 |
| hot80+pair | -0.00159017 | -0.00256273 | 3/12 | 24518.5 | 0.000e+00 |
| hot20+decay+pair | -0.00164312 | -0.00522553 | 4/12 | 24618.5 | 0.000e+00 |
| hot20+hot80+decay+pair | -0.00169431 | -0.00466872 | 4/12 | 24698.5 | 0.000e+00 |
| decay+gap | -0.00170827 | -0.00204204 | 4/12 | 820.5 | 0.000e+00 |
| hot80+decay+pair | -0.00171341 | -0.00301650 | 3/12 | 24678.5 | 0.000e+00 |
| hot20+pair | -0.00172355 | -0.00601931 | 4/12 | 24458.5 | 0.000e+00 |
| hot20+hot80+gap | -0.00191030 | -0.00445213 | 4/12 | 760.5 | 0.000e+00 |
| hot80+gap | -0.00196103 | -0.00174534 | 3/12 | 740.5 | 0.000e+00 |
| gap | -0.00201162 | -0.00077201 | 3/12 | 660.5 | 0.000e+00 |
| hot20+hot80+decay+gap | -0.00204047 | -0.00443580 | 4/12 | 920.5 | 0.000e+00 |
| hot80+decay+gap | -0.00207499 | -0.00258359 | 3/12 | 900.5 | 0.000e+00 |
| hot20+decay+gap | -0.00207756 | -0.00489954 | 4/12 | 840.5 | 0.000e+00 |
| pair | -0.00213890 | -0.00319264 | 1/12 | 24438.5 | 0.000e+00 |
| hot20+gap | -0.00225567 | -0.00544988 | 4/12 | 680.5 | 0.000e+00 |
| decay | -0.00290089 | -0.00482917 | 3/12 | 160.0 | 0.000e+00 |
| hot20+hot80+decay | -0.00290255 | -0.00640623 | 4/12 | 260.0 | 0.000e+00 |
| hot20+hot80 | -0.00316189 | -0.00735997 | 4/12 | 100.0 | 0.000e+00 |
| hot80+decay | -0.00317237 | -0.00457626 | 2/12 | 240.0 | 0.000e+00 |
| hot20+decay | -0.00350604 | -0.00807179 | 4/12 | 180.0 | 0.000e+00 |
| hot80 | -0.00382369 | -0.00468466 | 1/12 | 80.0 | 0.000e+00 |
| hot20 | -0.00599319 | -0.01244226 | 4/12 | 20.0 | 0.000e+00 |

Pair contrast averages the second difference over eight backgrounds, including weight dilution.
Rescue requires both singles nonpositive and their pair positive. No significance or promotion claim.

| Pair | Gain vs better single | Mean contrast | Rescue |
|---|---:|---:|---|
| hot20+hot80 | +0.00066180 | +0.00103370 | no |
| hot20+decay | -0.00060515 | +0.00044501 | no |
| hot20+gap | -0.00024405 | +0.00065910 | no |
| hot20+pair | +0.00041535 | +0.00083910 | no |
| hot80+decay | -0.00027148 | -0.00014356 | no |
| hot80+gap | +0.00005059 | +0.00002815 | no |
| hot80+pair | +0.00054873 | +0.00009110 | no |
| decay+gap | +0.00030335 | -0.00011858 | no |
| decay+pair | +0.00083996 | -0.00003007 | no |
| gap+pair | +0.00054508 | -0.00082388 | no |
