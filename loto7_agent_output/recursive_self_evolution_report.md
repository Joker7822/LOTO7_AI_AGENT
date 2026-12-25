# Recursive self-evolution (research-only)

- Total evolving program generations: **797455** (no global cap)
- Last-run mutation attempts: **12164**
- Historical assessment attempts: **8735**
- Exact duplicate skips: **3429** (known invalid: 0)
- Newly invalid assessments: **33**
- Mutation policy learned: **{'restart': 0.198, 'splice': 0.198, 'tune': 0.207, 'wrap': 0.198, 'crossover': 0.198}**
- Historical archive diversity: {'members': 10, 'pair_count': 45, 'effective_profiles': 5, 'feature_sets': 5, 'min_different_draws': 18, 'min_substitutions': 24}
- Historical selection fitness: **+0.01226310**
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
| 777231 | +0.00568584 | yes |
| 771981 | +0.00559352 | yes |
| 794860 | +0.00479582 | yes |
| 785550 | +0.00519157 | yes |
| 795507 | +0.00474015 | yes |
| 792020 | +0.00359304 | yes |
| 754238 | +0.00119424 | yes |
| 792307 | +0.00416119 | yes |
| 783714 | +0.00534051 | yes |
| 795211 | +0.00501177 | yes |

### Search reliability

12 seeds on the same 24 test draws. Seed 0 is the replay above.
96.14% median confidence intervals over search seeds conditional on fixed history.
No interval for future draws. Two marginal intervals, no joint coverage claim.

| Evolution minus | Lower | Median | Upper |
|---|---:|---:|---:|
| Uniform | -0.00210601 | -0.00167819 | -0.00120830 |
| Random search | -0.00116464 | -0.00022996 | +0.00045116 |

Both margins positive in 0/12 seeds.
Archive IDs positive after removing any one draw per block: [777231, 771981, 794860, 785550, 795507, 792020, 792307, 783714, 795211]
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

### All 32 feature subsets

Fixed equal-weight averages of active signals. Empty = uniform. No evolution or fitting.
Forward selector requires three positive preceding 8-draw blocks, maximizing worst edge per work unit.
Fallback is uniform. Only prior scores determine each choice. Historical audit only.

| Test draws | All subsets | Test edge | Production no20 | Test edge |
|---|---|---:|---|---:|
| 613-620 | uniform | +0.00000000 | uniform | +0.00000000 |
| 621-628 | uniform | +0.00000000 | uniform | +0.00000000 |
| 629-636 | uniform | +0.00000000 | uniform | +0.00000000 |
| 637-644 | uniform | +0.00000000 | uniform | +0.00000000 |
| 645-652 | decay | -0.00982721 | decay | -0.00982721 |
| 653-660 | uniform | +0.00000000 | uniform | +0.00000000 |
| 661-668 | uniform | +0.00000000 | uniform | +0.00000000 |
| 669-676 | uniform | +0.00000000 | uniform | +0.00000000 |
| 677-684 | uniform | +0.00000000 | uniform | +0.00000000 |
| 685-692 | uniform | +0.00000000 | uniform | +0.00000000 |
| 693-700 | uniform | +0.00000000 | uniform | +0.00000000 |
| 701-708 | uniform | +0.00000000 | uniform | +0.00000000 |

Selector mean -0.00081893 versus uniform over 96 draws.
Production no20 replay mean -0.00081893 versus uniform.
Retrospective means by active family count, equally weighted across subsets.

| Families | Count | Mean edge |
|---:|---:|---:|
| 0 | 1 | +0.00000000 |
| 1 | 5 | -0.00381390 |
| 2 | 10 | -0.00263994 |
| 3 | 10 | -0.00221334 |
| 4 | 5 | -0.00199116 |
| 5 | 1 | -0.00185515 |

Priority = positive mean edge per estimated construction term, zero for nonpositive results.
This descriptive ranking does not feed the forward selector. Work is not elapsed time.

