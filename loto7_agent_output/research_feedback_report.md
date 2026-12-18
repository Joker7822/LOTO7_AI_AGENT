# Research Winner Full-History Replay Feedback

- generation: **7878**
- provisional winner: **evo-g07878-c04-f4d6004d97**
- incumbent research parent: **signal-g06845-c01-6183c9b064**
- accepted research parent: **signal-g06845-c01-6183c9b064**
- candidate accepted: **NO**
- replay cache used: **NO**
- 用途: **Research探索の親選択専用。Production昇格証拠には使用しない**

| 指標 | Candidate | Incumbent |
|---|---:|---:|
| feedback objective | 0.0782 | 0.2294 |
| full score Δ vs random | +0.0927 | +0.2117 |
| 120 score Δ vs random | +0.1145 | +0.1917 |
| 60 score Δ vs random | +0.0753 | +0.2993 |
| 30 score Δ vs random | -0.0936 | +0.2840 |

- objective gain: **-0.1512**
- checks: `{"full_max_hits_not_regressed": false, "objective_improves": false, "recent120_score_not_regressed": false}`

> 最新モデルを過去へ再適用した結果はselection leakageを含み得るため、独立精度とは扱いません。未来OOSガバナンスは変更しません。
