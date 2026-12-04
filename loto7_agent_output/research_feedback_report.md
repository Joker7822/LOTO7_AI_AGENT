# Research Winner Full-History Replay Feedback

- generation: **7333**
- provisional winner: **evo-g07333-c04-b3b9bc38ba**
- incumbent research parent: **signal-g06845-c01-6183c9b064**
- accepted research parent: **signal-g06845-c01-6183c9b064**
- candidate accepted: **NO**
- replay cache used: **NO**
- 用途: **Research探索の親選択専用。Production昇格証拠には使用しない**

| 指標 | Candidate | Incumbent |
|---|---:|---:|
| feedback objective | 0.1149 | 0.2459 |
| full score Δ vs random | +0.0754 | +0.2120 |
| 120 score Δ vs random | +0.2254 | +0.2011 |
| 60 score Δ vs random | +0.0182 | +0.3140 |
| 30 score Δ vs random | +0.0596 | +0.3846 |

- objective gain: **-0.1310**
- checks: `{"full_max_hits_not_regressed": false, "objective_improves": false, "recent120_score_not_regressed": true}`

> 最新モデルを過去へ再適用した結果はselection leakageを含み得るため、独立精度とは扱いません。未来OOSガバナンスは変更しません。
