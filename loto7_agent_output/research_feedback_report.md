# Research Winner Full-History Replay Feedback

- generation: **8109**
- provisional winner: **evo-g08109-c02-76f5165e49**
- incumbent research parent: **signal-g06845-c01-6183c9b064**
- accepted research parent: **signal-g06845-c01-6183c9b064**
- candidate accepted: **NO**
- replay cache used: **NO**
- 用途: **Research探索の親選択専用。Production昇格証拠には使用しない**

| 指標 | Candidate | Incumbent |
|---|---:|---:|
| feedback objective | -0.0260 | 0.2203 |
| full score Δ vs random | +0.0664 | +0.2112 |
| 120 score Δ vs random | +0.0551 | +0.1872 |
| 60 score Δ vs random | -0.1296 | +0.3094 |
| 30 score Δ vs random | -0.4256 | +0.1894 |

- objective gain: **-0.2462**
- checks: `{"full_max_hits_not_regressed": false, "objective_improves": false, "recent120_score_not_regressed": false}`

> 最新モデルを過去へ再適用した結果はselection leakageを含み得るため、独立精度とは扱いません。未来OOSガバナンスは変更しません。
