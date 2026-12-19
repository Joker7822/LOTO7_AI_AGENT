# Signal Expert Attribution Future-OOS

- protocol: **signal-expert-attribution-oos-v1**
- role: **Research diagnostic only; no Production authority**
- locked base: **baseline-5fdb8dc2ad**
- fixed observation horizon: **16/26 trusted draws**
- status: **active**
- current target: **round 709**
- pre-frozen: **YES**
- interim model changes allowed: **false**
- frozen at JST: **2026-12-19T15:07:29+09:00**
- expert count: **11**
- final q SHA-256: `006c3e6ba8c6475b61f490f306a8cb5b681853e2dc8e6313d237f0bbbbd5acff`
- decomposition max abs error: **1.388e-17**
- calibration-shadow crosscheck: **matched**

## Current pre-frozen effective weights

- ewma_10: **0.455099**
- hot_20: **0.155005**
- pair_context: **0.136289**
- momentum: **0.103189**
- ewma_30: **0.038957**
- hot_50: **0.023760**
- overdue: **0.022938**
- ewma_60: **0.018721**
- hot_100: **0.016461**
- recent_cold: **0.015315**
- hot_200: **0.014266**

## Interpretation boundary

- `final_q - Uniform` is exactly decomposed into weighted expert contributions before the result.
- Actual-mass attribution is exactly additive after the result; its expert contributions must sum to the full Champion mass edge vs Uniform.
- Log/Brier attribution is not additive; leave-one-expert-out values are counterfactual diagnostics only.
- **descriptive_attribution_only_no_expert_selection_or_weight_change_within_fixed_26_draw_horizon**
- Interim attribution must not be used to change the locked shadow mixture during the 26-draw observation horizon.
