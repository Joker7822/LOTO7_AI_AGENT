# Research Winner Full-History Replay Feedback

- generation: **8050**
- provisional winner: **evo-g08050-c04-1d0c14467f**
- incumbent research parent: **signal-g06845-c01-6183c9b064**
- accepted research parent: **signal-g06845-c01-6183c9b064**
- candidate accepted: **NO**
- replay cache used: **NO**
- 用途: **Research探索の親選択専用。Production昇格証拠には使用しない**

| 指標 | Candidate | Incumbent |
|---|---:|---:|
| feedback objective | -0.0180 | 0.2203 |
| full score Δ vs random | +0.0565 | +0.2112 |
| 120 score Δ vs random | +0.0495 | +0.1872 |
| 60 score Δ vs random | -0.1022 | +0.3094 |
| 30 score Δ vs random | -0.3466 | +0.1894 |

- objective gain: **-0.2383**
- checks: `{"full_max_hits_not_regressed": false, "objective_improves": false, "recent120_score_not_regressed": false}`

> 最新モデルを過去へ再適用した結果はselection leakageを含み得るため、独立精度とは扱いません。未来OOSガバナンスは変更しません。
