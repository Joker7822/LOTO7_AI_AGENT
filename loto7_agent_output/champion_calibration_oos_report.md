# Champion Calibration Future-OOS Shadow

- protocol: **champion-calibration-oos-v1**
- role: **Research diagnostic only; no Production authority**
- locked base model: **baseline-5fdb8dc2ad**
- fixed prospective horizon: **15/26 trusted draws**
- status: **active**
- current target: **round 708**
- pre-frozen: **YES**
- current calibration: **shrink-0p93-1209c16b93** (T=1.00, uniform_mix=0.93)
- frozen at JST: **2026-12-12T00:39:33+09:00**
- base q SHA-256: `7291b24dbfd99d663ec391866cbf356149f155292de1ba680e2a8b3e518e6116`
- calibrated q SHA-256: `cae679b1aee62eac91a9bbb0d157f00bba9506c4607d4fedd1609e4faad82aa3`
- rank preserved: **true**

## Trusted cumulative diagnostics

- mean log delta vs locked base: **+0.15942650**
- mean Brier improvement vs locked base: **+0.01638010**
- mean log delta vs Uniform: **-0.00127161**
- mean Brier improvement vs Uniform: **-0.00007204**
- mean actual-mass delta vs Uniform: **+0.00003227**
- mean Top-7 delta vs locked base: **+0.00000000**
- rank preserved trusted draws: **15/15**

## Claim policy

- **no_uniform_edge_claim_before_fixed_26_trusted_draw_horizon_complete**
- current claim status: **not_evaluated_until_horizon_complete**
- Interim means are descriptive only; no robust Uniform-edge claim is made before 26 trusted draws.
- Missing, tampered, or post-result references are never reconstructed; affected draws fail closed.
