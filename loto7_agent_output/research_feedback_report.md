# Research Winner Full-History Replay Feedback

- generation: **7313**
- provisional winner: **evo-g07313-c04-6b723714d5**
- incumbent research parent: **signal-g06845-c01-6183c9b064**
- accepted research parent: **signal-g06845-c01-6183c9b064**
- candidate accepted: **NO**
- replay cache used: **NO**
- 用途: **Research探索の親選択専用。Production昇格証拠には使用しない**

| 指標 | Candidate | Incumbent |
|---|---:|---:|
| feedback objective | 0.0352 | 0.2459 |
| full score Δ vs random | +0.0858 | +0.2120 |
| 120 score Δ vs random | +0.0484 | +0.2011 |
| 60 score Δ vs random | -0.0378 | +0.3140 |
| 30 score Δ vs random | -0.0417 | +0.3846 |

- objective gain: **-0.2106**
- checks: `{"full_max_hits_not_regressed": false, "objective_improves": false, "recent120_score_not_regressed": false}`

> 最新モデルを過去へ再適用した結果はselection leakageを含み得るため、独立精度とは扱いません。未来OOSガバナンスは変更しません。
