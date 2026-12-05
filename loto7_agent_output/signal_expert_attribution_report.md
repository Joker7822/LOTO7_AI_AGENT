# Signal Expert Attribution Future-OOS

- protocol: **signal-expert-attribution-oos-v1**
- role: **Research diagnostic only; no Production authority**
- locked base: **baseline-5fdb8dc2ad**
- fixed observation horizon: **14/26 trusted draws**
- status: **active**
- current target: **round 707**
- pre-frozen: **YES**
- interim model changes allowed: **false**
- frozen at JST: **2026-12-05T17:58:27+09:00**
- expert count: **11**
- final q SHA-256: `fb02c44874afabc84d62b8461d4852410146cba968b5a4f62a4d5c8efe47e92c`
- decomposition max abs error: **1.388e-17**
- calibration-shadow crosscheck: **matched**

## Current pre-frozen effective weights

- ewma_10: **0.476479**
- hot_20: **0.169342**
- momentum: **0.121129**
- pair_context: **0.086014**
- ewma_30: **0.035960**
- hot_50: **0.025864**
- overdue: **0.023899**
- ewma_60: **0.017243**
- recent_cold: **0.015051**
- hot_100: **0.014932**
- hot_200: **0.014087**

## Interpretation boundary

- `final_q - Uniform` is exactly decomposed into weighted expert contributions before the result.
- Actual-mass attribution is exactly additive after the result; its expert contributions must sum to the full Champion mass edge vs Uniform.
- Log/Brier attribution is not additive; leave-one-expert-out values are counterfactual diagnostics only.
- **descriptive_attribution_only_no_expert_selection_or_weight_change_within_fixed_26_draw_horizon**
- Interim attribution must not be used to change the locked shadow mixture during the 26-draw observation horizon.
