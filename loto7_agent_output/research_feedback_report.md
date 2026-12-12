# Research Winner Full-History Replay Feedback

- generation: **7662**
- provisional winner: **evo-g07662-c03-408d98651a**
- incumbent research parent: **signal-g06845-c01-6183c9b064**
- accepted research parent: **signal-g06845-c01-6183c9b064**
- candidate accepted: **NO**
- replay cache used: **NO**
- 用途: **Research探索の親選択専用。Production昇格証拠には使用しない**

| 指標 | Candidate | Incumbent |
|---|---:|---:|
| feedback objective | 0.0196 | 0.2211 |
| full score Δ vs random | +0.0755 | +0.2099 |
| 120 score Δ vs random | +0.0912 | +0.1844 |
| 60 score Δ vs random | -0.0506 | +0.2909 |
| 30 score Δ vs random | -0.2860 | +0.2497 |

- objective gain: **-0.2015**
- checks: `{"full_max_hits_not_regressed": false, "objective_improves": false, "recent120_score_not_regressed": false}`

> 最新モデルを過去へ再適用した結果はselection leakageを含み得るため、独立精度とは扱いません。未来OOSガバナンスは変更しません。
