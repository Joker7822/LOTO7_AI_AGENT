# Research Winner Full-History Replay Feedback

- generation: **8189**
- provisional winner: **evo-g08189-c03-590b6213ad**
- incumbent research parent: **signal-g06845-c01-6183c9b064**
- accepted research parent: **signal-g06845-c01-6183c9b064**
- candidate accepted: **NO**
- replay cache used: **NO**
- 用途: **Research探索の親選択専用。Production昇格証拠には使用しない**

| 指標 | Candidate | Incumbent |
|---|---:|---:|
| feedback objective | 0.0583 | 0.2203 |
| full score Δ vs random | +0.0625 | +0.2112 |
| 120 score Δ vs random | +0.0887 | +0.1872 |
| 60 score Δ vs random | +0.0408 | +0.3094 |
| 30 score Δ vs random | -0.0276 | +0.1894 |

- objective gain: **-0.1620**
- checks: `{"full_max_hits_not_regressed": false, "objective_improves": false, "recent120_score_not_regressed": false}`

> 最新モデルを過去へ再適用した結果はselection leakageを含み得るため、独立精度とは扱いません。未来OOSガバナンスは変更しません。
