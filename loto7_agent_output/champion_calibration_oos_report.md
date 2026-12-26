# Champion Calibration Future-OOS Shadow

- protocol: **champion-calibration-oos-v1**
- role: **Research diagnostic only; no Production authority**
- locked base model: **baseline-5fdb8dc2ad**
- fixed prospective horizon: **17/26 trusted draws**
- status: **active**
- current target: **round 710**
- pre-frozen: **YES**
- current calibration: **shrink-0p93-1209c16b93** (T=1.00, uniform_mix=0.93)
- frozen at JST: **2026-12-26T15:32:44+09:00**
- base q SHA-256: `9e46ab65e55d6b4de94199bd7f9f526cc19a2ed0147e69ad9c14056ef21e0fa4`
- calibrated q SHA-256: `b10d8c4fa620618caafdd9a89bb34b29e92920f7acc42b0b98d79c0ec0d0fd44`
- rank preserved: **true**

## Trusted cumulative diagnostics

- mean log delta vs locked base: **+0.15651182**
- mean Brier improvement vs locked base: **+0.01548087**
- mean log delta vs Uniform: **-0.00151792**
- mean Brier improvement vs Uniform: **-0.00008542**
- mean actual-mass delta vs Uniform: **-0.00003441**
- mean Top-7 delta vs locked base: **+0.00000000**
- rank preserved trusted draws: **17/17**

## Claim policy

- **no_uniform_edge_claim_before_fixed_26_trusted_draw_horizon_complete**
- current claim status: **not_evaluated_until_horizon_complete**
- Interim means are descriptive only; no robust Uniform-edge claim is made before 26 trusted draws.
- Missing, tampered, or post-result references are never reconstructed; affected draws fail closed.
