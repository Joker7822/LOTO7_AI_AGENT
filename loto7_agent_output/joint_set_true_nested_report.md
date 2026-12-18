# Joint Set Research v1 — Strict True Nested

- evaluated rounds: **60**
- predeclared configs: **5**
- selection window: **120** prior draws
- validation scenarios/round: **256**
- target result used before selection: **NO**
- Production promotion eligible: **NO**

## Signal + Dynamic Uniform Gate
- mean Top7 hits: **1.5833**
- mean actual mass: **0.189589**
- mean log edge vs uniform: **-0.000908**
- mean Brier edge vs uniform: **-0.000045**
- mean model gate: **0.481**

## Expected-Utility Five-Ticket Portfolio
- mean max hits: **2.6000** / random **2.4387**
- >=3 round rate: **55.00%** / random **43.82%**
- >=4 round rate: **8.33%** / random **7.03%**
- score: **2.9857** / random **2.7772**
- score delta: **+0.2085** (bootstrap 95% CI -0.0404〜+0.4648)

## External metadata
- trusted records: **0**
- usable feature names: **0**
- post-draw/same-round leakage guard: **ON**

> Joint marginal + low-rank pair structure + regime filter + confidence gate + scenario portfolio optimizationを同一のstrict prior-only評価で測定します。
> 過去診断であり、昇格証拠ではありません。
