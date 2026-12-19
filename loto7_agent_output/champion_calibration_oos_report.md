# Champion Calibration Future-OOS Shadow

- protocol: **champion-calibration-oos-v1**
- role: **Research diagnostic only; no Production authority**
- locked base model: **baseline-5fdb8dc2ad**
- fixed prospective horizon: **16/26 trusted draws**
- status: **active**
- current target: **round 709**
- pre-frozen: **YES**
- current calibration: **shrink-0p93-1209c16b93** (T=1.00, uniform_mix=0.93)
- frozen at JST: **2026-12-19T14:40:04+09:00**
- base q SHA-256: `006c3e6ba8c6475b61f490f306a8cb5b681853e2dc8e6313d237f0bbbbd5acff`
- calibrated q SHA-256: `cc85c79c3fe91ce7362c1eec561a5671f6dd763a5203db21c9e9dce88916251f`
- rank preserved: **true**

## Trusted cumulative diagnostics

- mean log delta vs locked base: **+0.15857632**
- mean Brier improvement vs locked base: **+0.01601751**
- mean log delta vs Uniform: **-0.00153599**
- mean Brier improvement vs Uniform: **-0.00008712**
- mean actual-mass delta vs Uniform: **-0.00003089**
- mean Top-7 delta vs locked base: **+0.00000000**
- rank preserved trusted draws: **16/16**

## Claim policy

- **no_uniform_edge_claim_before_fixed_26_trusted_draw_horizon_complete**
- current claim status: **not_evaluated_until_horizon_complete**
- Interim means are descriptive only; no robust Uniform-edge claim is made before 26 trusted draws.
- Missing, tampered, or post-result references are never reconstructed; affected draws fail closed.
