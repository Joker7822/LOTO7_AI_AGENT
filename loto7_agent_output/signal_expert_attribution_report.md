# Signal Expert Attribution Future-OOS

- protocol: **signal-expert-attribution-oos-v1**
- role: **Research diagnostic only; no Production authority**
- locked base: **baseline-5fdb8dc2ad**
- fixed observation horizon: **15/26 trusted draws**
- status: **active**
- current target: **round 708**
- pre-frozen: **YES**
- interim model changes allowed: **false**
- frozen at JST: **2026-12-12T01:19:31+09:00**
- expert count: **11**
- final q SHA-256: `7291b24dbfd99d663ec391866cbf356149f155292de1ba680e2a8b3e518e6116`
- decomposition max abs error: **1.388e-17**
- calibration-shadow crosscheck: **matched**

## Current pre-frozen effective weights

- ewma_10: **0.472570**
- hot_20: **0.162576**
- momentum: **0.115988**
- pair_context: **0.101398**
- ewma_30: **0.036091**
- hot_50: **0.025218**
- overdue: **0.023925**
- ewma_60: **0.017553**
- hot_100: **0.015369**
- recent_cold: **0.015202**
- hot_200: **0.014109**

## Interpretation boundary

- `final_q - Uniform` is exactly decomposed into weighted expert contributions before the result.
- Actual-mass attribution is exactly additive after the result; its expert contributions must sum to the full Champion mass edge vs Uniform.
- Log/Brier attribution is not additive; leave-one-expert-out values are counterfactual diagnostics only.
- **descriptive_attribution_only_no_expert_selection_or_weight_change_within_fixed_26_draw_horizon**
- Interim attribution must not be used to change the locked shadow mixture during the 26-draw observation horizon.
