# Research Winner Full-History Replay Feedback

- generation: **7568**
- provisional winner: **evo-g07568-c03-fe1764f279**
- incumbent research parent: **signal-g06845-c01-6183c9b064**
- accepted research parent: **signal-g06845-c01-6183c9b064**
- candidate accepted: **NO**
- replay cache used: **NO**
- 用途: **Research探索の親選択専用。Production昇格証拠には使用しない**

| 指標 | Candidate | Incumbent |
|---|---:|---:|
| feedback objective | 0.1016 | 0.2211 |
| full score Δ vs random | +0.0658 | +0.2099 |
| 120 score Δ vs random | +0.1081 | +0.1844 |
| 60 score Δ vs random | +0.0473 | +0.2909 |
| 30 score Δ vs random | +0.3123 | +0.2497 |

- objective gain: **-0.1196**
- checks: `{"full_max_hits_not_regressed": false, "objective_improves": false, "recent120_score_not_regressed": false}`

> 最新モデルを過去へ再適用した結果はselection leakageを含み得るため、独立精度とは扱いません。未来OOSガバナンスは変更しません。
