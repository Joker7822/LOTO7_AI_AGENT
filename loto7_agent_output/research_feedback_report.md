# Research Winner Full-History Replay Feedback

- generation: **7218**
- provisional winner: **evo-g07218-c02-8420a9a888**
- incumbent research parent: **signal-g06845-c01-6183c9b064**
- accepted research parent: **signal-g06845-c01-6183c9b064**
- candidate accepted: **NO**
- replay cache used: **NO**
- 用途: **Research探索の親選択専用。Production昇格証拠には使用しない**

| 指標 | Candidate | Incumbent |
|---|---:|---:|
| feedback objective | 0.1205 | 0.2459 |
| full score Δ vs random | +0.0628 | +0.2120 |
| 120 score Δ vs random | +0.2281 | +0.2011 |
| 60 score Δ vs random | +0.0075 | +0.3140 |
| 30 score Δ vs random | +0.1713 | +0.3846 |

- objective gain: **-0.1254**
- checks: `{"full_max_hits_not_regressed": false, "objective_improves": false, "recent120_score_not_regressed": true}`

> 最新モデルを過去へ再適用した結果はselection leakageを含み得るため、独立精度とは扱いません。未来OOSガバナンスは変更しません。
