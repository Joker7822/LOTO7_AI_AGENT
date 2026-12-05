# Champion Calibration Future-OOS Shadow

- protocol: **champion-calibration-oos-v1**
- role: **Research diagnostic only; no Production authority**
- locked base model: **baseline-5fdb8dc2ad**
- fixed prospective horizon: **14/26 trusted draws**
- status: **active**
- current target: **round 707**
- pre-frozen: **YES**
- current calibration: **shrink-0p93-1209c16b93** (T=1.00, uniform_mix=0.93)
- frozen at JST: **2026-12-05T17:19:34+09:00**
- base q SHA-256: `fb02c44874afabc84d62b8461d4852410146cba968b5a4f62a4d5c8efe47e92c`
- calibrated q SHA-256: `311eaea2ca4faf808e179b8bc7ce85cc47c6150e8d170166a018c7ac9c2bd6d5`
- rank preserved: **true**

## Trusted cumulative diagnostics

- mean log delta vs locked base: **+0.15754556**
- mean Brier improvement vs locked base: **+0.01632306**
- mean log delta vs Uniform: **-0.00064015**
- mean Brier improvement vs Uniform: **-0.00003538**
- mean actual-mass delta vs Uniform: **+0.00016851**
- mean Top-7 delta vs locked base: **+0.00000000**
- rank preserved trusted draws: **14/14**

## Claim policy

- **no_uniform_edge_claim_before_fixed_26_trusted_draw_horizon_complete**
- current claim status: **not_evaluated_until_horizon_complete**
- Interim means are descriptive only; no robust Uniform-edge claim is made before 26 trusted draws.
- Missing, tampered, or post-result references are never reconstructed; affected draws fail closed.