| Subset | Mean edge | Last 24 | Positive blocks | Work | Priority |
|---|---:|---:|---:|---:|---:|
| uniform | +0.00000000 | +0.00000000 | 0/12 | 0.0 | 0.000e+00 |
| decay+gap+pair | -0.00158377 | -0.00233624 | 5/12 | 25221.0 | 0.000e+00 |
| decay+pair | -0.00166414 | -0.00356752 | 4/12 | 24561.5 | 0.000e+00 |
| hot20+hot80+gap+pair | -0.00166995 | -0.00368977 | 5/12 | 25161.0 | 0.000e+00 |
| hot20+gap+pair | -0.00168864 | -0.00396505 | 5/12 | 25081.0 | 0.000e+00 |
| hot80+gap+pair | -0.00171850 | -0.00225633 | 5/12 | 25141.0 | 0.000e+00 |
| hot20+decay+gap+pair | -0.00175551 | -0.00389191 | 4/12 | 25241.0 | 0.000e+00 |
| hot80+decay+gap+pair | -0.00182962 | -0.00265477 | 4/12 | 25301.0 | 0.000e+00 |
| gap+pair | -0.00184089 | -0.00213972 | 4/12 | 25061.0 | 0.000e+00 |
| hot20+hot80+decay+gap+pair | -0.00185515 | -0.00380652 | 4/12 | 25321.0 | 0.000e+00 |
| hot80+pair | -0.00195676 | -0.00353846 | 3/12 | 24481.5 | 0.000e+00 |
| hot20+hot80+pair | -0.00196924 | -0.00511099 | 4/12 | 24501.5 | 0.000e+00 |
| hot80+decay+pair | -0.00210130 | -0.00372973 | 3/12 | 24641.5 | 0.000e+00 |
| hot20+decay+pair | -0.00211873 | -0.00539626 | 4/12 | 24581.5 | 0.000e+00 |
| decay+gap | -0.00214980 | -0.00217493 | 3/12 | 819.5 | 0.000e+00 |
| hot20+hot80+decay+pair | -0.00216062 | -0.00495242 | 3/12 | 24661.5 | 0.000e+00 |
| hot20+pair | -0.00222206 | -0.00619374 | 4/12 | 24421.5 | 0.000e+00 |
| hot80+gap | -0.00240677 | -0.00211368 | 4/12 | 739.5 | 0.000e+00 |
| pair | -0.00243236 | -0.00447620 | 3/12 | 24401.5 | 0.000e+00 |
| hot20+hot80+gap | -0.00243445 | -0.00436786 | 3/12 | 759.5 | 0.000e+00 |
| gap | -0.00245409 | -0.00086702 | 4/12 | 659.5 | 0.000e+00 |
| hot80+decay+gap | -0.00251415 | -0.00289064 | 3/12 | 899.5 | 0.000e+00 |
| hot20+hot80+decay+gap | -0.00254011 | -0.00441723 | 3/12 | 919.5 | 0.000e+00 |
| hot20+decay+gap | -0.00259547 | -0.00466922 | 2/12 | 839.5 | 0.000e+00 |
| hot20+gap | -0.00281380 | -0.00502910 | 1/12 | 679.5 | 0.000e+00 |
| decay | -0.00331904 | -0.00501124 | 3/12 | 160.0 | 0.000e+00 |
| hot20+hot80+decay | -0.00340917 | -0.00636257 | 3/12 | 260.0 | 0.000e+00 |
| hot80+decay | -0.00359281 | -0.00499269 | 2/12 | 240.0 | 0.000e+00 |
| hot20+hot80 | -0.00370865 | -0.00721153 | 2/12 | 100.0 | 0.000e+00 |
| hot20+decay | -0.00404372 | -0.00771065 | 2/12 | 180.0 | 0.000e+00 |
| hot80 | -0.00424289 | -0.00533318 | 2/12 | 80.0 | 0.000e+00 |
| hot20 | -0.00662112 | -0.01161978 | 2/12 | 20.0 | 0.000e+00 |

Pair contrast averages the second difference over eight backgrounds, including weight dilution.
Rescue requires both singles nonpositive and their pair positive. No significance or promotion claim.

| Pair | Gain vs better single | Mean contrast | Rescue |
|---|---:|---:|---|
| hot20+hot80 | +0.00053424 | +0.00112880 | no |
| hot20+decay | -0.00072468 | +0.00054398 | no |
| hot20+gap | -0.00035971 | +0.00076106 | no |
| hot20+pair | +0.00021029 | +0.00089680 | no |
| hot80+decay | -0.00027377 | -0.00009232 | no |
| hot80+gap | +0.00004732 | +0.00007919 | no |
| hot80+pair | +0.00047559 | +0.00011211 | no |
| decay+gap | +0.00030429 | -0.00006750 | no |
| decay+pair | +0.00076822 | -0.00001099 | no |
| gap+pair | +0.00059147 | -0.00079320 | no |
