# Research Winner Full-History Replay Feedback

- generation: **7618**
- provisional winner: **evo-g07618-c04-9f34fe5a75**
- incumbent research parent: **signal-g06845-c01-6183c9b064**
- accepted research parent: **signal-g06845-c01-6183c9b064**
- candidate accepted: **NO**
- replay cache used: **NO**
- 用途: **Research探索の親選択専用。Production昇格証拠には使用しない**

| 指標 | Candidate | Incumbent |
|---|---:|---:|
| feedback objective | 0.1360 | 0.2211 |
| full score Δ vs random | +0.1066 | +0.2099 |
| 120 score Δ vs random | +0.1710 | +0.1844 |
| 60 score Δ vs random | +0.1074 | +0.2909 |
| 30 score Δ vs random | +0.1733 | +0.2497 |

- objective gain: **-0.0852**
- checks: `{"full_max_hits_not_regressed": false, "objective_improves": false, "recent120_score_not_regressed": true}`

> 最新モデルを過去へ再適用した結果はselection leakageを含み得るため、独立精度とは扱いません。未来OOSガバナンスは変更しません。
