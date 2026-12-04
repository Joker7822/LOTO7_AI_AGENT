# LOTO7 Nested Walk-Forward Comparison

- 評価回数: **120回** (587〜706)
- Research選択: **対象回より前の予測成績だけで選択**
- 現在のResearch Winnerを過去へ後付け: **していない**
- 事前定義モデル: **4個**

| 指標 | Champion reference | Nested Research | Random reference |
|---|---:|---:|---:|
| 平均最大一致 | 2.2500 | 2.2917 | 2.4279 |
| 1口平均一致 | 1.3667 | 1.4050 | 1.3223 |
| 3個以上一致回率 | 34.17% | 35.00% | 43.26% |
| 4個以上一致回率 | 5.00% | 9.17% | 7.42% |
| 平均score | 2.5438 | 2.6234 | 2.7672 |

- Research score差 vs Champion: **+0.0797** (bootstrap 95% CI -0.1057〜+0.2543)
- Research score差 vs Random: **-0.1437** (bootstrap 95% CI -0.3610〜+0.0797)
- Research勝率 vs Champion: **43.3%**
- Research勝率 vs Random: **35.0%**
- 選択モデル回数: adaptive-56ece3c481: 5 / balanced-ac45a2d3fd: 58 / stable-9892a39bad: 57

> nested replayは過去診断専用です。Production昇格は引き続き事前凍結した未来OOSだけで判定します。
